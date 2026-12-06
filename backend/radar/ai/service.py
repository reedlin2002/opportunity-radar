"""High-level AI operations with budget control, usage accounting and strict output validation.

The pipeline works without any LLM. When a provider is configured, `AIService` is used for extraction and
narratives; any failure (budget, refusal, invalid output, network) makes the caller fall back to rules.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from radar import settings_store
from radar.ai.guard import (
    UNTRUSTED_RULES,
    filter_citations,
    sanitize_for_prompt,
    untrusted_json,
    verify_quote,
)
from radar.ai.providers import LLMError, LLMProvider, build_provider
from radar.ai.schemas import (
    PAIN_CATEGORIES,
    SIGNAL_TYPES,
    ClusterSummary,
    OpportunityNarrative,
    SignalAnalysis,
    SignalAnalysisBatch,
    llm_json_schema,
)
from radar.config import get_settings
from radar.models import AiUsage

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

PROMPT_VERSIONS = {"signal_analysis": "sa-v1", "cluster_summary": "cs-v1", "opportunity_narrative": "on-v1"}


class AIUnavailable(Exception):
    """No provider configured, budget exhausted, or the call failed; callers fall back to rules."""


SIGNAL_SYSTEM = f"""You extract structured market-research facts for Radar, a tool that helps independent developers find
product opportunities backed by evidence.

{UNTRUSTED_RULES}

For each item return one object:
- signal_type: one of {", ".join(SIGNAL_TYPES)}. user_pain_point = someone describes a problem they have;
  feature_request = asks a product to add something; market_demand = looks for a product/tool to buy or use.
- is_pain_point: true only if the item itself states a problem or unmet need of a person or organisation.
- problem_statement: one neutral sentence in the item's own language describing that problem (not a solution),
  or null. Never invent needs the author did not express.
- evidence_quote: an exact, verbatim excerpt (max 300 characters) copied from the item's title or text that
  shows the problem. Copy characters exactly; do not translate or paraphrase. If none exists, use null and set
  is_pain_point to false.
- pain_categories: zero or more of {", ".join(PAIN_CATEGORIES)}.
- audience: who is affected (e.g. "developers", "small businesses", "清潔隊員"); empty if not stated.
- topics, industries, technologies, companies: short names mentioned or clearly implied by the text; empty lists
  when nothing applies.
- confidence: probability 0-1 that your classification is correct.
Return only JSON matching the schema."""

CLUSTER_SYSTEM = f"""You summarise a cluster of public complaints that Radar grouped because they describe a similar problem.

{UNTRUSTED_RULES}

Write in Traditional Chinese (zh-TW), neutral and factual:
- title: a short name for the shared problem (max 40 characters), not a product idea.
- description: 1-3 sentences on what people report, grounded only in the items.
- audience: affected groups named in the items.
- unsolved: what the items say existing tools fail to do, or null if they do not say.
- cited_signal_ids: ids of the items that support your description.
Return only JSON matching the schema."""

OPPORTUNITY_SYSTEM = f"""You draft a product-opportunity brief for an independent developer from evidence Radar collected.

{UNTRUSTED_RULES}

Rules:
- Write in Traditional Chinese (zh-TW). Be specific and modest; this is a research lead, not a forecast.
- Base every claim on the supplied evidence. When evidence is missing, say so (for example "證據不足") instead of
  guessing. Do not invent statistics, market sizes, companies, prices or URLs.
