"""Explainable opportunity scoring. Pure functions: no database, no LLM.

Each dimension returns a score (0-100) or None when evidence is insufficient, plus a confidence level, a
rationale built from the numbers used, and the ids of the supporting signals. The total only averages
dimensions that have evidence and is withheld when demand is unknown or coverage is below 50%.
Scores rank research priority; they do not predict commercial success.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

SCORING_VERSION = "s1"

DIMENSIONS: dict[str, str] = {
    "demand_evidence": "需求證據",
    "problem_severity": "問題嚴重度",
    "market_momentum": "市場動能",
    "competitive_gap": "競爭缺口",
    "technical_feasibility": "技術可行性",
    "solo_fit": "單人開發適配",
}
CONFIDENCE_ORDER = {"insufficient": 0, "low": 1, "medium": 2, "high": 3}


@dataclass
class EvidenceItem:
    signal_id: int
    source_key: str
    author: str | None
    published_at: datetime | None
    engagement: int = 0
    comments: int = 0
    severity: int = 0
    similarity: float | None = None
    stars: int = 0
    downloads: int = 0
    license: str | None = None
    maturity: str | None = None
    kind: str | None = None  # repository | model | paper | launch | product


@dataclass
class EvidenceBundle:
    demand: list[EvidenceItem]
    competition: list[EvidenceItem]
    feasibility: list[EvidenceItem]
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    momentum: float | None
    assessments: dict[str, dict[str, Any]] = field(default_factory=dict)
    competitor_corpus_size: int = 0
    now: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class DimensionScore:
    key: str
    label: str
    score: float | None
    confidence: str
    rationale: str
    evidence_ids: list[int]
    inputs: dict[str, Any]


@dataclass
class ScoreCard:
    total: float | None
    coverage: float
    evidence_confidence: str
    weights: dict[str, float]
    dimensions: list[DimensionScore]
    version: str = SCORING_VERSION

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


def _top_ids(items: list[EvidenceItem], n: int = 5, key: str = "engagement") -> list[int]:
    return [i.signal_id for i in sorted(items, key=lambda x: getattr(x, key) or 0, reverse=True)[:n]]


def demand_evidence(b: EvidenceBundle) -> DimensionScore:
    n = len(b.demand)
    authors = len({(i.source_key, i.author) for i in b.demand if i.author})
    sources = len({i.source_key for i in b.demand})
    engagement = sum(i.engagement for i in b.demand)
    inputs = {"mentions": n, "authors": authors, "sources": sources, "engagement": engagement}
    if n < 2:
        return DimensionScore("demand_evidence", DIMENSIONS["demand_evidence"], None, "insufficient",
                              f"只有 {n} 則需求訊號，至少需要 2 則獨立討論才能評分。", _top_ids(b.demand), inputs)
    score = (40 * math.log2(1 + min(n, 20)) / math.log2(21) + 25 * min(authors, 10) / 10
             + 20 * min(sources, 3) / 3 + 15 * math.log10(1 + min(engagement, 500)) / math.log10(501))
    confidence = "high" if n >= 8 and sources >= 2 else "medium" if n >= 4 else "low"
    rationale = (f"{n} 則需求訊號，來自 {authors} 位不同作者、{sources} 個來源，累計互動 {engagement}"
                 f"（分數、留言、反應合計）。")
    return DimensionScore("demand_evidence", DIMENSIONS["demand_evidence"], _clamp(score), confidence, rationale,
                          _top_ids(b.demand), inputs)


def problem_severity(b: EvidenceBundle) -> DimensionScore:
    n = len(b.demand)
    if n == 0:
        return DimensionScore("problem_severity", DIMENSIONS["problem_severity"], None, "insufficient",
                              "沒有需求訊號可判斷嚴重度。", [], {"mentions": 0})
    with_cues = [i for i in b.demand if i.severity > 0]
    avg_severity = sum(i.severity for i in b.demand) / n
    share = len(with_cues) / n
    comments_per = sum(i.comments for i in b.demand) / n
    inputs = {"mentions": n, "with_severity_cues": len(with_cues), "avg_severity": round(avg_severity, 2),
              "comments_per_mention": round(comments_per, 1)}
    if n < 2:
        return DimensionScore("problem_severity", DIMENSIONS["problem_severity"], None, "insufficient",
                              "只有 1 則需求訊號，無法判斷問題是否普遍嚴重。", _top_ids(b.demand, key="severity"), inputs)
    score = 50 * avg_severity / 3 + 30 * share + 20 * min(1.0, comments_per / 30)
    confidence = "medium" if n >= 5 else "low"
    rationale = (f"{len(with_cues)}/{n} 則訊號含挫折、重複作業或成本等嚴重度用語，平均嚴重度 {avg_severity:.1f}/3，"
                 f"平均每則 {comments_per:.0f} 則留言。依規則詞庫判斷，屬粗略估計。")
    return DimensionScore("problem_severity", DIMENSIONS["problem_severity"], _clamp(score), confidence, rationale,
                          _top_ids(b.demand, key="severity"), inputs)


def market_momentum(b: EvidenceBundle) -> DimensionScore:
    if b.first_seen_at is None:
        return DimensionScore("market_momentum", DIMENSIONS["market_momentum"], None, "insufficient",
                              "沒有時間資料。", [], {})
    observed = (b.now - b.first_seen_at).days
    recent = sum(1 for i in b.demand if i.published_at and (b.now - i.published_at).days < 14)
    prior = sum(1 for i in b.demand if i.published_at and 14 <= (b.now - i.published_at).days < 28)
    inputs = {"observed_days": observed, "last_14_days": recent, "previous_14_days": prior}
    if observed < 14 or len(b.demand) < 3:
        return DimensionScore("market_momentum", DIMENSIONS["market_momentum"], None, "insufficient",
                              f"觀察期 {observed} 天、{len(b.demand)} 則訊號，至少需要 14 天與 3 則訊號才能判斷趨勢。",
                              [], inputs)
    growth = (recent - prior) / max(prior, 1)
    score = 50 + 50 * math.tanh(growth)
    stale_days = (b.now - b.last_seen_at).days if b.last_seen_at else 999
    if stale_days > 30:
        score = min(score, 30)
    confidence = "medium" if recent + prior >= 6 else "low"
    rationale = f"最近 14 天 {recent} 則、前 14 天 {prior} 則（變化 {growth:+.0%}）；最近一次出現在 {stale_days} 天前。"
    recent_ids = [i.signal_id for i in sorted(b.demand, key=lambda x: x.published_at or b.now, reverse=True)[:5]]
    return DimensionScore("market_momentum", DIMENSIONS["market_momentum"], _clamp(score), confidence, rationale,
                          recent_ids, inputs)


def competitive_gap(b: EvidenceBundle) -> DimensionScore:
    strong = [i for i in b.competition if (i.similarity or 0) >= 0.62]
    strength = sum(math.log10(1 + i.stars + i.engagement + i.downloads / 100) for i in strong)
    inputs = {"strong_matches": len(strong), "all_matches": len(b.competition), "strength": round(strength, 2),
              "searched_corpus": b.competitor_corpus_size}
    if b.competitor_corpus_size < 20:
        return DimensionScore("competitive_gap", DIMENSIONS["competitive_gap"], None, "insufficient",
                              f"可比對的產品與專案只有 {b.competitor_corpus_size} 筆，競品資料不足。", [], inputs)
    score = 100 - min(100.0, 22 * len(strong) + 6 * strength)
    confidence = "medium" if b.competitor_corpus_size >= 200 else "low"
    rationale = (f"在 {b.competitor_corpus_size} 筆新創、產品發表與開源專案中，找到 {len(strong)} 個高度相似的現有方案。"
                 "競品比對僅涵蓋已蒐集的來源，可能遺漏未公開或非英文產品。")
    return DimensionScore("competitive_gap", DIMENSIONS["competitive_gap"], _clamp(score), confidence, rationale,
                          _top_ids(strong, key="similarity"), inputs)


_OPEN_LICENSES = ("apache", "mit", "bsd", "mpl", "cc-by", "openrail", "gpl", "lgpl", "agpl", "cc0")


def technical_feasibility(b: EvidenceBundle) -> DimensionScore:
    items = b.feasibility
    open_licensed = [i for i in items if i.license and i.license.lower().startswith(_OPEN_LICENSES)]
    mature = [i for i in items if i.maturity in {"emerging", "production"}]
    inputs = {"resources": len(items), "open_licensed": len(open_licensed), "emerging_or_production": len(mature),
              "papers": sum(1 for i in items if i.kind == "paper")}
    if not items:
        return DimensionScore("technical_feasibility", DIMENSIONS["technical_feasibility"], None, "insufficient",
                              "尚未找到相關的開源專案、模型或論文。", [], inputs)
    score = 40 * min(len(items), 5) / 5 + 30 * min(len(mature), 2) / 2 + 30 * (len(open_licensed) / len(items))
    confidence = "medium" if len(items) >= 3 else "low"
    rationale = (f"找到 {len(items)} 個相關技術資源，其中 {len(open_licensed)} 個為開放授權、{len(mature)} 個已具相當採用度"
                 "（依星數或下載量）。")
    return DimensionScore("technical_feasibility", DIMENSIONS["technical_feasibility"], _clamp(score), confidence,
                          rationale, _top_ids(items, key="similarity"), inputs)


def solo_fit(b: EvidenceBundle) -> DimensionScore:
    a = b.assessments
    solo = a.get("solo_fit", {}).get("value", "unknown")
    capital = a.get("capital_need", {}).get("value", "unknown")
    data = a.get("special_data", {}).get("value", "unknown")
    inputs = {"solo_fit": solo, "capital_need": capital, "special_data": data}
    if solo == "unknown" and capital == "unknown" and data == "unknown":
        return DimensionScore("solo_fit", DIMENSIONS["solo_fit"], None, "insufficient",
                              "受影響族群與產業資訊不足，無法判斷是否適合單人開發。", [], inputs)
    score = 50.0
    score += {"yes": 25, "no": -25}.get(solo, 0)
    score += {"low": 15, "high": -25}.get(capital, 0)
    score += {"yes": -15, "no": 5}.get(data, 0)
    words = {"yes": "是", "no": "否", "unknown": "未知", "low": "低", "high": "高"}
    rationale = ("依規則推估：" + "、".join(
        f"{label}{words.get(value, value)}" for label, value in (("單人可行：", solo), ("資金需求：", capital),
                                                                 ("需要特殊資料：", data))
    ) + "。屬粗略判斷，請搭配研究筆記驗證。")
    return DimensionScore("solo_fit", DIMENSIONS["solo_fit"], _clamp(score), "low", rationale, [], inputs)


SCORERS = {
    "demand_evidence": demand_evidence,
    "problem_severity": problem_severity,
    "market_momentum": market_momentum,
    "competitive_gap": competitive_gap,
    "technical_feasibility": technical_feasibility,
    "solo_fit": solo_fit,
}


def score(bundle: EvidenceBundle, weights: dict[str, float]) -> ScoreCard:
    dims = [SCORERS[key](bundle) for key in DIMENSIONS]
    total_weight = sum(weights.get(k, 0) for k in DIMENSIONS) or 1.0
    known = [d for d in dims if d.score is not None and weights.get(d.key, 0) > 0]
    known_weight = sum(weights[d.key] for d in known)
    coverage = round(known_weight / total_weight, 3)
    demand = dims[0]
    if demand.score is None or coverage < 0.5 or not known:
        total = None
    else:
        total = round(sum(d.score * weights[d.key] for d in known) / known_weight, 1)  # type: ignore[operator]

    if demand.score is None:
        overall = "insufficient"
    elif demand.confidence == "high" and coverage >= 0.75:
        overall = "high"
    elif CONFIDENCE_ORDER[demand.confidence] >= 2 and coverage >= 0.6:
        overall = "medium"
    else:
        overall = "low"
    return ScoreCard(total=total, coverage=coverage, evidence_confidence=overall,
                     weights={k: float(weights.get(k, 0)) for k in DIMENSIONS}, dimensions=dims)
