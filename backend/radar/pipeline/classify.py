"""Deterministic rule-based classification (always available, explainable).

The LLM path (radar.ai.service) can refine these results, but the rules decide whenever no provider is
configured, the budget is exhausted, or the LLM output fails validation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from radar.pipeline import lexicon as lx
from radar.textutil import detect_language, split_sentences, truncate

RULE_PREFIX = "rule"


@dataclass
class Classification:
    signal_type: str
    confidence: float
    rationale: list[str] = field(default_factory=list)
    pain_categories: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    industries: list[str] = field(default_factory=list)
    audience: list[str] = field(default_factory=list)
    is_pain: bool = False
    pain_sentence: str | None = None
    severity: int = 0
    region: str = "global"
    language: str = "en"


@dataclass
class ClassifierInput:
    source_key: str
    title: str
    summary: str
    tags: list[str] = field(default_factory=list)
    type_hint: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    region: str | None = None
    language: str | None = None


def _matches(patterns: dict[str, Any], text: str) -> list[str]:
    return [name for name, pattern in patterns.items() if pattern.search(text)]


_ISSUE_PREFIX = re.compile(r"^\s*(\[(feature request|feature|fr|enhancement|request|proposal|idea)\]|"
                           r"(feature request|feature|fr|enhancement|request)\s*:)\s*:?\s*", re.I)


def clean_issue_title(title: str) -> str:
    return _ISSUE_PREFIX.sub("", title).strip() or title.strip()


def _usable_sentence(sentence: str) -> bool:
    text = sentence.strip()
    if len(text) < 20 or text.startswith((">", "#", "|", "```")):
        return False  # quoted text belongs to someone else; headings and tables are not statements
    return sum(ch.isalpha() for ch in text) >= len(text) * 0.4


def _best_pain_sentence(title: str, summary: str) -> tuple[str | None, int]:
    """Return the verbatim sentence with the most pain-rule weight, and that weight."""
    candidates = [title, *split_sentences(summary)[:40]]
    best, best_score = None, 0
    for sentence in candidates:
        if not sentence or not _usable_sentence(sentence):
            continue
        score = sum(1 + rule.severity for rule in lx.PAIN_RULES if rule.pattern.search(sentence))
        if score > best_score:
            best, best_score = sentence, score
    return (truncate(best, 300) if best else None), best_score


def classify(item: ClassifierInput) -> Classification:
    text = f"{item.title}\n{item.summary}"
    rationale: list[str] = []
    tags = {t.lower() for t in item.tags}

    pain_hits = [rule for rule in lx.PAIN_RULES if rule.pattern.search(text)]
    categories = list(dict.fromkeys(c for rule in pain_hits for c in rule.categories))
    severity = min(3, sum(rule.severity for rule in pain_hits))
    kinds = {rule.kind for rule in pain_hits}
    pain_sentence, pain_weight = _best_pain_sentence(item.title, item.summary)

    signal_type, confidence = "other", 0.3
    launch = item.extra.get("launch")
    title_lower = item.title.lower()

    # 1) Source-defined types.
    if item.type_hint in {"research_paper", "technology_release", "open_source_project"}:
        signal_type, confidence = item.type_hint, 0.95
        rationale.append({"research_paper": "來源為 arXiv 論文", "technology_release": "來源為 Hugging Face 模型",
                          "open_source_project": "來源為 GitHub Repository"}[item.type_hint])
    elif "startup" in tags:
        signal_type, confidence = "startup_launch", 0.9
        rationale.append("手動匯入的新創資料")
    elif launch or title_lower.startswith("launch hn"):
        signal_type, confidence = "startup_launch", 0.9
        rationale.append("標題為 Launch HN（新創發表）" + (f"，YC {launch['batch']}" if launch else ""))
    elif "issue" in tags:
        labels = " ".join(item.extra.get("labels", []))
        if lx.FEATURE_LABEL.search(labels) or "feature" in kinds:
            signal_type, confidence = "feature_request", 0.85
            rationale.append("GitHub Issue 帶有功能請求標籤" if labels else "GitHub Issue 內容為功能請求")
        else:
            signal_type, confidence = "user_pain_point", 0.6
            rationale.append("GitHub Issue")
    elif lx.FUNDING.search(text):
        signal_type, confidence = "funding", 0.75
        rationale.append("含募資關鍵詞")
    elif lx.PROCUREMENT.search(text):
        signal_type, confidence = "government_procurement", 0.7
        rationale.append("含採購或標案關鍵詞")
    elif item.title.startswith("Show HN") or (lx.LAUNCH.search(item.title) and not pain_hits):
        signal_type, confidence = "startup_launch", 0.75
        rationale.append("標題為產品發表（Show HN 或發表用語）")
    elif lx.TECH_RELEASE.search(text) and not pain_hits:
        signal_type, confidence = "technology_release", 0.65
        rationale.append("含模型、資料集或框架發布用語")
    elif pain_hits:
        if "demand" in kinds:
            signal_type = "market_demand"
        elif "feature" in kinds:
            signal_type = "feature_request"
        else:
            signal_type = "user_pain_point"
        confidence = min(0.85, 0.5 + 0.08 * len(pain_hits) + (0.05 if "ask_hn" in tags else 0))
    elif lx.PRODUCT_UPDATE.search(text):
        signal_type, confidence = "product_update", 0.55
        rationale.append("含產品更新用語")

    for rule in pain_hits[:6]:
        rationale.append(f"痛點規則：{rule.label}")

    is_pain = signal_type in {"user_pain_point", "feature_request", "market_demand"} and pain_sentence is not None
    if "issue" in tags and signal_type in {"feature_request", "user_pain_point"}:
        # An issue title is the author's own one-line statement of the request; prefer it over body text.
        pain_sentence, is_pain = truncate(clean_issue_title(item.title), 300), True

    region = item.region or "global"
    if region == "global" and lx.TAIWAN.search(text):
        region = "taiwan"
        rationale.append("內容提及台灣")

    return Classification(
        signal_type=signal_type,
        confidence=round(confidence, 2),
        rationale=rationale,
        pain_categories=categories,
        topics=_matches(lx.TOPICS, text),
        industries=_matches(lx.INDUSTRIES, text),
        audience=_matches(lx.AUDIENCE, text),
        is_pain=is_pain,
        pain_sentence=pain_sentence if is_pain else None,
        severity=severity if pain_weight else 0,
        region=region,
        language=item.language or detect_language(text),
    )