- name: a short descriptive working name (max 30 characters).
- mvp_scope: 3-6 concrete capabilities a single developer could build first.
- risks: concrete risks visible in the evidence (competition, data access, regulation, small sample).
- validation_steps: cheap experiments to validate demand before building.
- cited_signal_ids: ids of evidence items you relied on.
Return only JSON matching the schema."""


class AIService:
    def __init__(self, session: Session, job_id: int | None = None, provider: LLMProvider | None = None):
        self.session = session
        self.job_id = job_id
        self.values = settings_store.get_all(session)
        self.calls_this_run = 0
        if provider is not None:
            self.provider: LLMProvider | None = provider
        else:
            self.provider = build_provider(
                self.values["llm_provider"], self.values["llm_model"], self.values["llm_base_url"], get_settings()
            )

    # -- availability and budget ---------------------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return self.provider is not None

    @property
    def method_label(self) -> str:
        return f"llm:{self.provider.name}:{self.provider.model}" if self.provider else "heuristic"

    def budget_state(self) -> dict[str, Any]:
        since = datetime.now(UTC) - timedelta(hours=24)
        calls, cost = self.session.execute(
            select(func.count(AiUsage.id), func.coalesce(func.sum(AiUsage.cost_usd), 0.0)).where(AiUsage.created_at >= since)
        ).one()
        return {
            "calls_24h": int(calls),
            "cost_24h": float(cost),
            "max_calls_per_day": int(self.values["ai_max_calls_per_day"]),
            "daily_budget_usd": float(self.values["ai_daily_budget_usd"]),
            "max_calls_per_run": int(self.values["ai_max_calls_per_run"]),
            "calls_this_run": self.calls_this_run,
        }

    def _check_budget(self) -> None:
        state = self.budget_state()
        if state["calls_this_run"] >= state["max_calls_per_run"]:
            raise AIUnavailable("已達單次執行的 AI 呼叫上限")
        if state["calls_24h"] >= state["max_calls_per_day"]:
            raise AIUnavailable("已達 24 小時 AI 呼叫上限")
        if state["cost_24h"] >= state["daily_budget_usd"] and self.provider and self.provider.name != "ollama":
            raise AIUnavailable("已達 24 小時 AI 成本上限")

    # -- core call -------------------------------------------------------------------------------------------

    def run_json(self, purpose: str, system: str, user: str, model_cls: type[T], max_tokens: int = 6000) -> T:
        if self.provider is None:
            raise AIUnavailable("尚未設定 AI Provider")
        schema = llm_json_schema(model_cls)
        prompt = user
        last_error = ""
        for attempt in range(2):
            self._check_budget()
            self.calls_this_run += 1
            try:
                response = self.provider.complete_json(system, prompt, schema, max_tokens=max_tokens)
            except LLMError as exc:
                self._record(purpose, 0, 0, 0, ok=False, error=str(exc))
                raise AIUnavailable(str(exc)) from exc
            self._record(purpose, response.input_tokens, response.output_tokens, response.latency_ms, ok=True,
                         model=response.model)
            try:
                return model_cls.model_validate(json.loads(_strip_fences(response.text)))
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = str(exc)[:500]
                log.info("invalid %s output (attempt %s): %s", purpose, attempt + 1, last_error)
                self._mark_last_invalid(last_error)
                prompt = (user + "\n\nYour previous answer did not match the JSON schema: " + last_error
                          + "\nReturn only valid JSON that matches the schema.")
        raise AIUnavailable(f"AI 輸出不符合 Schema：{last_error}")

    def _record(self, purpose: str, tokens_in: int, tokens_out: int, latency_ms: int, ok: bool,
                error: str | None = None, model: str | None = None) -> None:
        assert self.provider is not None
        price = self.provider.price(self.values.get("ai_price_overrides") or {})
        cost = ((tokens_in * price["input"] + tokens_out * price["output"]) / 1_000_000) if price else 0.0
        self.session.add(AiUsage(
            provider=self.provider.name, model=model or self.provider.model, purpose=purpose,
            input_tokens=tokens_in, output_tokens=tokens_out, cost_usd=round(cost, 6), latency_ms=latency_ms,
            ok=ok, error=error, job_id=self.job_id,
        ))
        self.session.flush()

    def _mark_last_invalid(self, error: str) -> None:
        row = self.session.scalars(select(AiUsage).order_by(AiUsage.id.desc()).limit(1)).first()
        if row is not None:
            row.ok = False
            row.error = f"schema: {error}"[:500]

    # -- operations ----------------------------------------------------------------------------------------

    def analyze_signals(self, items: list[dict[str, Any]]) -> dict[int, SignalAnalysis]:
        """items: [{id, source, title, text}] -> validated analyses keyed by id.

        Ungrounded pain statements (quote not found verbatim in the item) are downgraded to non-pain.
        """
        payload = [
            {"id": it["id"], "source": it.get("source", ""), "title": sanitize_for_prompt(it["title"], 300),
             "text": sanitize_for_prompt(it.get("text", ""), 1500)}
            for it in items
        ]
        user = "Analyse these items:\n" + untrusted_json(payload)
        batch = self.run_json("signal_analysis", SIGNAL_SYSTEM, user, SignalAnalysisBatch, max_tokens=8000)
        by_id = {it["id"]: it for it in items}
        results: dict[int, SignalAnalysis] = {}
        for analysis in batch.items:
            source = by_id.get(analysis.id)
            if source is None:
                continue
            if analysis.is_pain_point and not verify_quote(analysis.evidence_quote, source["title"], source.get("text", "")):
                analysis = analysis.model_copy(update={"is_pain_point": False, "problem_statement": None,
                                                       "evidence_quote": None})
            results[analysis.id] = analysis
        return results

    def summarize_cluster(self, items: list[dict[str, Any]]) -> ClusterSummary:
        payload = [{"id": it["id"], "quote": sanitize_for_prompt(it["quote"], 400),
                    "statement": sanitize_for_prompt(it.get("statement", ""), 300)} for it in items]
        user = ("Cluster items:\n" + untrusted_json(payload)
                + "\n\nReturn every field of the schema (title, description, audience, unsolved, cited_signal_ids). "
                  "請用繁體中文撰寫 title 與 description。")
        result = self.run_json("cluster_summary", CLUSTER_SYSTEM, user, ClusterSummary, max_tokens=3000)
        allowed = {it["id"] for it in items}
        return result.model_copy(update={"cited_signal_ids": filter_citations(result.cited_signal_ids, allowed)})

    def narrate_opportunity(self, evidence: dict[str, list[dict[str, Any]]]) -> OpportunityNarrative:
        payload = {
            kind: [{"id": e["id"], "title": sanitize_for_prompt(e["title"], 200),
                    "text": sanitize_for_prompt(e.get("text", ""), 400), "source": e.get("source", "")}
                   for e in items]
            for kind, items in evidence.items()
        }
        user = ("Evidence grouped by kind (demand = people describing the problem; competition = existing products "
                "or projects; feasibility = models, repositories and papers):\n" + untrusted_json([payload])
                + "\n\n請用繁體中文撰寫所有文字欄位（name 可保留必要的英文產品或技術名詞）。")
        result = self.run_json("opportunity_narrative", OPPORTUNITY_SYSTEM, user, OpportunityNarrative, max_tokens=6000)
        allowed = {e["id"] for items in evidence.values() for e in items}
        return result.model_copy(update={"cited_signal_ids": filter_citations(result.cited_signal_ids, allowed)})


def _strip_fences(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()
