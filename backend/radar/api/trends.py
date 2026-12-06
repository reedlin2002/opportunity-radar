"""Topic growth shared by the overview page and the Agent API's market trends."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from radar.models import Signal


def topic_trends(db: Session, now: datetime, days: int = 7, region: str | None = None,
                 limit: int = 8) -> list[dict[str, Any]]:
    """Topics in the last `days` (by publication time) against the `days` before, biggest gain first."""
    moment = func.coalesce(Signal.published_at, Signal.fetched_at)
    split = now - timedelta(days=days)
    query = select(Signal.topics, moment).where(Signal.duplicate_of_id.is_(None), moment >= now - timedelta(days=2 * days))
    if region:
        query = query.where(Signal.region == region)
    current: Counter[str] = Counter()
    previous: Counter[str] = Counter()
    for topics, published in db.execute(query):
        (current if published >= split else previous).update(topics or [])
    rows = [{"topic": t, "current": n, "previous": previous.get(t, 0), "change": n - previous.get(t, 0)}
            for t, n in current.items()]
    return sorted(rows, key=lambda x: (x["change"], x["current"]), reverse=True)[:limit]
