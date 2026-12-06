"""Pipeline orchestration.

process_pending: Normalization (done at ingest) -> Deduplication -> Classification -> Entity Extraction ->
Embedding -> Pain extraction -> Semantic Clustering -> Evidence Analysis -> Opportunity Discovery -> Tracking.
analyze: the daily pass (cluster merges, momentum refresh, re-scoring, optional AI narratives).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar import settings_store
from radar.ai.embeddings import get_embedder
from radar.ai.guard import detect_injection
from radar.ai.service import AIService, AIUnavailable
from radar.models import (
    DataSource,
    Opportunity,
    PainPoint,
    PainPointCluster,
    Signal,
    SignalClassification,
)
from radar.pipeline import cluster as clustering
from radar.pipeline import dedup, entities, opportunities, tracking
from radar.pipeline.classify import ClassifierInput, classify
from radar.pipeline.entities import facts_for

log = logging.getLogger(__name__)

PIPELINE_VERSION = 1
LLM_BATCH = 8


def _signal_text(signal: Signal) -> str:
    return f"{signal.title}\n{signal.summary[:1200]}"


def _apply_rules(session: Session, signal: Signal, source_key: str) -> tuple[Any, dict[str, Any]]:
    facts = facts_for(session, signal)
    result = classify(ClassifierInput(
        source_key=source_key, title=signal.title, summary=signal.summary, tags=list(signal.tags or []),
        type_hint=signal.signal_type if signal.signal_type in {"research_paper", "technology_release",
                                                               "open_source_project"} else None,
        extra=facts, region=signal.region if signal.region != "global" else None, language=signal.language,
    ))
    signal.signal_type = result.signal_type
    signal.topics, signal.industries, signal.audience = result.topics, result.industries, result.audience
    signal.pain_categories = result.pain_categories
    signal.classification_method = "rules"
    signal.classification_confidence = result.confidence
    signal.classification_rationale = result.rationale
    signal.region = result.region
    signal.language = result.language
    session.add(SignalClassification(signal_id=signal.id, method="rules", model=None, prompt_version="rules-v1",
                                     result={"signal_type": result.signal_type, "topics": result.topics,
                                             "pain_categories": result.pain_categories, "is_pain": result.is_pain,
                                             "rationale": result.rationale},
                                     confidence=result.confidence))
    return result, facts


def process_pending(session: Session, job_id: int | None = None, limit: int = 600,
                    ai: AIService | None = None) -> dict[str, Any]:
    values = settings_store.get_all(session)
    ai = ai if ai is not None else AIService(session, job_id)
    stats: dict[str, Any] = {"processed": 0, "duplicates": 0, "pain_points": 0, "clusters_touched": 0,
                             "opportunities_created": 0, "opportunities_updated": 0, "alerts": 0, "llm_analyzed": 0,
                             "llm_note": None, "injection_flags": 0}
    pending = session.scalars(select(Signal).where(Signal.processed_at.is_(None)).order_by(Signal.id).limit(limit)).all()
    if not pending:
        stats["alerts"] = tracking.evaluate(session)
        return stats
    source_keys = {s.id: s.key for s in session.scalars(select(DataSource))}
    existing_opps = {o.cluster_id for o in session.scalars(select(Opportunity)) if o.cluster_id}

    # 1) exact de-duplication
    live: list[Signal] = []
    for signal in pending:
        primary, reason = dedup.exact_duplicate_of(session, signal)
        if primary is not None:
            signal.duplicate_of_id, signal.duplicate_reason = primary, reason
            stats["duplicates"] += 1
        live.append(signal)
    session.flush()

    # 2) rules classification + injection screening (duplicates too, so their type is displayable)
    rules: dict[int, Any] = {}
    for signal in live:
        result, _facts = _apply_rules(session, signal, source_keys.get(signal.source_id, ""))
        rules[signal.id] = result
        hits = detect_injection(_signal_text(signal))
        signal.injection_flag = bool(hits)
        if hits:
            stats["injection_flags"] += 1
            signal.classification_rationale = [*signal.classification_rationale, f"疑似提示注入：{', '.join(hits)}"]
    session.flush()

    # 3) optional LLM refinement for discussion-like signals (never for flagged content)
    llm_results: dict[int, Any] = {}
    candidates = [s for s in live if s.duplicate_of_id is None and not s.injection_flag
                  and s.signal_type not in {"research_paper", "technology_release", "open_source_project"}]
    if ai.enabled and candidates:
        for start in range(0, len(candidates), LLM_BATCH):
            batch = candidates[start:start + LLM_BATCH]
            try:
                results = ai.analyze_signals([
                    {"id": s.id, "source": source_keys.get(s.source_id, ""), "title": s.title, "text": s.summary}
                    for s in batch
                ])
            except AIUnavailable as exc:
                stats["llm_note"] = str(exc)[:300]
                break
            llm_results.update(results)
        for signal in candidates:
            analysis = llm_results.get(signal.id)
            if analysis is None:
                continue
            signal.signal_type = analysis.signal_type
            signal.pain_categories = list(analysis.pain_categories)
            signal.topics = list(dict.fromkeys([*signal.topics, *analysis.topics]))[:8]
            signal.industries = list(dict.fromkeys([*signal.industries, *analysis.industries]))[:6]
            signal.audience = list(dict.fromkeys([*analysis.audience, *signal.audience]))[:6]
            signal.classification_method = ai.method_label
            signal.classification_confidence = analysis.confidence
            signal.classification_rationale = [f"AI 分類（{ai.method_label}）", *signal.classification_rationale]
            session.add(SignalClassification(signal_id=signal.id, method="llm", model=ai.method_label,
                                             prompt_version="sa-v1", result=analysis.model_dump(),
                                             confidence=analysis.confidence))
        stats["llm_analyzed"] = len(llm_results)

    # 4) embeddings + semantic de-duplication
    embedder = get_embedder()
    to_embed = [s for s in live if s.duplicate_of_id is None]
    if to_embed:
        vectors = embedder.embed([_signal_text(s) for s in to_embed])
        for signal, vector in zip(to_embed, vectors, strict=True):
            signal.embedding = vector.tolist()
            signal.embedding_model = embedder.name
        session.flush()
        for signal in to_embed:
            primary = dedup.semantic_duplicate_of(session, signal)
            if primary is not None:
                signal.duplicate_of_id, signal.duplicate_reason = primary, "semantic"
                stats["duplicates"] += 1
        session.flush()

    # 5) entities, startups, technologies
    for signal in live:
        if signal.duplicate_of_id is None:
            analysis = llm_results.get(signal.id)
            entities.extract(session, signal, source_keys.get(signal.source_id, ""),
                             companies=list(analysis.companies) if analysis else None)
    session.flush()

    # 6) pain points (verbatim quote required)
    new_pain: list[PainPoint] = []
    for signal in live:
        if signal.duplicate_of_id is not None:
            continue
        analysis = llm_results.get(signal.id)
        rule = rules[signal.id]
        if analysis is not None and analysis.is_pain_point and analysis.evidence_quote:
            statement, quote, method = analysis.problem_statement or analysis.evidence_quote, analysis.evidence_quote, ai.method_label
            categories, audience = list(analysis.pain_categories), list(analysis.audience)
        elif analysis is None and rule.is_pain and rule.pain_sentence:
            statement, quote, method = rule.pain_sentence, rule.pain_sentence, "rules"
            categories, audience = rule.pain_categories, rule.audience
        else:
            continue
        if session.scalars(select(PainPoint).where(PainPoint.signal_id == signal.id)).first():
            continue
        facts = facts_for(session, signal)
        context = facts.get("story_title") or (facts.get("repository") if facts.get("kind") == "issue" else None)
        pain = PainPoint(signal_id=signal.id, statement=statement[:600], quote=quote[:600], categories=categories,
                         audience=audience, severity=rule.severity, method=method)
        pain.embedding = embedder.embed_one(clustering.clustering_text(statement, context)).tolist()
        session.add(pain)
        new_pain.append(pain)
    session.flush()
    stats["pain_points"] = len(new_pain)

    # 7) clustering
    touched: dict[int, PainPointCluster] = {}
    threshold = float(values["cluster_assign_threshold"])
    for pain in new_pain:
        cluster = clustering.assign(session, pain, threshold)
        touched[cluster.id] = cluster
        session.flush()
    now = datetime.now(UTC)
    for cluster in touched.values():
        clustering.refresh(session, cluster, now)
    stats["clusters_touched"] = len(touched)
    session.flush()

    # 8) opportunities: new or grown clusters, then supply-side updates to existing opportunities
    for cluster in touched.values():
        opp = opportunities.ensure_for_cluster(session, cluster, values, job_id)
        if opp is None:
            continue
        opportunities.refresh(session, opp, values, job_id)
        if cluster.id in existing_opps:
            stats["opportunities_updated"] += 1
        else:
            stats["opportunities_created"] += 1
    supply_updates = opportunities.link_new_supply(session, [s for s in live if s.duplicate_of_id is None], job_id)
    for opp_id, added in supply_updates.items():
        opp = session.get(Opportunity, opp_id)
        if opp is None:
            continue
        opportunities._history(session, opp, "evidence_added",
                               f"新增競品證據 {added['competition']} 筆、技術證據 {added['feasibility']} 筆",
                               added, job_id)
        opportunities.refresh(session, opp, values, job_id, link_new=False)
        stats["opportunities_updated"] += 1

    # 9) mark processed, then tracking
    for signal in live:
        signal.processed_at = now
        signal.pipeline_version = PIPELINE_VERSION
    stats["processed"] = len(live)
    session.flush()
    stats["alerts"] = tracking.evaluate(session, now)
    return stats


def analyze(session: Session, job_id: int | None = None, ai: AIService | None = None,
            narrative_limit: int = 5) -> dict[str, Any]:
    """Daily pass: merge clusters, refresh momentum, re-score everything, refresh AI narratives (budgeted)."""
    values = settings_store.get_all(session)
    ai = ai if ai is not None else AIService(session, job_id)
    merges = clustering.merge_similar(session, float(values["cluster_merge_threshold"]))
    now = datetime.now(UTC)
    clusters = session.scalars(select(PainPointCluster).where(PainPointCluster.status == "active")).all()
    for cluster in clusters:
        clustering.refresh(session, cluster, now)
        opp = opportunities.ensure_for_cluster(session, cluster, values, job_id)
        if opp is not None:
            session.flush()
    narrated = 0
    opps = session.scalars(select(Opportunity).order_by(Opportunity.score_total.desc().nullslast())).all()
    for opp in opps:
        use_ai = None
        if ai.enabled and narrated < narrative_limit and (
            opp.narrative_updated_at is None or (opp.last_evidence_at and opp.last_evidence_at > opp.narrative_updated_at)
        ):
            use_ai = ai
        before = opp.narrative_updated_at
        opportunities.refresh(session, opp, values, job_id, ai=use_ai)
        if opp.narrative_updated_at != before:
            narrated += 1
    stats = {"merged_clusters": len(merges), "clusters": len(clusters), "opportunities": len(opps),
             "ai_narratives": narrated, "alerts": tracking.evaluate(session, now)}
    session.flush()
    return stats


def summarize_clusters_with_ai(session: Session, ai: AIService, limit: int = 5) -> int:
    """Optional: AI titles/descriptions for the largest clusters (grounded, cited)."""
    if not ai.enabled:
        return 0
    done = 0
    clusters = session.scalars(select(PainPointCluster).where(PainPointCluster.status == "active",
                                                              PainPointCluster.mention_count >= 3)
                               .order_by(PainPointCluster.mention_count.desc()).limit(limit)).all()
    for cluster in clusters:
        rows = session.execute(select(PainPoint, Signal).join(Signal, Signal.id == PainPoint.signal_id)
                               .where(PainPoint.cluster_id == cluster.id, Signal.injection_flag.is_(False))
                               .limit(15)).all()
        try:
            summary = ai.summarize_cluster([{"id": s.id, "quote": pp.quote, "statement": pp.statement} for pp, s in rows])
        except AIUnavailable:
            break
        if len(summary.cited_signal_ids) < 2:
            continue
        cluster.title, cluster.description = summary.title, summary.description
        cluster.audience = summary.audience or cluster.audience
        cluster.unsolved = summary.unsolved
        cluster.label_method = ai.method_label
        done += 1
    session.flush()
    return done
