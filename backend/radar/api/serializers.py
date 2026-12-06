"""Model -> JSON helpers shared by the API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from radar.ai.schemas import PAIN_CATEGORIES, SIGNAL_TYPES
from radar.models import (
    Alert,
    Bookmark,
    DataSource,
    Job,
    Opportunity,
    OpportunityEvidence,
    PainPointCluster,
    ResearchNote,
    Signal,
    Startup,
    Technology,
    WatchItem,
)


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def bookmarked_ids(session: Session, target_type: str, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    return set(session.scalars(select(Bookmark.target_id).where(Bookmark.target_type == target_type,
                                                                Bookmark.target_id.in_(ids))))


def watched_ids(session: Session, kind: str, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    return {target: watch_id for watch_id, target in session.execute(
        select(WatchItem.id, WatchItem.target_id).where(WatchItem.kind == kind, WatchItem.target_id.in_(ids)))}


def signal_out(signal: Signal, source: DataSource | None, bookmarked: bool = False, full: bool = False) -> dict[str, Any]:
    summary = signal.summary if full else (signal.summary[:500] + ("…" if len(signal.summary) > 500 else ""))
    return {
        "id": signal.id,
        "title": signal.title,
        "summary": summary,
        "url": signal.url,
        "source": {"key": source.key, "name": source.name, "region": source.region} if source else None,
        "signal_type": signal.signal_type,
        "type_label": SIGNAL_TYPES.get(signal.signal_type, signal.signal_type),
        "published_at": iso(signal.published_at),
        "fetched_at": iso(signal.fetched_at),
        "author": signal.author,
        "region": signal.region,
        "language": signal.language,
        "metrics": signal.metrics or {},
        "tags": signal.tags or [],
        "topics": signal.topics or [],
        "industries": signal.industries or [],
        "audience": signal.audience or [],
        "pain_categories": [{"key": c, "label": PAIN_CATEGORIES.get(c, c)} for c in (signal.pain_categories or [])],
        "classification": {
            "method": signal.classification_method,
            "confidence": signal.classification_confidence,
            "rationale": signal.classification_rationale or [],
        },
        "duplicate_of_id": signal.duplicate_of_id,
        "duplicate_reason": signal.duplicate_reason,
        "injection_flag": signal.injection_flag,
        "processed": signal.processed_at is not None,
        "bookmarked": bookmarked,
    }


def cluster_out(cluster: PainPointCluster, opportunity_id: int | None = None, bookmarked: bool = False,
                sample: str | None = None) -> dict[str, Any]:
    return {
        "id": cluster.id,
        "title": cluster.title,
        "description": cluster.description,
        "keywords": cluster.keywords or [],
        "categories": [{"key": c, "label": PAIN_CATEGORIES.get(c, c)} for c in (cluster.categories or [])],
        "audience": cluster.audience or [],
        "mention_count": cluster.mention_count,
        "author_count": cluster.author_count,
        "source_count": cluster.source_count,
        "first_seen_at": iso(cluster.first_seen_at),
        "last_seen_at": iso(cluster.last_seen_at),
        "weekly_counts": cluster.weekly_counts or [],
        "momentum": cluster.momentum,
        "label_method": cluster.label_method,
        "unsolved": cluster.unsolved,
        "status": cluster.status,
        "opportunity_id": opportunity_id,
        "bookmarked": bookmarked,
        "sample_quote": sample,
    }


def evidence_counts(session: Session, opp_ids: list[int]) -> dict[int, dict[str, int]]:
    counts: dict[int, dict[str, int]] = {i: {"demand": 0, "competition": 0, "feasibility": 0} for i in opp_ids}
    if not opp_ids:
        return counts
    for opp_id, kind, n in session.execute(
        select(OpportunityEvidence.opportunity_id, OpportunityEvidence.kind, func.count(OpportunityEvidence.id))
        .where(OpportunityEvidence.opportunity_id.in_(opp_ids)).group_by(OpportunityEvidence.opportunity_id,
                                                                         OpportunityEvidence.kind)):
        counts[opp_id][kind] = n
    return counts


def evidence_traces(session: Session, opp_ids: list[int], limit: int = 80) -> dict[int, list[dict[str, Any]]]:
    traces: dict[int, list[dict[str, Any]]] = {i: [] for i in opp_ids}
    if not opp_ids:
        return traces
    rows = session.execute(
        select(OpportunityEvidence.opportunity_id, OpportunityEvidence.kind, Signal.id,
               func.coalesce(Signal.published_at, Signal.fetched_at))
        .join(Signal, Signal.id == OpportunityEvidence.signal_id)
        .where(OpportunityEvidence.opportunity_id.in_(opp_ids))
    ).all()
    for opp_id, kind, signal_id, moment in rows:
        if len(traces[opp_id]) < limit:
            traces[opp_id].append({"kind": kind, "signal_id": signal_id, "at": iso(moment)})
    return traces


def opportunity_summary(opp: Opportunity, counts: dict[str, int], trace: list[dict[str, Any]],
                        cluster: PainPointCluster | None, bookmarked: bool = False,
                        watch_id: int | None = None, evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": opp.id,
        "name": opp.name,
        "summary": opp.summary,
        "problem_statement": opp.problem_statement,
        "score_total": opp.score_total,
        "score_coverage": opp.score_coverage,
        "evidence_confidence": opp.evidence_confidence,
        "evidence_count": opp.evidence_count,
        "counts": counts,
        "workspace_status": opp.workspace_status,
        "validation_status": opp.validation_status,
        "narrative_method": opp.narrative_method,
        "target_audience": opp.target_audience or [],
        "first_seen_at": iso(opp.first_seen_at),
        "last_evidence_at": iso(opp.last_evidence_at),
        "updated_at": iso(opp.updated_at),
        "created_at": iso(opp.created_at),
        "cluster": {"id": cluster.id, "momentum": cluster.momentum, "weekly_counts": cluster.weekly_counts or [],
                    "mention_count": cluster.mention_count} if cluster else None,
        "trace": trace,
        "evidence_summary": evidence,
        "bookmarked": bookmarked,
        "watch_id": watch_id,
    }


def startup_out(startup: Startup, signal_url: str | None = None) -> dict[str, Any]:
    return {
        "id": startup.id, "name": startup.name, "website": startup.website, "one_liner": startup.one_liner,
        "description": startup.description, "founded_year": startup.founded_year, "region": startup.region,
        "country": startup.country, "industries": startup.industries or [], "technologies": startup.technologies or [],
        "batch": startup.batch, "funding": startup.funding, "business_model": startup.business_model,
        "status": startup.status, "logo_url": startup.logo_url, "source": startup.source,
        "source_url": startup.source_url or signal_url, "signal_id": startup.first_signal_id,
        "created_at": iso(startup.created_at), "updated_at": iso(startup.updated_at),
    }


def technology_out(tech: Technology, related: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": tech.id, "name": tech.name, "kind": tech.kind, "summary": tech.summary, "url": tech.url,
        "license": tech.license, "hardware": tech.hardware or {}, "maturity": tech.maturity,
        "categories": tech.categories or [], "metrics": tech.metrics or {}, "signal_id": tech.source_signal_id,
        "first_seen_at": iso(tech.first_seen_at), "last_seen_at": iso(tech.last_seen_at),
        "opportunities": related or [],
    }


def job_out(job: Job) -> dict[str, Any]:
    duration = (job.finished_at - job.started_at).total_seconds() if job.finished_at and job.started_at else None
    return {
        "id": job.id, "job_type": job.job_type, "source_key": job.source_key, "status": job.status,
        "trigger": job.trigger, "attempts": job.attempts, "max_attempts": job.max_attempts,
        "run_after": iso(job.run_after), "created_at": iso(job.created_at), "started_at": iso(job.started_at),
        "finished_at": iso(job.finished_at), "duration_s": duration, "error": job.error, "stats": job.stats or {},
        "params": job.params or {},
    }


def note_out(note: ResearchNote) -> dict[str, Any]:
    return {"id": note.id, "opportunity_id": note.opportunity_id, "kind": note.kind, "title": note.title,
            "body": note.body, "created_at": iso(note.created_at), "updated_at": iso(note.updated_at)}


# ---------------------------------------------------------------------------------------------------------
# Agent API projections (/api/agent/v1)
#
# Allow-lists, not deny-lists: only fields that describe public market evidence or Radar's own analysis are
# copied. Personal research state (notes, bookmarks, watches, workspace and validation status), source
# configuration, error messages and raw payloads never appear here.
# ---------------------------------------------------------------------------------------------------------


def method_kind(label: str | None) -> str:
    """`llm` for narratives or classifications produced by a language model, otherwise `rules`."""
    return "llm" if (label or "").startswith("llm:") else "rules"


def evidence_stats(session: Session, opp_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Independence of the evidence behind each opportunity: distinct authors and sources, date span."""
    stats: dict[int, dict[str, Any]] = {
        i: {"demand_mentions": 0, "independent_authors": 0, "independent_sources": 0, "demand_sources": [],
            "competition": 0, "feasibility": 0, "first_evidence_at": None, "last_evidence_at": None}
        for i in opp_ids
    }
    if not opp_ids:
        return stats
    moment = func.coalesce(Signal.published_at, Signal.fetched_at)
    author_key = case((Signal.author.is_not(None), func.concat(Signal.source_id, ":", Signal.author)))
    rows = session.execute(
        select(OpportunityEvidence.opportunity_id, OpportunityEvidence.kind, func.count(OpportunityEvidence.id),
               func.count(func.distinct(author_key)), func.array_agg(func.distinct(DataSource.key)),
               func.min(moment), func.max(moment))
        .join(Signal, Signal.id == OpportunityEvidence.signal_id).join(DataSource, DataSource.id == Signal.source_id)
        .where(OpportunityEvidence.opportunity_id.in_(opp_ids))
        .group_by(OpportunityEvidence.opportunity_id, OpportunityEvidence.kind)
    ).all()
    for opp_id, kind, count, authors, sources, first, last in rows:
        entry = stats[opp_id]
        if kind == "demand":
            entry.update(demand_mentions=count, independent_authors=authors, independent_sources=len(sources or []),
                         demand_sources=sorted(s for s in (sources or []) if s), first_evidence_at=iso(first),
                         last_evidence_at=iso(last))
        else:
            entry[kind] = count
    return stats


