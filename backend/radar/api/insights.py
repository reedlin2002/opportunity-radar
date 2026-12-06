"""Pain points, opportunities (detail, workspace, notes, brief export), startups and technologies."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.orm import Session

from radar import settings_store
from radar.ai.service import AIService
from radar.api.serializers import (
    bookmarked_ids,
    cluster_out,
    evidence_counts,
    evidence_stats,
    evidence_traces,
    iso,
    note_out,
    opportunity_summary,
    signal_out,
    startup_out,
    technology_out,
    watched_ids,
)
from radar.db import get_db
from radar.models import (
    DataSource,
    Opportunity,
    OpportunityEvidence,
    OpportunityHistory,
    OpportunityScore,
    PainPoint,
    PainPointCluster,
    ResearchNote,
    Signal,
    Startup,
    Technology,
)
from radar.pipeline import opportunities as opp_pipeline
from radar.reports import product_brief

router = APIRouter()

WORKSPACE_STATUSES = ["discovered", "researching", "validating", "planned", "building", "launched", "rejected"]
VALIDATION_STATUSES = ["unvalidated", "evidence_found", "validated", "invalidated"]


# ---------------------------------------------------------------------------------------------------------
# Pain points
# ---------------------------------------------------------------------------------------------------------


@router.get("/pain-points")
def list_pain_points(
    q: str | None = None,
    category: str | None = None,
    min_mentions: int = Query(2, ge=1),
    sort: Literal["mentions", "recent", "momentum", "sources"] = "mentions",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(PainPointCluster).where(PainPointCluster.status == "active",
                                           PainPointCluster.mention_count >= min_mentions)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(PainPointCluster.title.ilike(pattern), PainPointCluster.description.ilike(pattern),
                                cast(PainPointCluster.keywords, Text).ilike(pattern)))
    if category:
        query = query.where(PainPointCluster.categories.contains([category]))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = {
        "mentions": [PainPointCluster.mention_count.desc()],
        "recent": [PainPointCluster.last_seen_at.desc().nullslast()],
        "momentum": [PainPointCluster.momentum.desc().nullslast(), PainPointCluster.mention_count.desc()],
        "sources": [PainPointCluster.source_count.desc(), PainPointCluster.mention_count.desc()],
    }[sort]
    clusters = db.scalars(query.order_by(*order, PainPointCluster.id.desc()).offset((page - 1) * page_size)
                          .limit(page_size)).all()
    ids = [c.id for c in clusters]
    opps = {o.cluster_id: o.id for o in db.scalars(select(Opportunity).where(Opportunity.cluster_id.in_(ids)))} if ids else {}
    samples: dict[int, str] = {}
    for pp in db.scalars(select(PainPoint).where(PainPoint.cluster_id.in_(ids)).order_by(PainPoint.id)) if ids else []:
        samples.setdefault(pp.cluster_id, pp.quote)  # type: ignore[arg-type]
    marks = bookmarked_ids(db, "pain_cluster", ids)
    return {"items": [cluster_out(c, opps.get(c.id), c.id in marks, samples.get(c.id)) for c in clusters],
            "total": total, "page": page, "page_size": page_size}


@router.get("/pain-points/{cluster_id}")
def get_pain_point(cluster_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    cluster = db.get(PainPointCluster, cluster_id)
    if cluster is None:
        raise HTTPException(404, "找不到這個痛點群組")
    if cluster.status == "merged" and cluster.merged_into_id:
        return {"redirect_to": cluster.merged_into_id}
    opp = db.scalars(select(Opportunity).where(Opportunity.cluster_id == cluster.id)).first()
    out = cluster_out(cluster, opp.id if opp else None, bool(bookmarked_ids(db, "pain_cluster", [cluster.id])))
    rows = db.execute(
        select(PainPoint, Signal, DataSource).join(Signal, Signal.id == PainPoint.signal_id)
        .join(DataSource, DataSource.id == Signal.source_id)
        .where(PainPoint.cluster_id == cluster.id).order_by(Signal.published_at.desc().nullslast())
    ).tuples().all()
    out["mentions"] = [
        {"pain_point_id": pp.id, "statement": pp.statement, "quote": pp.quote, "method": pp.method,
         "severity": pp.severity, "signal": signal_out(s, src)}
        for pp, s, src in rows
    ]
    solutions: list[dict[str, Any]] = []
    if opp is not None:
        for evidence, signal, source in db.execute(
            select(OpportunityEvidence, Signal, DataSource).join(Signal, Signal.id == OpportunityEvidence.signal_id)
            .join(DataSource, DataSource.id == Signal.source_id)
            .where(OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.kind == "competition")
            .order_by(OpportunityEvidence.similarity.desc().nullslast())
        ).tuples():
            solutions.append({**signal_out(signal, source), "similarity": evidence.similarity})
    elif cluster.centroid is not None:
        for signal, similarity in opp_pipeline._supply_candidates(db, list(cluster.centroid), limit=10):
            if opp_pipeline.classify_supply(signal, similarity) == "competition":
                solutions.append({**signal_out(signal, db.get(DataSource, signal.source_id)),
                                  "similarity": round(similarity, 3)})
    out["existing_solutions"] = solutions
    return out


# ---------------------------------------------------------------------------------------------------------
# Opportunities
# ---------------------------------------------------------------------------------------------------------


def _summaries(db: Session, opps: list[Opportunity]) -> list[dict[str, Any]]:
    ids = [o.id for o in opps]
    counts = evidence_counts(db, ids)
    traces = evidence_traces(db, ids)
    clusters = {c.id: c for c in db.scalars(select(PainPointCluster).where(
        PainPointCluster.id.in_([o.cluster_id for o in opps if o.cluster_id])))} if opps else {}
    marks = bookmarked_ids(db, "opportunity", ids)
    watches = watched_ids(db, "opportunity", ids)
    stats = evidence_stats(db, ids)
    return [opportunity_summary(o, counts[o.id], traces[o.id], clusters.get(o.cluster_id) if o.cluster_id else None,
                                o.id in marks, watches.get(o.id), stats[o.id]) for o in opps]


@router.get("/opportunities")
def list_opportunities(
    q: str | None = None,
    sort: Literal["score", "recent", "evidence", "momentum"] = "score",
    confidence: Literal["any", "low", "medium", "high"] = "any",
    workspace: bool = False,
    bookmarked: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(Opportunity).outerjoin(PainPointCluster, PainPointCluster.id == Opportunity.cluster_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(Opportunity.name.ilike(pattern), Opportunity.summary.ilike(pattern),
                                Opportunity.problem_statement.ilike(pattern)))
    if confidence != "any":
        allowed = {"low": ["low", "medium", "high"], "medium": ["medium", "high"], "high": ["high"]}[confidence]
        query = query.where(Opportunity.evidence_confidence.in_(allowed))
    if workspace:
        query = query.where(Opportunity.workspace_status.is_not(None))
    if bookmarked:
        from radar.models import Bookmark

        query = query.where(Opportunity.id.in_(select(Bookmark.target_id).where(Bookmark.target_type == "opportunity")))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = {
        "score": [Opportunity.score_total.desc().nullslast(), Opportunity.demand_count.desc()],
        "recent": [Opportunity.last_evidence_at.desc().nullslast()],
        "evidence": [Opportunity.evidence_count.desc()],
        "momentum": [PainPointCluster.momentum.desc().nullslast(), Opportunity.score_total.desc().nullslast()],
    }[sort]
    opps = db.scalars(query.order_by(*order, Opportunity.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": _summaries(db, list(opps)), "total": total, "page": page, "page_size": page_size}


def _get_opp(db: Session, opp_id: int) -> Opportunity:
    opp = db.get(Opportunity, opp_id)
    if opp is None:
        raise HTTPException(404, "找不到這個產品機會")
    return opp


@router.get("/opportunities/{opp_id}")
def get_opportunity(opp_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    opp = _get_opp(db, opp_id)
    out = _summaries(db, [opp])[0]
    out.update({
        "market_demand": opp.market_demand, "existing_solutions": opp.existing_solutions or [],
        "differentiation": opp.differentiation, "technical_feasibility": opp.technical_feasibility,
        "suggested_technology": opp.suggested_technology or [], "oss_resources": opp.oss_resources or [],
        "business_model": opp.business_model, "mvp_scope": opp.mvp_scope or [], "risks": opp.risks or [],
        "assessments": opp.assessments or {}, "narrative_updated_at": iso(opp.narrative_updated_at),
        "workspace_added_at": iso(opp.workspace_added_at),
    })
    evidence = db.execute(
        select(OpportunityEvidence, Signal, DataSource).join(Signal, Signal.id == OpportunityEvidence.signal_id)
        .join(DataSource, DataSource.id == Signal.source_id).where(OpportunityEvidence.opportunity_id == opp.id)
        .order_by(OpportunityEvidence.kind, OpportunityEvidence.similarity.desc().nullslast(), Signal.published_at.desc())
    ).tuples().all()
    out["evidence"] = [
        {"id": e.id, "kind": e.kind, "similarity": e.similarity, "quote": e.note, "added_at": iso(e.added_at),
         "signal": signal_out(s, src)}
        for e, s, src in evidence
    ]
    scores = db.scalars(select(OpportunityScore).where(OpportunityScore.opportunity_id == opp.id)
                        .order_by(OpportunityScore.id.desc()).limit(50)).all()
    out["score"] = ({"total": scores[0].total, "coverage": scores[0].coverage,
                     "evidence_confidence": scores[0].evidence_confidence, "weights": scores[0].weights,
                     "dimensions": scores[0].dimensions, "version": scores[0].scoring_version,
                     "created_at": iso(scores[0].created_at)} if scores else None)
    out["score_history"] = [{"total": s.total, "confidence": s.evidence_confidence, "created_at": iso(s.created_at)}
                            for s in reversed(scores)]
    out["history"] = [{"id": h.id, "event_type": h.event_type, "summary": h.summary, "data": h.data,
                       "created_at": iso(h.created_at)}
                      for h in db.scalars(select(OpportunityHistory).where(OpportunityHistory.opportunity_id == opp.id)
                                          .order_by(OpportunityHistory.id.desc()).limit(100))]
    out["notes"] = [note_out(n) for n in db.scalars(select(ResearchNote).where(ResearchNote.opportunity_id == opp.id)
                                                    .order_by(ResearchNote.created_at.desc()))]
    return out


class OpportunityPatch(BaseModel):
    workspace_status: str | None = Field(default=None)
    validation_status: str | None = None
    clear_workspace: bool = False


@router.patch("/opportunities/{opp_id}")
def update_opportunity(opp_id: int, body: OpportunityPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    opp = _get_opp(db, opp_id)
    changes = []
    if body.clear_workspace and opp.workspace_status is not None:
        changes.append(f"移出工作區（原為 {opp.workspace_status}）")
        opp.workspace_status = None
    if body.workspace_status is not None:
        if body.workspace_status not in WORKSPACE_STATUSES:
            raise HTTPException(400, "不支援的工作區狀態")
        if opp.workspace_status != body.workspace_status:
            changes.append(f"工作區狀態 {opp.workspace_status or '未加入'} → {body.workspace_status}")
            if opp.workspace_status is None:
                opp.workspace_added_at = datetime.now(UTC)
            opp.workspace_status = body.workspace_status
    if body.validation_status is not None:
        if body.validation_status not in VALIDATION_STATUSES:
            raise HTTPException(400, "不支援的驗證狀態")
        if opp.validation_status != body.validation_status:
            changes.append(f"驗證狀態 {opp.validation_status} → {body.validation_status}")
            opp.validation_status = body.validation_status
    if changes:
        db.add(OpportunityHistory(opportunity_id=opp.id, event_type="status_changed", summary="；".join(changes),
                                  data=body.model_dump()))
    db.flush()
    return get_opportunity(opp.id, db)


@router.post("/opportunities/{opp_id}/analyze")
def analyze_opportunity(opp_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Re-link evidence and re-score now; uses the configured AI provider for the narrative when available."""
    opp = _get_opp(db, opp_id)
    ai = AIService(db)
    values = settings_store.get_all(db)
    before = opp.narrative_updated_at
    result = opp_pipeline.refresh(db, opp, values, ai=ai if ai.enabled else None)
    result["ai_used"] = opp.narrative_updated_at != before
    result["ai_enabled"] = ai.enabled
    db.flush()
    return {"result": result, "opportunity": get_opportunity(opp.id, db)}


