"""Worker loop: scheduler tick, stale-job recovery, claim and run jobs. Runs without any browser open."""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert

from radar import db
from radar.config import get_settings
from radar.jobs import handlers, queue, scheduler
from radar.models import UserSetting

log = logging.getLogger(__name__)
HEARTBEAT_KEY = "_worker_heartbeat"


def _beat(extra: dict[str, Any] | None = None) -> None:
    with db.session_scope() as session:
        value = {"at": datetime.now(UTC).isoformat(), "host": socket.gethostname(), "pid": os.getpid(), **(extra or {})}
        session.execute(insert(UserSetting).values(key=HEARTBEAT_KEY, value=value)
                        .on_conflict_do_update(index_elements=[UserSetting.key], set_={"value": value}))


class Worker:
    def __init__(self, worker_id: str | None = None, poll_seconds: float = 5.0):
        self.worker_id = worker_id or f"{socket.gethostname()}:{os.getpid()}"
        self.poll_seconds = poll_seconds
        self.stop_event = threading.Event()

    def bootstrap(self) -> None:
        with db.session_scope() as session:
            scheduler.sync_catalog(session)

    def run_once(self, run_scheduler: bool = True) -> bool:
        """One iteration. Returns True when a job ran."""
        with db.session_scope() as session:
            queue.recover_stale(session)
            if run_scheduler:
                scheduler.tick(session)
        session = db.new_session()
        try:
            job = queue.claim(session, self.worker_id)
        finally:
            session.close()
        if job is None:
            return False
        log.info("running job %s (%s %s)", job.id, job.job_type, job.source_key or "")
        stop = threading.Event()
        beat = threading.Thread(target=self._heartbeat_loop, args=(job.id, stop), daemon=True)
        beat.start()
        try:
            handlers.execute(db.new_session, job)
        finally:
            stop.set()
            beat.join(timeout=2)
        return True

    def _heartbeat_loop(self, job_id: int, stop: threading.Event) -> None:
        while not stop.wait(15):
            session = db.new_session()
            try:
                queue.heartbeat(session, job_id)
            except Exception:  # noqa: BLE001 - heartbeat is best effort
                log.warning("heartbeat failed for job %s", job_id)
            finally:
                session.close()

    def run_forever(self) -> None:
        self.bootstrap()
        log.info("worker %s started", self.worker_id)
        last_beat = 0.0
        while not self.stop_event.is_set():
            try:
                if time.monotonic() - last_beat > 15:
                    _beat({"worker_id": self.worker_id})
                    last_beat = time.monotonic()
                ran = self.run_once(run_scheduler=get_settings().scheduler_enabled)
            except Exception:  # noqa: BLE001 - keep the loop alive (e.g. database restart)
                log.exception("worker iteration failed")
                ran = False
            if not ran:
                self.stop_event.wait(self.poll_seconds)

    def drain(self, max_jobs: int = 50, time_budget_s: float = 50.0, run_scheduler: bool = False) -> int:
        """Run due jobs until the queue is empty or the budget is used.

        `run_scheduler=True` (the internal tick endpoint) first turns due schedules into jobs; CLI commands
        and tests leave it off so they only run the jobs they asked for.
        """
        started, done = time.monotonic(), 0
        while done < max_jobs and time.monotonic() - started < time_budget_s:
            if not self.run_once(run_scheduler=run_scheduler and done == 0):
                break
            done += 1
        return done


def start_background_worker(poll_seconds: float = 5.0) -> Worker:
    worker = Worker(poll_seconds=poll_seconds)
    thread = threading.Thread(target=worker.run_forever, name="radar-worker", daemon=True)
    thread.start()
    return worker