def agent_signal(signal: Signal, source: DataSource, pain_quote: str | None = None, full: bool = False) -> dict[str, Any]:
    summary = signal.summary if full else (signal.summary[:400] + ("…" if len(signal.summary) > 400 else ""))
    provenance: dict[str, Any] = {
        "source": source.key, "source_name": source.name,
        "origin": "manual_import" if source.kind == "manual" else "collected",
        "url": signal.url, "published_at": iso(signal.published_at), "fetched_at": iso(signal.fetched_at),
    }
    analysis: dict[str, Any] = {"method": method_kind(signal.classification_method), "label": signal.classification_method,
                                "confidence": signal.classification_confidence}
    if full:
        provenance.update(external_id=signal.external_id, content_hash=signal.content_hash,
                          canonical_url=signal.canonical_url)
        analysis["rationale"] = signal.classification_rationale or []
    return {
        "id": signal.id,
        "title": signal.title,
        "summary": summary,
        "signal_type": signal.signal_type,
        "type_label": SIGNAL_TYPES.get(signal.signal_type, signal.signal_type),
        "author": signal.author,
        "region": signal.region,
        "language": signal.language,
        "topics": signal.topics or [],
        "industries": signal.industries or [],
        "technologies": signal.technologies or [],
        "audience": signal.audience or [],
        "pain_categories": [{"key": c, "label": PAIN_CATEGORIES.get(c, c)} for c in (signal.pain_categories or [])],
        "metrics": signal.metrics or {},
        "pain_quote": pain_quote,
        "provenance": provenance,
        "analysis": analysis,
        "suspected_prompt_injection": signal.injection_flag,
        "duplicate_of_id": signal.duplicate_of_id,
    }


