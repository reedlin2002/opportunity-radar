"""Maintenance: rebuild all derived analysis from stored signals (after a pipeline or model change).

Raw and normalised signals, imports, reports and settings are kept. Everything derived (classifications,
entities, pain points, clusters, opportunities with their evidence/scores/history and notes) is discarded and
recomputed on the next `process` run. Source cursors are reset so the next sync refetches the backfill window
and re-normalises content with the current adapter code.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, text, update
from sqlalchemy.orm import Session

from radar.models import Bookmark, DataSource, Signal, Startup, WatchItem

DERIVED_TABLES = [
    "opportunity_evidence", "opportunity_scores", "opportunity_history", "research_notes", "opportunities",
    "pain_points", "pain_point_clusters", "signal_entities", "signal_classifications", "technologies",
]


def rebuild(session: Session, reset_cursors: bool = True) -> dict[str, Any]:
    counts: dict[str, Any] = {}
    for table in DERIVED_TABLES:
        counts[table] = session.execute(text(f"DELETE FROM {table}")).rowcount  # noqa: S608 - fixed table names
    counts["startups_from_hn"] = session.execute(delete(Startup).where(Startup.source == "hn_launch")).rowcount
    session.execute(update(Startup).values(entity_id=None, first_signal_id=None, embedding=None))
    counts["entities"] = session.execute(text("DELETE FROM entities")).rowcount
    counts["bookmarks"] = session.execute(delete(Bookmark).where(Bookmark.target_type.in_(
        ["opportunity", "pain_cluster", "technology"]))).rowcount
    counts["watch_items"] = session.execute(delete(WatchItem).where(WatchItem.kind.in_(
        ["opportunity", "pain_cluster", "entity", "startup"]))).rowcount
    counts["signals_reset"] = session.execute(update(Signal).values(
        processed_at=None, duplicate_of_id=None, duplicate_reason=None, embedding=None, embedding_model=None,
        topics=[], industries=[], technologies=[], pain_categories=[], audience=[], classification_method=None,
        classification_confidence=None, classification_rationale=[], injection_flag=False, pipeline_version=0,
    )).rowcount
    if reset_cursors:
        session.execute(update(DataSource).values(cursor={}))
    session.flush()
    return counts
