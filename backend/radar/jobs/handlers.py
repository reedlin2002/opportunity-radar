"""Job handlers. Each runs in its own session/transaction; failures are isolated per job (and per source)."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar import db
from radar.ai.service import AIService
from radar.jobs import queue
from radar.models import ApiUsageDaily, DataSource, Job, Signal
from radar.pipeline import runner
from radar.pipeline.ingest import ingest_drafts
from radar.sources.http import RateLimited, SourceError, fixture_context
from radar.sources.registry import adapter_for

log = logging.getLogger(__name__)


class SkipJob(Exception):
    """The job has nothing to do (e.g. its source was disabled after it was queued)."""


def record_api_usage(session: Session, source_key: str, usage: dict[str, Any]) -> None:
    if not usage.get("requests"):
        return
    stmt = insert(ApiUsageDaily).values(
        day=date.today(), source_key=source_key, requests=usage["requests"], errors=usage["errors"],
        rate_limited=usage["rate_limited"], last_remaining=usage.get("last_remaining"),
        updated_at=datetime.now(UTC),
    )
    session.execute(stmt.on_conflict_do_update(
        index_elements=[ApiUsageDaily.day, ApiUsageDaily.source_key],
        set_={
            "requests": ApiUsageDaily.requests + stmt.excluded.requests,
            "errors": ApiUsageDaily.errors + stmt.excluded.errors,
            "rate_limited": ApiUsageDaily.rate_limited + stmt.excluded.rate_limited,
            "last_remaining": stmt.excluded.last_remaining,
            "updated_at": stmt.excluded.updated_at,
        },
    ))


def mark_source_failure(session: Session, source: DataSource, error: str) -> None:
    source.consecutive_failures += 1
    source.last_error = error[:1000]
    source.last_error_at = datetime.now(UTC)
    source.health = "failing" if source.consecutive_failures >= 3 else "degraded"


def handle_collect(session: Session, job: Job) -> dict[str, Any]:
    source = session.scalars(select(DataSource).where(DataSource.key == job.source_key)).first()
    if source is None:
        raise SourceError(f"未知的資料來源：{job.source_key}")
    if not source.enabled:
        raise SkipJob("資料來源已停用")
    adapter = adapter_for(source.key, source.kind)
    config, cursor, now = dict(source.config or {}), dict(source.cursor or {}), datetime.now(UTC)
    replay = fixture_context(source.key)
    if replay is not None:  # test mode: replay recorded responses with the recorded config and clock
        config, now = replay
        cursor = {}
    http = adapter.make_http(config)
    try:
        result = adapter.fetch(http, cursor, config, now)
    finally:
        http.close()
        # Separate transaction: usage is recorded even when the collection itself fails and rolls back.
        with db.session_scope() as usage_session:
            record_api_usage(usage_session, source.key, http.usage.as_dict())
    stats = ingest_drafts(session, source, result.drafts, job_id=job.id).as_dict()
    source.cursor = result.cursor
    source.health = "healthy" if not result.notes else "degraded"
    source.consecutive_failures = 0
    source.last_success_at = datetime.now(UTC)
    if result.notes:
        source.last_error = "；".join(result.notes)[:1000]
    stats.update({"api": http.usage.as_dict(), "notes": result.notes})
    if stats["inserted"] or stats["updated"]:
        queue.enqueue(session, "process", trigger="chain")
    return stats


def handle_process(session: Session, job: Job) -> dict[str, Any]:
    stats = runner.process_pending(session, job.id, limit=int(job.params.get("limit", 600)))
    remaining = session.scalar(select(func.count(Signal.id)).where(Signal.processed_at.is_(None))) or 0
    stats["remaining"] = int(remaining)
    return stats


def handle_analyze(session: Session, job: Job) -> dict[str, Any]:
    ai = AIService(session, job.id)
    stats = runner.analyze(session, job.id, ai=ai)
    stats["cluster_summaries"] = runner.summarize_clusters_with_ai(session, ai)
    stats["ai_budget"] = ai.budget_state()
    return stats


def handle_report(session: Session, job: Job) -> dict[str, Any]:
    from radar import reports

    kind = job.params.get("kind", "due")
    if kind == "due":
        created = reports.generate_due(session)
        return {"reports": [r.id for r in created]}
    report = reports.generate_now(session, kind)
    return {"reports": [report.id]}


HANDLERS = {"collect": handle_collect, "process": handle_process, "analyze": handle_analyze, "report": handle_report}


def execute(session_factory: Any, job: Job) -> None:
    """Run one claimed job. Commits the outcome; never raises."""
    session: Session = session_factory()
    try:
        job = session.merge(job)
        handler = HANDLERS.get(job.job_type)
        if handler is None:
            queue.fail(session, job, f"未知的工作類型：{job.job_type}")
            job.status = "failed"
            session.commit()
            return
        try:
            stats = handler(session, job)
            queue.complete(session, job, stats)
            session.commit()
            if job.job_type == "process" and stats.get("remaining"):
                queue.enqueue(session, "process", trigger="chain")
                session.commit()
        except SkipJob as exc:
            session.rollback()
            job = session.merge(job)
            queue.complete(session, job, {"skipped": str(exc)})
            session.commit()
        except RateLimited as exc:
            session.rollback()
            job = session.merge(job)
            queue.fail(session, job, str(exc), retry_at=exc.retry_at)
            _record_source_issue(session, job, str(exc), rate_limited=True)
            session.commit()
        except Exception as exc:  # noqa: BLE001 - every failure must be recorded, not crash the worker
            log.exception("job %s (%s) failed", job.id, job.job_type)
            session.rollback()
            job = session.merge(job)
            queue.fail(session, job, f"{type(exc).__name__}: {exc}")
            _record_source_issue(session, job, f"{type(exc).__name__}: {exc}")
            session.commit()
    finally:
        session.close()


def _record_source_issue(session: Session, job: Job, error: str, rate_limited: bool = False) -> None:
    if job.job_type != "collect" or not job.source_key:
        return
    source = session.scalars(select(DataSource).where(DataSource.key == job.source_key)).first()
    if source is None:
        return
    if rate_limited:
        source.health = "degraded"
        source.last_error, source.last_error_at = error[:1000], datetime.now(UTC)
    else:
        mark_source_failure(session, source, error)
