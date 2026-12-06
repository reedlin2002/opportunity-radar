"""Watchlist evaluation: turn changes since the last check into a few aggregated, de-duplicated alerts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar.models import (
    Alert,
    Opportunity,
    OpportunityEvidence,
    OpportunityHistory,
    PainPoint,
    PainPointCluster,
    Signal,
    SignalEntity,
    WatchItem,
)

WATCH_KINDS = {"keyword", "technology", "entity", "startup", "pain_cluster", "opportunity"}


def _emit(session: Session, watch: WatchItem, kind: str, title: str, body: str, payload: dict[str, Any],
          dedupe_key: str) -> bool:
    result = session.execute(
        insert(Alert).values(watch_id=watch.id, kind=kind, title=title, body=body, payload=payload,
                             dedupe_key=dedupe_key[:200]).on_conflict_do_nothing(index_elements=["dedupe_key"])
    )
    if result.rowcount:
        watch.last_alert_at = datetime.now(UTC)
        return True
    return False


def _signal_alert(session: Session, watch: WatchItem, signals: list[Signal], kind: str, label: str) -> bool:
    if not signals:
        return False
    newest = max(s.id for s in signals)
    preview = "；".join(s.title[:60] for s in signals[:3])
    return _emit(session, watch, kind, f"{label}有 {len(signals)} 則新訊號", preview,
                 {"signal_ids": [s.id for s in signals[:20]], "count": len(signals)},
                 f"w{watch.id}:{kind}:{newest}")


def evaluate(session: Session, now: datetime | None = None) -> int:
    """Check every watch item for changes since `last_checked_at`. Returns the number of new alerts."""
    now = now or datetime.now(UTC)
    created = 0
    for watch in session.scalars(select(WatchItem)):
        since = watch.last_checked_at or (now - timedelta(days=1))
        base = select(Signal).where(Signal.created_at > since, Signal.duplicate_of_id.is_(None),
                                    Signal.processed_at.is_not(None))
        if watch.kind == "keyword" and watch.query:
            pattern = f"%{watch.query}%"
            rows = session.scalars(base.where(or_(Signal.title.ilike(pattern), Signal.summary.ilike(pattern)))
                                   .order_by(Signal.id.desc()).limit(50)).all()
            created += _signal_alert(session, watch, list(rows), "new_signals", f"「{watch.query}」")
        elif watch.kind == "technology" and watch.query:
            rows = session.scalars(base.where(Signal.topics.contains([watch.query])).order_by(Signal.id.desc())
                                   .limit(50)).all()
            created += _signal_alert(session, watch, list(rows), "new_signals", f"技術「{watch.query}」")
        elif watch.kind in {"entity", "startup"} and watch.target_id:
            rows = session.scalars(base.join(SignalEntity, SignalEntity.signal_id == Signal.id)
                                   .where(SignalEntity.entity_id == watch.target_id).order_by(Signal.id.desc())
                                   .limit(50)).all()
            created += _signal_alert(session, watch, list(rows), "new_mentions", f"「{watch.label}」")
        elif watch.kind == "pain_cluster" and watch.target_id:
            cluster = session.get(PainPointCluster, watch.target_id)
            if cluster is not None:
                new = session.scalar(select(func.count(PainPoint.id)).where(
                    PainPoint.cluster_id == cluster.id, PainPoint.created_at > since)) or 0
                if new >= 2:
                    created += _emit(session, watch, "demand_increase", f"痛點「{cluster.title[:40]}」新增 {new} 則討論",
                                     f"目前共 {cluster.mention_count} 則、{cluster.source_count} 個來源。",
                                     {"cluster_id": cluster.id, "new": new},
                                     f"w{watch.id}:demand:{cluster.mention_count}")
        elif watch.kind == "opportunity" and watch.target_id:
            created += _opportunity_alerts(session, watch, since)
        watch.last_checked_at = now
    session.flush()
    return created


def _opportunity_alerts(session: Session, watch: WatchItem, since: datetime) -> int:
    opp = session.get(Opportunity, watch.target_id)
    if opp is None:
        return 0
    created = 0
    new_evidence = session.execute(
        select(OpportunityEvidence.kind, func.count(OpportunityEvidence.id), func.max(OpportunityEvidence.id))
        .where(OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.added_at > since)
        .group_by(OpportunityEvidence.kind)
    ).all()
    labels = {"demand": ("demand_increase", "新的需求證據"), "competition": ("new_competitor", "可能的新競品"),
              "feasibility": ("new_oss", "新的開源或技術資源")}
    for kind, count, newest in new_evidence:
        alert_kind, label = labels[kind]
        created += _emit(session, watch, alert_kind, f"「{opp.name[:40]}」有 {count} 筆{label}", "",
                         {"opportunity_id": opp.id, "count": count}, f"w{watch.id}:{alert_kind}:{newest}")
    for event in session.scalars(select(OpportunityHistory).where(
            OpportunityHistory.opportunity_id == opp.id, OpportunityHistory.event_type == "score_changed",
            OpportunityHistory.created_at > since)):
        before, after = event.data.get("before"), event.data.get("after")
        if before is None or after is None or abs(after - before) >= 5:
            created += _emit(session, watch, "score_change", f"「{opp.name[:40]}」{event.summary}", "",
                             {"opportunity_id": opp.id, **event.data}, f"w{watch.id}:score:{event.id}")
    return created
