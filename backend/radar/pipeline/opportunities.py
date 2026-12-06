"""Opportunity discovery: pain cluster -> opportunity, evidence linking, assessments, narrative and scores.

Every field shown to the user either comes from evidence rows (traceable to signals) or is explicitly
marked as a rule estimate / AI draft. History is append-only.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from radar.ai.service import AIService, AIUnavailable
from radar.models import (
    DataSource,
    Opportunity,
    OpportunityEvidence,
    OpportunityHistory,
    OpportunityScore,
    PainPoint,
    PainPointCluster,
    Signal,
    Technology,
)
from radar.pipeline import scoring

log = logging.getLogger(__name__)

COMPETITION_TYPES = {"startup_launch", "product_update", "open_source_project"}
FEASIBILITY_TYPES = {"open_source_project", "technology_release", "research_paper"}
SUPPLY_TYPES = COMPETITION_TYPES | FEASIBILITY_TYPES
# Calibrated on the first real sync (paraphrase-multilingual-MiniLM-L12-v2): pain-to-product similarity of
# genuinely related items is ~0.58+, generic same-domain matches sit around 0.45-0.52.
COMPETITION_MIN = 0.58
FEASIBILITY_MIN = 0.52
REPO_COMPETITION_MIN = 0.64
MAX_SUPPLY = 6

REGULATED = {"Healthcare", "Finance", "Legal", "Government & Public"}
HARDWARE_TOPICS = {"Robotics", "Physical AI"}
SOCIAL_INDUSTRIES = {"Education", "Healthcare", "Government & Public", "Agriculture", "Climate & Energy"}
EDGE_TOPICS = {"Edge AI", "On-device AI", "Small Language Models"}


def _history(session: Session, opp: Opportunity, event: str, summary: str, data: dict[str, Any] | None = None,
             job_id: int | None = None) -> None:
    session.add(OpportunityHistory(opportunity_id=opp.id, event_type=event, summary=summary, data=data or {},
                                   job_id=job_id))


def ensure_for_cluster(session: Session, cluster: PainPointCluster, values: dict[str, Any],
                       job_id: int | None = None) -> Opportunity | None:
    opp = session.scalars(select(Opportunity).where(Opportunity.cluster_id == cluster.id)).first()
    if opp is not None:
        return opp
    if cluster.mention_count < int(values["opportunity_min_mentions"]):
        return None
    if cluster.author_count < int(values["opportunity_min_authors"]):
        return None
    opp = Opportunity(cluster_id=cluster.id, name=cluster.title[:200], problem_statement=cluster.title,
                      first_seen_at=cluster.first_seen_at)
    session.add(opp)
    session.flush()
    _history(session, opp, "created",
             f"由痛點群組 #{cluster.id} 建立：{cluster.mention_count} 則討論、{cluster.author_count} 位作者",
             {"cluster_id": cluster.id}, job_id)
    return opp


def _existing_evidence(session: Session, opp: Opportunity) -> set[tuple[int, str]]:
    return {(sid, kind) for sid, kind in session.execute(
        select(OpportunityEvidence.signal_id, OpportunityEvidence.kind).where(OpportunityEvidence.opportunity_id == opp.id)
    )}


def link_demand(session: Session, opp: Opportunity, cluster: PainPointCluster, job_id: int | None = None) -> int:
    existing = _existing_evidence(session, opp)
    rows = session.execute(
        select(PainPoint, Signal).join(Signal, Signal.id == PainPoint.signal_id)
        .where(PainPoint.cluster_id == cluster.id, Signal.duplicate_of_id.is_(None))
    ).all()
    added = 0
    for pp, signal in rows:
        if (signal.id, "demand") in existing:
            continue
        session.add(OpportunityEvidence(opportunity_id=opp.id, signal_id=signal.id, kind="demand", note=pp.quote[:500],
                                        job_id=job_id))
        added += 1
    return added


def _supply_candidates(session: Session, centroid: list[float], limit: int = 30) -> list[tuple[Signal, float]]:
    distance = Signal.embedding.cosine_distance(centroid)
    rows = session.execute(
        select(Signal, distance.label("distance"))
        .where(Signal.signal_type.in_(SUPPLY_TYPES), Signal.duplicate_of_id.is_(None), Signal.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    ).all()
    return [(row[0], 1 - float(row.distance)) for row in rows]


def classify_supply(signal: Signal, similarity: float) -> str | None:
    if signal.signal_type == "open_source_project":
        if similarity >= REPO_COMPETITION_MIN:
            return "competition"
        return "feasibility" if similarity >= FEASIBILITY_MIN else None
    if signal.signal_type in COMPETITION_TYPES:
        return "competition" if similarity >= COMPETITION_MIN else None
    if signal.signal_type in FEASIBILITY_TYPES:
        return "feasibility" if similarity >= FEASIBILITY_MIN else None
    return None


def link_supply(session: Session, opp: Opportunity, cluster: PainPointCluster, job_id: int | None = None) -> dict[str, int]:
    added = {"competition": 0, "feasibility": 0}
    if cluster.centroid is None:
        return added
    existing = _existing_evidence(session, opp)
    counts = Counter(kind for _, kind in existing)
    for signal, similarity in _supply_candidates(session, list(cluster.centroid)):
        kind = classify_supply(signal, similarity)
        if kind is None or (signal.id, kind) in existing or counts[kind] >= MAX_SUPPLY:
            continue
        session.add(OpportunityEvidence(opportunity_id=opp.id, signal_id=signal.id, kind=kind,
                                        similarity=round(similarity, 4), job_id=job_id))
        existing.add((signal.id, kind))
        counts[kind] += 1
        added[kind] += 1
    return added


def link_new_supply(session: Session, signals: list[Signal], job_id: int | None = None) -> dict[int, dict[str, int]]:
    """New supply-side signals (repos, models, papers, launches) may update existing opportunities."""
    updates: dict[int, dict[str, int]] = {}
    for signal in signals:
        if signal.signal_type not in SUPPLY_TYPES or signal.embedding is None or signal.duplicate_of_id:
            continue
        distance = PainPointCluster.centroid.cosine_distance(signal.embedding)
        rows = session.execute(
            select(Opportunity, distance.label("distance"))
            .join(PainPointCluster, PainPointCluster.id == Opportunity.cluster_id)
            .where(PainPointCluster.centroid.is_not(None))
            .order_by(distance)
            .limit(3)
        ).all()
        for opp, dist in rows:
            similarity = 1 - float(dist)
            kind = classify_supply(signal, similarity)
            if kind is None:
                continue
            exists = session.scalar(select(func.count(OpportunityEvidence.id)).where(
                OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.signal_id == signal.id,
                OpportunityEvidence.kind == kind))
            count_kind = session.scalar(select(func.count(OpportunityEvidence.id)).where(
                OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.kind == kind))
            if exists or (count_kind or 0) >= MAX_SUPPLY + 4:
                continue
            session.add(OpportunityEvidence(opportunity_id=opp.id, signal_id=signal.id, kind=kind,
                                            similarity=round(similarity, 4), job_id=job_id))
            updates.setdefault(opp.id, {"competition": 0, "feasibility": 0})[kind] += 1
    session.flush()
    return updates


# ---------------------------------------------------------------------------------------------------------
# Evidence bundle, assessments and narrative
# ---------------------------------------------------------------------------------------------------------


def evidence_rows(session: Session, opp: Opportunity) -> list[tuple[OpportunityEvidence, Signal, str]]:
    return list(session.execute(
        select(OpportunityEvidence, Signal, DataSource.key)
        .join(Signal, Signal.id == OpportunityEvidence.signal_id)
        .join(DataSource, DataSource.id == Signal.source_id)
        .where(OpportunityEvidence.opportunity_id == opp.id)
        .order_by(OpportunityEvidence.added_at)
    ).tuples())


def _engagement(metrics: dict[str, Any]) -> tuple[int, int]:
    points = int(metrics.get("points") or 0) + int(metrics.get("reactions") or 0)
    comments = int(metrics.get("comments") or 0)
    return points + comments, comments


def build_bundle(session: Session, opp: Opportunity, cluster: PainPointCluster | None,
                 rows: list[tuple[OpportunityEvidence, Signal, str]]) -> scoring.EvidenceBundle:
    severities = {pp.signal_id: pp.severity for pp in session.scalars(
        select(PainPoint).where(PainPoint.cluster_id == (cluster.id if cluster else -1)))}
    techs = {t.source_signal_id: t for t in session.scalars(
        select(Technology).where(Technology.source_signal_id.in_([s.id for _, s, _ in rows])))} if rows else {}
    demand, competition, feasibility = [], [], []
    for evidence, signal, source_key in rows:
        engagement, comments = _engagement(signal.metrics or {})
        tech = techs.get(signal.id)
        item = scoring.EvidenceItem(
            signal_id=signal.id, source_key=source_key, author=signal.author, published_at=signal.published_at,
            engagement=engagement, comments=comments, severity=severities.get(signal.id, 0),
            similarity=evidence.similarity, stars=int((signal.metrics or {}).get("stars") or 0),
            downloads=int((signal.metrics or {}).get("downloads") or 0),
            license=tech.license if tech else None, maturity=tech.maturity if tech else None,
            kind=tech.kind if tech else ("launch" if signal.signal_type == "startup_launch" else None),
        )
        {"demand": demand, "competition": competition, "feasibility": feasibility}[evidence.kind].append(item)
    corpus = session.scalar(select(func.count(Signal.id)).where(
        Signal.signal_type.in_(COMPETITION_TYPES), Signal.duplicate_of_id.is_(None))) or 0
    return scoring.EvidenceBundle(
        demand=demand, competition=competition, feasibility=feasibility,
        first_seen_at=cluster.first_seen_at if cluster else None, last_seen_at=cluster.last_seen_at if cluster else None,
        momentum=cluster.momentum if cluster else None, assessments=opp.assessments or {},
        competitor_corpus_size=int(corpus),
    )


def _flag(value: str, rationale: str, evidence: list[int] | None = None) -> dict[str, Any]:
    return {"value": value, "rationale": rationale, "evidence_ids": evidence or [], "method": "rules"}


def assess(cluster: PainPointCluster | None, rows: list[tuple[OpportunityEvidence, Signal, str]],
           bundle: scoring.EvidenceBundle) -> dict[str, dict[str, Any]]:
    demand_signals = [s for e, s, _ in rows if e.kind == "demand"]
    feasibility_signals = [s for e, s, _ in rows if e.kind == "feasibility"]
    industries = Counter(i for s in demand_signals for i in (s.industries or []))
    # The problem domain comes from the people describing it; supply-side resources may span other topics.
    topics = Counter(t for s in demand_signals for t in (s.topics or []))
    audience = Counter(a for s in demand_signals for a in (s.audience or []))
    categories = set(cluster.categories or []) if cluster else set()
    regulated = sorted(set(industries) & REGULATED)
    hardware = sorted(set(topics) & HARDWARE_TOPICS)

    if hardware:
        solo = _flag("no", f"涉及硬體相關主題（{'、'.join(hardware)}），通常需要硬體開發與供應鏈。")
        capital = _flag("high", "涉及硬體或機器人，前期成本較高。")
    elif regulated:
        solo = _flag("unknown", f"涉及受監管產業（{'、'.join(regulated)}），需評估法規與合規成本。")
        capital = _flag("unknown", "受監管產業的合規成本難以從現有證據判斷。")
    elif audience.get("developers") or categories & {"repetitive_work", "integration_gap", "missing_features"}:
        solo = _flag("yes", "需求來自開發者或屬於自動化、整合、功能補足類問題，通常可由軟體獨立完成。")
        capital = _flag("low", "純軟體方案，可從小規模開始。")
    else:
        solo = _flag("unknown", "受影響族群與產業資訊不足。")
        capital = _flag("unknown", "證據不足以判斷資金需求。")

    special_data = (_flag("yes", f"涉及 {'、'.join(regulated)} 領域資料，取得與使用可能受限。") if regulated
                    else _flag("unknown", "證據未顯示是否需要特殊資料。"))
    restrictions = (_flag("yes", "需求本身與資料隱私相關，需設計資料最小化與本機處理。") if "privacy" in categories
                    else special_data if regulated else _flag("unknown", "證據未提及資料取得限制。"))
    edge_hits = [s.id for s in feasibility_signals if set(s.topics or []) & EDGE_TOPICS]
    small_models = [i.signal_id for i in bundle.feasibility
                    if i.kind == "model" and (i.license or "") and i.signal_id in {s.id for s in feasibility_signals}]
    edge = (_flag("yes", "相關技術資源中有邊緣、裝置端或小型模型。", edge_hits[:5]) if edge_hits
            else _flag("unknown", "尚未找到可在邊緣裝置執行的相關資源。"))
    open_licensed = [i.signal_id for i in bundle.feasibility
                     if i.license and i.license.lower().startswith(("apache", "mit", "bsd", "mpl", "openrail", "cc"))]
    open_models = (_flag("yes", "找到開放授權的模型或開源專案可作為基礎。", (open_licensed or small_models)[:5])
                   if open_licensed else _flag("unknown", "尚未找到開放授權的相關模型或專案。"))
    span_days = ((cluster.last_seen_at - cluster.first_seen_at).days if cluster and cluster.first_seen_at
                 and cluster.last_seen_at else 0)
    maintenance = (_flag("yes", f"同一問題在 {span_days} 天內反覆出現，屬持續性需求。") if span_days >= 30
                   else _flag("unknown", f"觀察期僅 {span_days} 天，尚無法判斷需求是否長期存在。"))
    social_hits = sorted(set(industries) & SOCIAL_INDUSTRIES)
    social = (_flag("yes", "需求涉及特定弱勢或未被服務的族群。") if "underserved_group" in categories
              else _flag("yes", f"涉及 {'、'.join(social_hits)} 等具公共價值的領域。") if social_hits
              else _flag("unknown", "證據未顯示明確的社會或公益面向。"))
    return {
        "solo_fit": solo, "capital_need": capital, "special_data": special_data, "data_restrictions": restrictions,
        "edge_ai": edge, "open_models": open_models, "long_term_maintenance": maintenance, "social_value": social,
    }


def template_narrative(session: Session, opp: Opportunity, cluster: PainPointCluster | None,
                       rows: list[tuple[OpportunityEvidence, Signal, str]]) -> None:
    demand = [(e, s, k) for e, s, k in rows if e.kind == "demand"]
    competition = [(e, s, k) for e, s, k in rows if e.kind == "competition"]
    feasibility = [(e, s, k) for e, s, k in rows if e.kind == "feasibility"]
    authors = len({(k, s.author) for _, s, k in demand if s.author})
    sources = sorted({k for _, _, k in demand})
    dates = [s.published_at or s.fetched_at for _, s, _ in demand]
    first = min(dates).date().isoformat() if dates else "—"
    last = max(dates).date().isoformat() if dates else "—"

    if opp.narrative_method == "template":
        opp.name = (cluster.title if cluster else opp.name)[:200]
        opp.problem_statement = cluster.title if cluster else opp.problem_statement
        opp.summary = (
            f"{len(demand)} 則公開討論（{authors} 位作者、{len(sources)} 個來源）提到這個問題，"
            f"首次出現 {first}，最近一次 {last}。找到 {len(competition)} 個可能的現有方案與 "
            f"{len(feasibility)} 個相關技術資源。此摘要由規則產生，未經 AI 推論。"
        )
        audience = Counter(a for _, s, _ in demand for a in (s.audience or []))
        opp.target_audience = [a for a, _ in audience.most_common(4)]
    engagement = sum(_engagement(s.metrics or {})[0] for _, s, _ in demand)
    weekly = (cluster.weekly_counts or [])[-4:] if cluster else []
    opp.market_demand = (
        f"{len(demand)} 則需求訊號、{authors} 位作者，來源：{'、'.join(sources) or '—'}；累計互動 {engagement}。"
        + (f"近四週每週出現次數：{'、'.join(str(w['count']) for w in weekly)}。" if weekly else "")
    )
    techs = {t.source_signal_id: t for t in session.scalars(
        select(Technology).where(Technology.source_signal_id.in_([s.id for _, s, _ in rows])))} if rows else {}
    opp.existing_solutions = [
        {"signal_id": s.id, "name": s.title[:160], "url": s.url, "type": s.signal_type, "source": k,
         "similarity": e.similarity, "metrics": s.metrics or {}}
        for e, s, k in sorted(competition, key=lambda r: -(r[0].similarity or 0))
    ]
    opp.oss_resources = [
        {"signal_id": s.id, "name": (techs[s.id].name if s.id in techs else s.title)[:160], "url": s.url,
         "kind": techs[s.id].kind if s.id in techs else s.signal_type,
         "license": techs[s.id].license if s.id in techs else None,
         "maturity": techs[s.id].maturity if s.id in techs else None, "similarity": e.similarity}
        for e, s, k in sorted(feasibility, key=lambda r: -(r[0].similarity or 0))
    ]
    topic_counts = Counter(t for _, s, _ in [*feasibility, *demand] for t in (s.topics or []))
    opp.suggested_technology = [t for t, _ in topic_counts.most_common(6)]
    opp.technical_feasibility = (
        f"找到 {len(feasibility)} 個相關的開源專案、模型或論文。" if feasibility else "尚未找到相關技術資源。"
    )
    risks: list[str] = []
    if len(sources) <= 1:
        risks.append("需求證據集中在單一來源，可能只反映特定社群的聲音。")
    if len(competition) >= 3:
        risks.append(f"已找到 {len(competition)} 個相似的現有方案，需要明確的差異化。")
    if dates and (max(dates) - min(dates)).days < 14:
        risks.append("證據集中在兩週內，可能是短期話題。")
    if len(demand) < 5:
        risks.append(f"樣本僅 {len(demand)} 則，結論容易受個別意見影響。")
    if opp.narrative_method == "template":
        opp.risks = risks
    else:
        opp.risks = list(dict.fromkeys([*(opp.risks or []), *risks]))


def _dimension_snapshot(card: scoring.ScoreCard) -> list[Any]:
    return [(d.key, d.score, d.confidence) for d in card.dimensions]


def rescore(session: Session, opp: Opportunity, weights: dict[str, float], bundle: scoring.EvidenceBundle,
            job_id: int | None = None) -> scoring.ScoreCard:
    card = scoring.score(bundle, weights)
    latest = session.scalars(select(OpportunityScore).where(OpportunityScore.opportunity_id == opp.id)
                             .order_by(OpportunityScore.id.desc()).limit(1)).first()
    changed = latest is None or (
        latest.total != card.total or latest.evidence_confidence != card.evidence_confidence
        or [(d["key"], d["score"], d["confidence"]) for d in latest.dimensions] != _dimension_snapshot(card)
        or latest.weights != card.weights
    )
    if changed:
        data = card.as_dict()
        session.add(OpportunityScore(opportunity_id=opp.id, total=card.total, coverage=card.coverage,
                                     evidence_confidence=card.evidence_confidence, weights=card.weights,
                                     dimensions=data["dimensions"], scoring_version=card.version))
        if latest is not None and (latest.total != card.total or latest.evidence_confidence != card.evidence_confidence):
            before = "證據不足" if latest.total is None else f"{latest.total:.0f}"
            after = "證據不足" if card.total is None else f"{card.total:.0f}"
            _history(session, opp, "score_changed", f"分數 {before} → {after}（可信度 {card.evidence_confidence}）",
                     {"before": latest.total, "after": card.total, "confidence": card.evidence_confidence}, job_id)
    opp.score_total = card.total
    opp.score_coverage = card.coverage
    opp.evidence_confidence = card.evidence_confidence
    return card


def apply_ai_narrative(session: Session, opp: Opportunity, rows: list[tuple[OpportunityEvidence, Signal, str]],
                       ai: AIService, job_id: int | None = None) -> bool:
    evidence: dict[str, list[dict[str, Any]]] = {"demand": [], "competition": [], "feasibility": []}
    for e, s, k in rows:
        if s.injection_flag:
            continue
        bucket = evidence[e.kind]
        if len(bucket) < (12 if e.kind == "demand" else 8):
            bucket.append({"id": s.id, "title": s.title, "text": e.note or s.summary, "source": k})
    if len(evidence["demand"]) < 2:
        return False
    try:
        narrative = ai.narrate_opportunity(evidence)
    except AIUnavailable as exc:
        log.info("AI narrative skipped for opportunity %s: %s", opp.id, exc)
        return False
    opp.name = narrative.name or opp.name
    opp.summary = narrative.executive_summary
    opp.problem_statement = narrative.problem_statement or opp.problem_statement
    opp.target_audience = narrative.target_audience
    opp.differentiation = narrative.differentiation
    opp.business_model = narrative.business_model
    opp.mvp_scope = narrative.mvp_scope
    opp.risks = narrative.risks
    opp.assessments = {**(opp.assessments or {}), "validation_steps": {
        "value": "draft", "items": narrative.validation_steps, "rationale": "AI 草擬的驗證步驟", "method": ai.method_label,
        "evidence_ids": narrative.cited_signal_ids}}
    opp.narrative_method = ai.method_label
    opp.narrative_updated_at = datetime.now(UTC)
    _history(session, opp, "narrative_updated", f"AI 依 {len(narrative.cited_signal_ids)} 筆證據更新機會敘述",
             {"method": ai.method_label, "cited": narrative.cited_signal_ids}, job_id)
    return True


def refresh(session: Session, opp: Opportunity, values: dict[str, Any], job_id: int | None = None,
            ai: AIService | None = None, link_new: bool = True) -> dict[str, Any]:
    """Re-link evidence, re-assess, re-narrate (template, optionally AI) and re-score one opportunity."""
    cluster = session.get(PainPointCluster, opp.cluster_id) if opp.cluster_id else None
    added = {"demand": 0, "competition": 0, "feasibility": 0}
    if cluster is not None and link_new:
        added["demand"] = link_demand(session, opp, cluster, job_id)
        added.update(link_supply(session, opp, cluster, job_id))
        session.flush()
    if any(added.values()):
        parts = [f"{label} {added[key]} 筆" for key, label in
                 (("demand", "需求證據"), ("competition", "競品證據"), ("feasibility", "技術證據")) if added[key]]
        _history(session, opp, "evidence_added", "新增" + "、".join(parts), added, job_id)
    rows = evidence_rows(session, opp)
    bundle = build_bundle(session, opp, cluster, rows)
    opp.assessments = {**{k: v for k, v in (opp.assessments or {}).items() if k == "validation_steps"},
                       **assess(cluster, rows, bundle)}
    bundle.assessments = opp.assessments
    template_narrative(session, opp, cluster, rows)
    if ai is not None and ai.enabled:
        apply_ai_narrative(session, opp, rows, ai, job_id)
    card = rescore(session, opp, values["scoring_weights"], bundle, job_id)
    dates = [s.published_at or s.fetched_at for _, s, _ in rows]
    opp.evidence_count = len(rows)
    opp.demand_count = sum(1 for e, _, _ in rows if e.kind == "demand")
    opp.first_seen_at = min(dates) if dates else opp.first_seen_at
    opp.last_evidence_at = max(e.added_at for e, _, _ in rows) if rows else opp.last_evidence_at
    session.flush()
    return {"added": added, "total": card.total, "confidence": card.evidence_confidence}
