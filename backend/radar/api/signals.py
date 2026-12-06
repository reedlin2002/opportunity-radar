"""Signal Feed, bookmarks and global search."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Integer, and_, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar.ai.embeddings import get_embedder
from radar.api.serializers import bookmarked_ids, cluster_out, iso, signal_out, startup_out, technology_out
from radar.db import get_db
from radar.models import (
    Bookmark,
    DataSource,
    Entity,
    Opportunity,
    OpportunityEvidence,
    PainPoint,
    PainPointCluster,
    RawSignal,
    Signal,
    SignalClassification,
    SignalEntity,
    Startup,
    Technology,
)

router = APIRouter()
SEMANTIC_MAX_DISTANCE = 0.62


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _engagement_expr() -> Any:
    def metric(key: str) -> Any:
        return func.coalesce(cast(Signal.metrics[key].astext, Integer), 0)

    return metric("points") + metric("comments") + metric("reactions") + metric("stars") + metric("likes")


def _keyword_condition(q: str) -> Any:
    pattern = f"%{q}%"
    return or_(Signal.search_vector.op("@@")(func.websearch_to_tsquery("simple", q)),
               Signal.title.ilike(pattern), Signal.summary.ilike(pattern))


@router.get("/signals")
def list_signals(
    q: str | None = None,
    type: str | None = None,  # noqa: A002 - query parameter name
    source: str | None = None,
    region: str | None = None,
    topic: str | None = None,
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    bookmarked: bool = False,
    include_duplicates: bool = False,
    sort: Literal["relevance", "recent", "engagement"] = "recent",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conditions: list[Any] = []
    if not include_duplicates:
        conditions.append(Signal.duplicate_of_id.is_(None))
    if types := _csv(type):
        conditions.append(Signal.signal_type.in_(types))
    if sources := _csv(source):
        conditions.append(DataSource.key.in_(sources))
    if region:
        conditions.append(Signal.region == region)
    if topic:
        conditions.append(Signal.topics.contains([topic]))
    moment = func.coalesce(Signal.published_at, Signal.fetched_at)
    if date_from:
        conditions.append(moment >= datetime.combine(date_from, time.min))
    if date_to:
        conditions.append(moment < datetime.combine(date_to + timedelta(days=1), time.min))
    if bookmarked:
        conditions.append(Signal.id.in_(select(Bookmark.target_id).where(Bookmark.target_type == "signal")))

    relevance = None
    q = (q or "").strip()
    if q:
        keyword = _keyword_condition(q)
        query_vector = get_embedder().embed_one(q).tolist()
        distance = Signal.embedding.cosine_distance(query_vector)
        conditions.append(or_(keyword, and_(Signal.embedding.is_not(None), distance < SEMANTIC_MAX_DISTANCE)))
        relevance = func.coalesce(1 - distance, 0) + cast(keyword, Integer) * 0.35
    base = select(Signal, DataSource).join(DataSource, DataSource.id == Signal.source_id).where(*conditions)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    if sort == "relevance" and relevance is not None:
        order = [relevance.desc(), Signal.id.desc()]
    elif sort == "engagement":
        order = [_engagement_expr().desc(), Signal.id.desc()]
    else:
        order = [moment.desc().nullslast(), Signal.id.desc()]
    rows = db.execute(base.order_by(*order).offset((page - 1) * page_size).limit(page_size)).tuples().all()
    marks = bookmarked_ids(db, "signal", [s.id for s, _ in rows])
    quotes = dict(db.execute(select(PainPoint.signal_id, PainPoint.quote).where(
        PainPoint.signal_id.in_([s.id for s, _ in rows]))).tuples().all()) if rows else {}
    items = [{**signal_out(s, src, s.id in marks), "pain_quote": quotes.get(s.id)} for s, src in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "semantic": bool(q)}


@router.get("/signals/{signal_id}")
def get_signal(signal_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    signal = db.get(Signal, signal_id)
    if signal is None:
        raise HTTPException(404, "找不到這則訊號")
    source = db.get(DataSource, signal.source_id)
    raw = db.get(RawSignal, signal.raw_signal_id)
    out = signal_out(signal, source, bool(bookmarked_ids(db, "signal", [signal.id])), full=True)
    out["raw"] = {
        "external_id": signal.external_id, "content_hash": signal.content_hash, "fetched_at": iso(raw.fetched_at) if raw else None,
        "canonical_url": signal.canonical_url, "embedding_model": signal.embedding_model,
        "payload": {k: v for k, v in (raw.payload or {}).items() if k != "_facts"} if raw else {},
    }
    out["classification_history"] = [
        {"method": c.method, "model": c.model, "prompt_version": c.prompt_version, "confidence": c.confidence,
         "result": c.result, "created_at": iso(c.created_at)}
        for c in db.scalars(select(SignalClassification).where(SignalClassification.signal_id == signal.id)
                            .order_by(SignalClassification.id.desc()).limit(10))
    ]
    out["entities"] = [
        {"id": e.id, "kind": e.kind, "name": e.name, "url": e.url, "role": role}
        for e, role in db.execute(select(Entity, SignalEntity.role).join(SignalEntity, SignalEntity.entity_id == Entity.id)
                                  .where(SignalEntity.signal_id == signal.id)).tuples()
    ]
    pain = db.scalars(select(PainPoint).where(PainPoint.signal_id == signal.id)).first()
    out["pain_point"] = None
    if pain is not None:
        cluster = db.get(PainPointCluster, pain.cluster_id) if pain.cluster_id else None
        out["pain_point"] = {"statement": pain.statement, "quote": pain.quote, "method": pain.method,
                             "severity": pain.severity,
                             "cluster": {"id": cluster.id, "title": cluster.title, "mention_count": cluster.mention_count}
                             if cluster else None}
    out["opportunities"] = [
        {"id": o.id, "name": o.name, "kind": kind}
        for o, kind in db.execute(select(Opportunity, OpportunityEvidence.kind)
                                  .join(OpportunityEvidence, OpportunityEvidence.opportunity_id == Opportunity.id)
                                  .where(OpportunityEvidence.signal_id == signal.id)).tuples()
    ]
    out["duplicates"] = [
        {"id": d.id, "title": d.title, "url": d.url, "source": src.key, "reason": d.duplicate_reason,
         "metrics": d.metrics or {}}
        for d, src in db.execute(select(Signal, DataSource).join(DataSource, DataSource.id == Signal.source_id)
                                 .where(Signal.duplicate_of_id == signal.id)).tuples()
    ]
    out["similar"] = []
    if signal.embedding is not None:
        distance = Signal.embedding.cosine_distance(signal.embedding)
        rows = db.execute(
            select(Signal, DataSource, distance.label("distance")).join(DataSource, DataSource.id == Signal.source_id)
            .where(Signal.id != signal.id, Signal.duplicate_of_id.is_(None), Signal.embedding.is_not(None))
            .order_by(distance).limit(6)
        ).all()
        out["similar"] = [{**signal_out(s, src), "similarity": round(1 - float(d), 3)} for s, src, d in rows
                          if 1 - float(d) >= 0.3]
    return out


class BookmarkIn(BaseModel):
    target_type: Literal["signal", "opportunity", "pain_cluster", "startup", "technology"]
    target_id: int


@router.get("/bookmarks")
def list_bookmarks(target_type: str | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Bookmark).order_by(Bookmark.created_at.desc())
    if target_type:
        query = query.where(Bookmark.target_type == target_type)
    return {"items": [{"target_type": b.target_type, "target_id": b.target_id, "created_at": iso(b.created_at)}
                      for b in db.scalars(query)]}


@router.post("/bookmarks", status_code=201)
def add_bookmark(body: BookmarkIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(insert(Bookmark).values(target_type=body.target_type, target_id=body.target_id)
               .on_conflict_do_nothing(index_elements=[Bookmark.target_type, Bookmark.target_id]))
    return {"target_type": body.target_type, "target_id": body.target_id, "bookmarked": True}


@router.delete("/bookmarks")
def remove_bookmark(target_type: str, target_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(delete(Bookmark).where(Bookmark.target_type == target_type, Bookmark.target_id == target_id))
    return {"target_type": target_type, "target_id": target_id, "bookmarked": False}


@router.get("/search")
def global_search(q: str = Query(..., min_length=1, max_length=200), db: Session = Depends(get_db)) -> dict[str, Any]:
    q = q.strip()
    pattern = f"%{q}%"
    signals = list_signals(q=q, sort="relevance", page=1, page_size=6, db=db, type=None, source=None, region=None,
                           topic=None, date_from=None, date_to=None, bookmarked=False, include_duplicates=False)["items"]
    opps = db.scalars(select(Opportunity).where(or_(Opportunity.name.ilike(pattern), Opportunity.summary.ilike(pattern),
                                                    Opportunity.problem_statement.ilike(pattern)))
                      .order_by(Opportunity.score_total.desc().nullslast()).limit(5)).all()
    clusters = db.scalars(select(PainPointCluster).where(PainPointCluster.status == "active",
                                                         or_(PainPointCluster.title.ilike(pattern),
                                                             PainPointCluster.description.ilike(pattern)))
                          .order_by(PainPointCluster.mention_count.desc()).limit(5)).all()
    startups = db.scalars(select(Startup).where(or_(Startup.name.ilike(pattern), Startup.one_liner.ilike(pattern)))
                          .limit(5)).all()
    techs = db.scalars(select(Technology).where(or_(Technology.name.ilike(pattern), Technology.summary.ilike(pattern)))
                       .limit(5)).all()
    return {
        "query": q,
        "signals": [{"id": s["id"], "title": s["title"], "type_label": s["type_label"], "source": s["source"]}
                    for s in signals],
        "opportunities": [{"id": o.id, "name": o.name, "score_total": o.score_total} for o in opps],
        "pain_points": [cluster_out(c) for c in clusters],
        "startups": [startup_out(s) for s in startups],
        "technologies": [technology_out(t) for t in techs],
    }
