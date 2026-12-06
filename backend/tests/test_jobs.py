"""Job queue, scheduler, retry/backoff, recovery and per-source failure isolation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from radar import db
from radar.jobs import handlers, queue, scheduler
from radar.jobs.worker import Worker
from radar.models import ApiUsageDaily, DataSource, Job, Schedule, Signal
from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import RateLimited, SourceError, SourceHttp


def test_duplicate_jobs_are_prevented(session, catalog) -> None:
    job1, created1 = queue.enqueue(session, "collect", "hackernews")
    job2, created2 = queue.enqueue(session, "collect", "hackernews")
    other, created3 = queue.enqueue(session, "collect", "github")
    session.commit()
    assert created1 and not created2 and created3
    assert job1.id == job2.id != other.id
    # Many enqueues (psycopg prepares repeated statements) keep working.
    for _ in range(8):
        queue.enqueue(session, "process")
    session.commit()
    assert session.scalar(select(func.count(Job.id)).where(Job.job_type == "process")) == 1


def test_claim_retry_backoff_and_final_failure(session) -> None:
    job, _ = queue.enqueue(session, "process", max_attempts=2)
    session.commit()
    claimed = queue.claim(db.new_session(), "w1")
    assert claimed.id == job.id and claimed.status == "running" and claimed.attempts == 1
    assert queue.claim(db.new_session(), "w2") is None  # nothing else is due

    s = db.new_session()
    j = s.get(Job, job.id)
    queue.fail(s, j, "boom")
    s.commit()
    assert j.status == "queued" and j.run_after > datetime.now(UTC) + timedelta(seconds=40)

    j.run_after = datetime.now(UTC) - timedelta(seconds=1)
    s.commit()
    again = queue.claim(db.new_session(), "w1")
    assert again.attempts == 2
    s.refresh(j)
    queue.fail(s, j, "boom again")
    s.commit()
    assert j.status == "failed" and j.finished_at is not None
    s.close()


def test_rate_limit_reschedules_without_consuming_attempts(session) -> None:
    job, _ = queue.enqueue(session, "collect", "github")
    session.commit()
    claimed = queue.claim(db.new_session(), "w1")
    retry_at = datetime.now(UTC) + timedelta(minutes=7)
    s = db.new_session()
    j = s.get(Job, claimed.id)
    queue.fail(s, j, "rate limited", retry_at=retry_at)
    s.commit()
    assert j.status == "queued" and j.attempts == 0 and abs((j.run_after - retry_at).total_seconds()) < 1
    s.close()


def test_stale_running_jobs_are_recovered(session) -> None:
    job, _ = queue.enqueue(session, "analyze")
    session.commit()
    queue.claim(db.new_session(), "dead-worker")
    s = db.new_session()
    j = s.get(Job, job.id)
    j.heartbeat_at = datetime.now(UTC) - timedelta(minutes=10)
    s.commit()
    assert queue.recover_stale(s) == 1
    s.commit()
    assert j.status == "queued" and "心跳" in (j.error or "")
    s.close()


def test_scheduler_enqueues_due_schedules_once_and_skips_disabled_sources(session, catalog) -> None:
    catalog["arxiv"].enabled = False
    session.commit()
    created = scheduler.tick(session)
    session.commit()
    keys = {(j.job_type, j.source_key) for j in created}
    assert ("collect", "hackernews") in keys and ("collect", "arxiv") not in keys and ("report", None) in keys
    assert scheduler.tick(session) == []  # next_run_at moved forward
    schedule = session.get(Schedule, "collect:hackernews")
    assert schedule.next_run_at > datetime.now(UTC) + timedelta(hours=5)


class OkAdapter(SourceAdapter):
    key = "hackernews"
    min_interval_s = 0

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        http.usage.requests += 2
        return FetchResult([SignalDraft(external_id="hn:ok", title="Is there a tool to sync notes offline?",
                                        url="https://news.ycombinator.com/item?id=1", author="x")],
                           {"last_created_i": 1})


class BrokenAdapter(SourceAdapter):
    key = "github"
    min_interval_s = 0

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        http.usage.requests += 1
        raise SourceError("github: HTTP 502 from api.github.com")


class LimitedAdapter(SourceAdapter):
    key = "huggingface"
    min_interval_s = 0

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        raise RateLimited("huggingface: rate limited", datetime.now(UTC) + timedelta(minutes=3))


def test_one_failing_source_does_not_affect_others(session, catalog, monkeypatch) -> None:
    adapters = {"hackernews": OkAdapter, "github": BrokenAdapter, "huggingface": LimitedAdapter}
    monkeypatch.setattr(handlers, "adapter_for", lambda key, kind=None: adapters[key]())
    for key in adapters:
        queue.enqueue(session, "collect", key)
    session.commit()
    Worker(worker_id="test").drain(max_jobs=10, time_budget_s=60)

    s = db.new_session()
    jobs = {j.source_key: j for j in s.scalars(select(Job).where(Job.job_type == "collect"))}
    assert jobs["hackernews"].status == "succeeded" and jobs["hackernews"].stats["inserted"] == 1
    assert jobs["github"].status == "queued" and "502" in jobs["github"].error  # retried later with backoff
    assert jobs["huggingface"].status == "queued" and jobs["huggingface"].attempts == 0
    sources = {src.key: src for src in s.scalars(select(DataSource))}
    assert sources["hackernews"].health == "healthy"
    assert sources["github"].health == "degraded" and sources["github"].consecutive_failures == 1
    assert sources["huggingface"].health == "degraded"
    assert s.scalar(select(func.count(Signal.id))) == 1
    processed = s.scalars(select(Job).where(Job.job_type == "process")).one()
    assert processed.status == "succeeded"  # chained after the successful collection
    usage = {u.source_key: u for u in s.scalars(select(ApiUsageDaily))}
    assert usage["hackernews"].requests == 2 and usage["github"].requests == 1  # recorded even on failure
    s.close()


def test_failing_source_is_marked_failing_after_repeated_errors(session, catalog) -> None:
    source = catalog["github"]
    for _ in range(3):
        handlers.mark_source_failure(session, source, "HTTP 502")
    assert source.health == "failing"


@pytest.mark.parametrize("job_type", ["process", "analyze", "report"])
def test_manual_jobs_run_without_sources(session, catalog, job_type) -> None:
    queue.enqueue(session, job_type, params={"kind": "daily"} if job_type == "report" else None)
    session.commit()
    Worker(worker_id="test").drain(max_jobs=3, time_budget_s=60)
    s = db.new_session()
    job = s.scalars(select(Job).where(Job.job_type == job_type)).one()
    assert job.status == "succeeded", job.error
    s.close()
