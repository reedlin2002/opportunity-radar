"""Turns due schedules into queued jobs. Runs inside the worker loop (or the internal tick endpoint)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar.jobs import queue
from radar.models import DataSource, Job, Schedule
from radar.sources.registry import SPECS, collectable_specs

DEFAULT_SCHEDULES = {
    "process": ("process", 30),
    "analyze": ("analyze", 1440),
    "report": ("report", 1440),
}


def sync_catalog(session: Session) -> None:
    """Create data_sources and schedules for catalog entries that are missing. Never overwrites user edits."""
    existing = {s.key: s for s in session.scalars(select(DataSource))}
    for spec in [*collectable_specs(), SPECS["manual"]]:
        if spec.key not in existing:
            session.add(DataSource(key=spec.key, name=spec.name, kind=spec.kind, region=spec.region,
                                   enabled=spec.default_enabled, config=dict(spec.default_config), cursor={},
                                   health="unknown"))
    schedules = {s.key for s in session.scalars(select(Schedule))}
    for spec in collectable_specs():
        key = f"collect:{spec.key}"
        if key not in schedules:
            session.add(Schedule(key=key, job_type="collect", source_key=spec.key,
                                 interval_minutes=spec.interval_minutes, enabled=True))
    for key, (job_type, minutes) in DEFAULT_SCHEDULES.items():
        if key not in schedules:
            session.add(Schedule(key=key, job_type=job_type, interval_minutes=minutes, enabled=True))
    session.flush()


def tick(session: Session, now: datetime | None = None) -> list[Job]:
    now = now or datetime.now(UTC)
    enabled_sources = {s.key for s in session.scalars(select(DataSource).where(DataSource.enabled.is_(True)))}
    created: list[Job] = []
    due = session.scalars(
        select(Schedule).where(Schedule.enabled.is_(True)).where(
            (Schedule.next_run_at.is_(None)) | (Schedule.next_run_at <= now)
        ).with_for_update(skip_locked=True)
    ).all()
    for schedule in due:
        schedule.next_run_at = now + timedelta(minutes=max(schedule.interval_minutes, 5))
        if schedule.job_type == "collect" and schedule.source_key not in enabled_sources:
            continue
        params = {"kind": "due"} if schedule.job_type == "report" else None
        job, was_created = queue.enqueue(session, schedule.job_type, schedule.source_key, params, trigger="schedule")
        schedule.last_enqueued_at = now
        if was_created:
            created.append(job)
    session.flush()
    return created