def agent_cluster(cluster: PainPointCluster, opportunity: Opportunity | None,
                  quotes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": cluster.id,
        "title": cluster.title,
        "description": cluster.description,
        "keywords": cluster.keywords or [],
        "categories": [{"key": c, "label": PAIN_CATEGORIES.get(c, c)} for c in (cluster.categories or [])],
        "audience": cluster.audience or [],
        "mention_count": cluster.mention_count,
        "author_count": cluster.author_count,
        "source_count": cluster.source_count,
        "first_seen_at": iso(cluster.first_seen_at),
        "last_seen_at": iso(cluster.last_seen_at),
        "weekly_counts": cluster.weekly_counts or [],
        "momentum": cluster.momentum,
        "unsolved": cluster.unsolved,
        "label": {"method": method_kind(cluster.label_method), "label": cluster.label_method},
        "opportunity": {"id": opportunity.id, "name": opportunity.name, "score_total": opportunity.score_total,
                        "evidence_confidence": opportunity.evidence_confidence} if opportunity else None,
        "sample_quotes": quotes or [],
        "links": {"self": f"/api/agent/v1/pain-points/{cluster.id}", "ui": f"/pain-points/{cluster.id}"},
    }


def agent_startup(startup: Startup) -> dict[str, Any]:
    return {
        "id": startup.id, "name": startup.name, "one_liner": startup.one_liner, "description": startup.description,
        "website": startup.website, "founded_year": startup.founded_year, "region": startup.region,
        "country": startup.country, "industries": startup.industries or [], "technologies": startup.technologies or [],
        "batch": startup.batch, "funding": startup.funding, "business_model": startup.business_model,
        "status": startup.status,
        "provenance": {"source": startup.source, "origin": "manual_import" if startup.source == "manual" else "collected",
                       "url": startup.source_url, "signal_id": startup.first_signal_id,
                       "first_seen_at": iso(startup.created_at), "updated_at": iso(startup.updated_at)},
    }


