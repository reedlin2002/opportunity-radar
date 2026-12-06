"""Postgres-backed job queue.

- Duplicate prevention: partial unique index on `dedupe_key` while a job is queued or running.
- Claiming: `FOR UPDATE SKIP LOCKED`, so several workers never take the same job.
- Retry: exponential backoff with jitter; rate limits reschedule at the time the source asked for.
- Recovery: running jobs whose heartbeat stopped are re-queued (or failed after max attempts).
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar.models import Job

ACTIVE = ("queued", "running")
PRIORITY = {"manual": 10, "chain": 20, "tick": 30, "schedule": 50}
STALE_AFTER = timedelta(minutes=3)


def dedupe_key_for(job_type: str, source_key: str | None, params: dict[str, Any] | None) -> str:
    if job_type == "collect" and source_key:
        return f"collect:{source_key}"
    if job_type == "report":
        return f"report:{(params or {}).get('kind', 'due')}"
    return job_type


def backoff_delay(attempt: int, base_seconds: int = 60, cap_seconds: int = 3600) -> timedelta:
    delay = min(base_seconds * (2 ** max(attempt - 1, 0)), cap_seconds)
    return timedelta(seconds=delay * (0.8 + random.random() * 0.4))


def enqueue(session: Session, job_type: str, source_key: str | None = None, params: dict[str, Any] | None = None,
            trigger: str = "manual", run_after: datetime | None = None, max_attempts: int = 4) -> tuple[Job, bool]:
    """Insert a job unless an equivalent one is already queued or running. Returns (job, created)."""
    key = dedupe_key_for(job_type, source_key, params)
    stmt = (
        insert(Job)
        .values(job_type=job_type, source_key=source_key, params=params or {}, status="queued", trigger=trigger,
                dedupe_key=key, priority=PRIORITY.get(trigger, 50), attempts=0, max_attempts=max_attempts,
                run_after=run_after or datetime.now(UTC), created_at=datetime.now(UTC), stats={})
        # Literal predicate: Postgres must match the partial index exactly, also for prepared statements.
        .on_conflict_do_nothing(index_elements=[Job.dedupe_key], index_where=text("status IN ('queued', 'running')"))
        .returning(Job.id)
    )
    new_id = session.execute(stmt).scalar()
    session.flush()
    if new_id is not None:
        return session.get(Job, new_id), True  # type: ignore[return-value]
    existing = session.scalars(select(Job).where(Job.dedupe_key == key, Job.status.in_(ACTIVE))).first()
    if existing is None:  # finished between the insert and the lookup; try once more
        return enqueue(session, job_type, source_key, params, trigger, run_after, max_attempts)
    if trigger == "manual" and existing.status == "queued" and existing.run_after > datetime.now(UTC):
        existing.run_after = datetime.now(UTC)  # a manual request skips any pending backoff
        existing.priority = PRIORITY["manual"]
    return existing, False


def claim(session: Session, worker_id: str) -> Job | None:
    now = datetime.now(UTC)
    candidate = (
        select(Job.id)
        .where(Job.status == "queued", Job.run_after <= now)
        .order_by(Job.priority, Job.run_after, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    job = session.execute(
        update(Job)
        .where(Job.id == candidate)
        .values(status="running", started_at=now, heartbeat_at=now, locked_by=worker_id, attempts=Job.attempts + 1,
                error=None)
        .returning(Job)
    ).scalars().first()
    session.commit()
    return job


def heartbeat(session: Session, job_id: int) -> None:
    session.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(heartbeat_at=datetime.now(UTC)))
    session.commit()


def complete(session: Session, job: Job, stats: dict[str, Any]) -> None:
    job.status = "succeeded"
    job.finished_at = datetime.now(UTC)
    job.stats = stats
    job.error = None


def fail(session: Session, job: Job, error: str, retry_at: datetime | None = None,
         stats: dict[str, Any] | None = None) -> None:
    now = datetime.now(UTC)
    job.error = error[:2000]
    if stats:
        job.stats = stats
    if retry_at is not None:
        # Rate limits are expected: reschedule without consuming an attempt.
        job.status, job.run_after, job.attempts = "queued", retry_at, max(job.attempts - 1, 0)
        job.started_at = None
    elif job.attempts < job.max_attempts:
        job.status, job.run_after = "queued", now + backoff_delay(job.attempts)
        job.started_at = None
    else:
        job.status, job.finished_at = "failed", now


def cancel(session: Session, job_id: int) -> bool:
    result = session.execute(update(Job).where(Job.id == job_id, Job.status == "queued")
                             .values(status="cancelled", finished_at=datetime.now(UTC)))
    return bool(result.rowcount)


def recover_stale(session: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    stale = session.scalars(select(Job).where(Job.status == "running", Job.heartbeat_at < now - STALE_AFTER)).all()
    for job in stale:
        fail(session, job, "Worker 心跳中斷，工作已重新排入佇列。")
        if job.status == "queued":
            job.run_after = now
    session.flush()
    return len(stale)
