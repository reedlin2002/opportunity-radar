"""Taxonomy and the JSON shapes an LLM is allowed to return. Every LLM output is validated against these."""

from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SIGNAL_TYPES: dict[str, str] = {
    "startup_launch": "新創發表",
    "funding": "募資",
    "user_pain_point": "使用者痛點",
    "feature_request": "功能請求",
    "technology_release": "技術發布",
    "open_source_project": "開源專案",
    "research_paper": "研究論文",
    "market_demand": "市場需求",
    "government_procurement": "政府採購",
    "product_update": "產品更新",
    "other": "其他動態",
}
PAIN_TYPES = {"user_pain_point", "feature_request", "market_demand"}

PAIN_CATEGORIES: dict[str, str] = {
    "repetitive_work": "重複性工作",
    "missing_features": "功能不足",
    "too_expensive": "價格過高",
    "too_complex": "流程過於複雜",
    "offline_support": "缺少離線支援",
    "privacy": "資料隱私",
    "localization": "在地化不足",
    "underserved_group": "特定族群未被服務",
    "integration_gap": "缺少整合",
    "seeking_alternative": "尋找替代方案",
}

SignalType = Literal[
    "startup_launch",
    "funding",
    "user_pain_point",
    "feature_request",
    "technology_release",
    "open_source_project",
    "research_paper",
    "market_demand",
    "government_procurement",
    "product_update",
    "other",
]
PainCategory = Literal[
    "repetitive_work",
    "missing_features",
    "too_expensive",
    "too_complex",
    "offline_support",
    "privacy",
    "localization",
    "underserved_group",
    "integration_gap",
    "seeking_alternative",
]


def _clip(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value[:limit] if value else None


def _clip_list(values: list[str], max_items: int, max_len: int) -> list[str]:
    seen: list[str] = []
    for v in values:
        v = (v or "").strip()[:max_len]
        if v and v.lower() not in {s.lower() for s in seen}:
            seen.append(v)
        if len(seen) >= max_items:
            break
    return seen


class SignalAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    signal_type: SignalType
    is_pain_point: bool
    problem_statement: str | None = Field(description="One neutral sentence in the item's language, or null.")
    evidence_quote: str | None = Field(description="Verbatim excerpt (max 300 chars) from the item, or null.")
    pain_categories: list[PainCategory]
    audience: list[str]
    topics: list[str]
    industries: list[str]
    technologies: list[str]
    companies: list[str]
    confidence: float

    @field_validator("problem_statement")
    @classmethod
    def _ps(cls, v: str | None) -> str | None:
        return _clip(v, 300)

    @field_validator("evidence_quote")
    @classmethod
    def _eq(cls, v: str | None) -> str | None:
        return _clip(v, 400)

    @field_validator("audience", "topics", "industries", "technologies", "companies")
    @classmethod
    def _lists(cls, v: list[str]) -> list[str]:
        return _clip_list(v, 6, 60)

    @field_validator("confidence")
    @classmethod
    def _conf(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))


class SignalAnalysisBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[SignalAnalysis]


class ClusterSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    audience: list[str]
    unsolved: str | None
    cited_signal_ids: list[int]

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        return (v or "").strip()[:120]

    @field_validator("description")
    @classmethod
    def _d(cls, v: str) -> str:
        return (v or "").strip()[:600]

    @field_validator("unsolved")
    @classmethod
    def _u(cls, v: str | None) -> str | None:
        return _clip(v, 600)

    @field_validator("audience")
    @classmethod
    def _a(cls, v: list[str]) -> list[str]:
        return _clip_list(v, 5, 60)


class OpportunityNarrative(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    executive_summary: str
    problem_statement: str
    target_audience: list[str]
    differentiation: str | None
    business_model: str | None
    mvp_scope: list[str]
    risks: list[str]
    validation_steps: list[str]
    cited_signal_ids: list[int]

    @field_validator("name")
    @classmethod
    def _n(cls, v: str) -> str:
        return (v or "").strip()[:100]

    @field_validator("executive_summary", "problem_statement")
    @classmethod
    def _s(cls, v: str) -> str:
        return (v or "").strip()[:900]

    @field_validator("differentiation", "business_model")
    @classmethod
    def _o(cls, v: str | None) -> str | None:
        return _clip(v, 700)

    @field_validator("mvp_scope", "risks", "validation_steps")
    @classmethod
    def _l(cls, v: list[str]) -> list[str]:
        return _clip_list(v, 7, 240)

    @field_validator("target_audience")
    @classmethod
    def _ta(cls, v: list[str]) -> list[str]:
        return _clip_list(v, 5, 80)


_DROP_KEYS = {"title", "default", "maxLength", "minLength", "maxItems", "minItems", "minimum", "maximum", "format"}


def llm_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic schema -> strict, self-contained JSON Schema accepted by structured-output APIs.

    Inlines $defs, drops keywords some providers reject (length/range limits are enforced by Pydantic
    after parsing instead), marks every property required and forbids additional properties.
    """
    schema = copy.deepcopy(model.model_json_schema())
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            out = {k: resolve(v) for k, v in node.items() if k not in _DROP_KEYS}
            if out.get("type") == "object" and "properties" in out:
                out["required"] = list(out["properties"].keys())
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)
