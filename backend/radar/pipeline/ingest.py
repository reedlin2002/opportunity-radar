"""Store adapter output: one immutable-ish raw record plus one normalised signal per (source, external_id)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar.models import DataSource, RawSignal, Signal
from radar.sources.base import SignalDraft
from radar.textutil import canonicalize_url, content_hash, detect_language, strip_control_chars, truncate


@dataclass
class IngestStats:
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"fetched": self.fetched, "inserted": self.inserted, "updated": self.updated, "unchanged": self.unchanged}


def ingest_drafts(
    session: Session,
    source: DataSource,
    drafts: list[SignalDraft],
    job_id: int | None = None,
    import_batch_id: int | None = None,
) -> IngestStats:
    stats = IngestStats(fetched=len(drafts))
    if not drafts:
        return stats
    now = datetime.now(UTC)
    unique: dict[str, SignalDraft] = {d.external_id: d for d in drafts if d.title.strip()}
    existing_raw = {
        r.external_id: r
        for r in session.scalars(
            select(RawSignal).where(RawSignal.source_id == source.id, RawSignal.external_id.in_(list(unique)))
        )
    }
    existing_signals = {
        s.raw_signal_id: s
        for s in session.scalars(
            select(Signal).where(Signal.raw_signal_id.in_([r.id for r in existing_raw.values()]))
        )
    } if existing_raw else {}

    for external_id, draft in unique.items():
        title = truncate(strip_control_chars(draft.title).strip(), 500)
        summary = truncate(strip_control_chars(draft.summary or ""), 4000)
        digest = content_hash(title, summary)
        payload = dict(draft.raw)
        payload["_facts"] = draft.extra
        raw = existing_raw.get(external_id)
        if raw is None:
            raw = RawSignal(
                source_id=source.id, external_id=external_id, url=draft.url, payload=payload,
                content_hash=digest, fetched_at=now, job_id=job_id, import_batch_id=import_batch_id,
            )
            session.add(raw)
            session.flush()
            session.add(Signal(
                raw_signal_id=raw.id,
                source_id=source.id,
                external_id=external_id,
                signal_type=draft.type_hint or "other",
                title=title,
                summary=summary,
                url=draft.url,
                canonical_url=draft.canonical_url or canonicalize_url(draft.url),
                author=(draft.author or None) and draft.author[:200],
                published_at=draft.published_at,
                fetched_at=now,
                language=draft.language or detect_language(f"{title} {summary}"),
                region=draft.region or source.region,
                metrics=draft.metrics,
                tags=draft.tags,
                content_hash=digest,
            ))
            stats.inserted += 1
            continue

        raw.payload = payload
        raw.fetched_at = now
        signal = existing_signals.get(raw.id)
        if signal is None:
            continue
        signal.metrics = draft.metrics
        if signal.content_hash != digest:
            raw.content_hash = digest
            signal.title, signal.summary, signal.content_hash = title, summary, digest
            signal.processed_at = None  # content changed: analyse again
            stats.updated += 1
        else:
            stats.unchanged += 1
    session.flush()
    return stats