def agent_technology(tech: Technology, open_license: bool, related: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": tech.id, "name": tech.name, "kind": tech.kind, "summary": tech.summary, "license": tech.license,
        "open_license": open_license, "hardware": tech.hardware or {}, "maturity": tech.maturity,
        "categories": tech.categories or [], "metrics": tech.metrics or {},
        "provenance": {"url": tech.url, "signal_id": tech.source_signal_id, "first_seen_at": iso(tech.first_seen_at),
                       "last_seen_at": iso(tech.last_seen_at)},
        "hardware_note": "硬體需求依參數量估算（見 hardware.basis），不是實測。" if tech.hardware else None,
        "related_opportunities": related or [],
    }


def agent_opportunity(opp: Opportunity, stats: dict[str, Any], cluster: PainPointCluster | None) -> dict[str, Any]:
    return {
        "id": opp.id,
        "name": opp.name,
        "summary": opp.summary,
        "problem_statement": opp.problem_statement,
        "target_audience": opp.target_audience or [],
        "score": {"total": opp.score_total, "coverage": opp.score_coverage, "scale": "0-100", "method": "rules",
                  "meaning": "research priority, not probability of commercial success"},
        "evidence_confidence": opp.evidence_confidence,
        "evidence_summary": stats,
        "pain_point_cluster_id": opp.cluster_id,
        "momentum": cluster.momentum if cluster else None,
        "narrative": {"method": method_kind(opp.narrative_method), "label": opp.narrative_method,
                      "updated_at": iso(opp.narrative_updated_at)},
        "first_seen_at": iso(opp.first_seen_at),
        "last_evidence_at": iso(opp.last_evidence_at),
        "updated_at": iso(opp.updated_at),
        "links": {"evidence": f"/api/agent/v1/opportunities/{opp.id}/evidence",
                  "history": f"/api/agent/v1/opportunities/{opp.id}/history",
                  "brief": f"/api/agent/v1/opportunities/{opp.id}/brief.md",
                  "ui": f"/opportunities/{opp.id}"},
    }


def alert_out(alert: Alert, watch: WatchItem | None) -> dict[str, Any]:
    return {"id": alert.id, "kind": alert.kind, "title": alert.title, "body": alert.body, "payload": alert.payload,
            "read": alert.read_at is not None, "created_at": iso(alert.created_at),
            "watch": {"id": watch.id, "kind": watch.kind, "label": watch.label, "target_id": watch.target_id}
            if watch else None}
