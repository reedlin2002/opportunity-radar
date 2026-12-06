"""Cross-source de-duplication.

Exact duplicates inside one source are impossible by construction (unique (source, external_id)). Here we
catch the same item arriving through different sources or ids:
1. identical normalised content (content hash),
2. identical canonical URL (tracking parameters stripped),
3. near-identical meaning: cosine similarity >= 0.96, same type, published within 7 days.
The earliest signal stays primary; later ones point to it and are hidden from feeds and evidence by default.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from radar.models import Signal

SEMANTIC_THRESHOLD = 0.96

# Discussion URLs identify the item itself; they never point at shared external content.
_SELF_URL_PREFIXES = ("https://news.ycombinator.com/item",)


def exact_duplicate_of(session: Session, signal: Signal) -> tuple[int | None, str | None]:
    conditions = [Signal.content_hash == signal.content_hash]
    if signal.canonical_url and not signal.canonical_url.startswith(_SELF_URL_PREFIXES):
        conditions.append(Signal.canonical_url == signal.canonical_url)
    match = session.scalars(
        select(Signal)
        .where(Signal.id < signal.id, Signal.duplicate_of_id.is_(None), or_(*conditions))
        .order_by(Signal.id)
        .limit(1)
    ).first()
    if match is None:
        return None, None
    reason = "content" if match.content_hash == signal.content_hash else "url"
    return match.id, reason


def semantic_duplicate_of(session: Session, signal: Signal) -> int | None:
    if signal.embedding is None:
        return None
    window = []
    if signal.published_at is not None:
        window = [and_(Signal.published_at >= signal.published_at - timedelta(days=7),
                       Signal.published_at <= signal.published_at + timedelta(days=7))]
    distance = Signal.embedding.cosine_distance(signal.embedding)
    row = session.execute(
        select(Signal.id, distance.label("distance"))
        .where(
            Signal.id < signal.id,
            Signal.duplicate_of_id.is_(None),
            Signal.embedding.is_not(None),
            Signal.signal_type == signal.signal_type,
            *window,
        )
        .order_by(distance)
        .limit(1)
    ).first()
    if row is not None and (1 - float(row.distance)) >= SEMANTIC_THRESHOLD:
        return int(row.id)
    return None