@router.get("/opportunities/{opp_id}/brief.md")
def export_brief(opp_id: int, db: Session = Depends(get_db)) -> Response:
    opp = _get_opp(db, opp_id)
    markdown = product_brief(db, opp)
    slug = re.sub(r"[^\w\-]+", "-", opp.name.lower())[:50].strip("-") or f"opportunity-{opp.id}"
    filename = f"radar-brief-{opp.id}-{slug}.md"
    ascii_name = filename.encode("ascii", "ignore").decode() or f"radar-brief-{opp.id}.md"
    return Response(markdown, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=\"{ascii_name}\""})


class NoteIn(BaseModel):
    kind: Literal["note", "validation", "competitor", "idea"] = "note"
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=20000)


@router.post("/opportunities/{opp_id}/notes", status_code=201)
def add_note(opp_id: int, body: NoteIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    opp = _get_opp(db, opp_id)
    note = ResearchNote(opportunity_id=opp.id, kind=body.kind, title=body.title.strip(), body=body.body)
    db.add(note)
    db.add(OpportunityHistory(opportunity_id=opp.id, event_type="note_added", summary=f"新增研究筆記：{note.title}",
                              data={"kind": body.kind}))
    db.flush()
    return note_out(note)


@router.patch("/notes/{note_id}")
def update_note(note_id: int, body: NoteIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    note = db.get(ResearchNote, note_id)
    if note is None:
        raise HTTPException(404, "找不到這則筆記")
    note.kind, note.title, note.body = body.kind, body.title.strip(), body.body
    note.updated_at = datetime.now(UTC)
    db.flush()
    return note_out(note)


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    note = db.get(ResearchNote, note_id)
    if note is None:
        raise HTTPException(404, "找不到這則筆記")
    db.delete(note)
    return {"deleted": note_id}


@router.get("/workspace")
def workspace(db: Session = Depends(get_db)) -> dict[str, Any]:
    opps = db.scalars(select(Opportunity).where(Opportunity.workspace_status.is_not(None))
                      .order_by(Opportunity.workspace_added_at.desc().nullslast())).all()
    summaries = {s["id"]: s for s in _summaries(db, list(opps))}
    notes = dict(db.execute(select(ResearchNote.opportunity_id, func.count(ResearchNote.id))
                            .group_by(ResearchNote.opportunity_id)).tuples().all())
    columns = []
    for status in WORKSPACE_STATUSES:
        items = [{**summaries[o.id], "note_count": notes.get(o.id, 0)} for o in opps if o.workspace_status == status]
        columns.append({"status": status, "items": items})
    return {"columns": columns, "total": len(opps)}


# ---------------------------------------------------------------------------------------------------------
# Startups and technologies
# ---------------------------------------------------------------------------------------------------------


@router.get("/startups")
def list_startups(
    q: str | None = None, batch: str | None = None, industry: str | None = None, region: str | None = None,
    source: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(Startup)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(Startup.name.ilike(pattern), Startup.one_liner.ilike(pattern),
                                Startup.description.ilike(pattern)))
    if batch:
        query = query.where(Startup.batch == batch)
    if industry:
        query = query.where(Startup.industries.contains([industry]))
    if region:
        query = query.where(Startup.region == region)
    if source:
        query = query.where(Startup.source == source)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    startups = db.scalars(query.order_by(Startup.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    batches = [b for b in db.scalars(select(Startup.batch).where(Startup.batch.is_not(None)).distinct()) if b]
    industries = sorted({i for row in db.scalars(select(Startup.industries)) for i in (row or [])})
    return {"items": [startup_out(s) for s in startups], "total": total, "page": page, "page_size": page_size,
            "facets": {"batches": sorted(batches, reverse=True), "industries": industries}}


@router.get("/technologies")
def list_technologies(
    q: str | None = None, kind: str | None = None, category: str | None = None, maturity: str | None = None,
    open_license: bool = False, sort: Literal["recent", "popular"] = "recent",
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(Technology)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(Technology.name.ilike(pattern), Technology.summary.ilike(pattern)))
    if kind:
        query = query.where(Technology.kind == kind)
    if category:
        query = query.where(Technology.categories.contains([category]))
    if maturity:
        query = query.where(Technology.maturity == maturity)
    if open_license:
        query = query.where(or_(*[Technology.license.ilike(f"{p}%") for p in
                                  ("apache", "mit", "bsd", "mpl", "openrail", "cc", "gpl", "lgpl", "agpl")]))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = [Technology.last_seen_at.desc()] if sort == "recent" else [Technology.id.desc()]
    techs = db.scalars(query.order_by(*order).offset((page - 1) * page_size).limit(page_size)).all()
    if sort == "popular":
        def popularity(t: Technology) -> float:
            m = t.metrics or {}
            return m.get("stars", 0) + m.get("likes", 0) * 5 + m.get("trending", 0) * 10
        techs = sorted(techs, key=popularity, reverse=True)
    signal_ids = [t.source_signal_id for t in techs if t.source_signal_id]
    related: dict[int, list[dict[str, Any]]] = {}
    if signal_ids:
        for signal_id, opp_id, name in db.execute(
            select(OpportunityEvidence.signal_id, Opportunity.id, Opportunity.name)
            .join(Opportunity, Opportunity.id == OpportunityEvidence.opportunity_id)
            .where(OpportunityEvidence.signal_id.in_(signal_ids))):
            related.setdefault(signal_id, []).append({"id": opp_id, "name": name})
    categories = sorted({c for row in db.scalars(select(Technology.categories)) for c in (row or [])})
    return {"items": [technology_out(t, related.get(t.source_signal_id or -1)) for t in techs], "total": total,
            "page": page, "page_size": page_size, "facets": {"categories": categories}}
