"""Command line: `radar migrate | serve | worker | sync | process | analyze | report | tick`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from typing import Any


def _print(data: Any) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


def cmd_migrate(_: argparse.Namespace) -> None:
    from alembic import command
    from alembic.config import Config

    from radar.config import BACKEND_DIR

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    _print({"migrated": True})


def cmd_serve(args: argparse.Namespace) -> None:
    import os

    import uvicorn

    if args.with_worker:
        os.environ["RADAR_EMBEDDED_WORKER"] = "true"
    uvicorn.run("radar.main:app", host=args.host, port=args.port, reload=args.reload, log_level="info")


def cmd_worker(_: argparse.Namespace) -> None:
    from radar.jobs.worker import Worker
    from radar.main import configure_logging

    configure_logging()
    Worker().run_forever()


def _run_jobs_inline(job_type: str, source_key: str | None = None, params: dict[str, Any] | None = None) -> None:
    """Enqueue and immediately drain the queue in this process (useful without a running worker)."""
    from radar import db
    from radar.jobs import queue
    from radar.jobs.worker import Worker

    worker = Worker(worker_id="cli")
    worker.bootstrap()
    with db.session_scope() as session:
        job, created = queue.enqueue(session, job_type, source_key, params, trigger="manual")
        job_id = job.id
    ran = worker.drain(max_jobs=100, time_budget_s=3600)
    with db.session_scope() as session:
        from radar.api.serializers import job_out
        from radar.models import Job

        _print({"job": job_out(session.get(Job, job_id)), "created": created, "jobs_run": ran})


def cmd_sync(args: argparse.Namespace) -> None:
    from sqlalchemy import select

    from radar import db
    from radar.jobs.worker import Worker
    from radar.models import DataSource

    Worker(worker_id="cli").bootstrap()
    with db.session_scope() as session:
        keys = [args.source] if args.source else [s.key for s in session.scalars(
            select(DataSource).where(DataSource.enabled.is_(True), DataSource.kind != "manual"))]
    for key in keys:
        _run_jobs_inline("collect", key)


def cmd_process(_: argparse.Namespace) -> None:
    _run_jobs_inline("process")


def cmd_analyze(_: argparse.Namespace) -> None:
    _run_jobs_inline("analyze")


def cmd_report(args: argparse.Namespace) -> None:
    _run_jobs_inline("report", params={"kind": args.kind})


def cmd_rebuild(args: argparse.Namespace) -> None:
    if not args.yes:
        sys.stderr.write("rebuild 會刪除所有衍生分析（痛點、機會、評分歷史與研究筆記）。確認後請加上 --yes。\n")
        raise SystemExit(2)
    from radar import db
    from radar.pipeline.maintenance import rebuild

    with db.session_scope() as session:
        _print(rebuild(session, reset_cursors=not args.keep_cursors))


def cmd_tick(_: argparse.Namespace) -> None:
    from radar.jobs.worker import Worker

    worker = Worker(worker_id="tick")
    worker.bootstrap()
    _print({"jobs_run": worker.drain(max_jobs=50, time_budget_s=600, run_scheduler=True)})


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="radar", description="AI Opportunity Radar")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="apply database migrations").set_defaults(func=cmd_migrate)
    serve = sub.add_parser("serve", help="run the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--with-worker", action="store_true", help="also run the worker loop in-process")
    serve.set_defaults(func=cmd_serve)
    sub.add_parser("worker", help="run the scheduler and job worker").set_defaults(func=cmd_worker)
    sync = sub.add_parser("sync", help="collect now (all enabled sources or one) and process inline")
    sync.add_argument("source", nargs="?")
    sync.set_defaults(func=cmd_sync)
    sub.add_parser("process", help="run the analysis pipeline on pending signals").set_defaults(func=cmd_process)
    sub.add_parser("analyze", help="daily analysis pass").set_defaults(func=cmd_analyze)
    report = sub.add_parser("report", help="generate reports")
    report.add_argument("kind", choices=["due", "daily", "weekly", "monthly"], default="due", nargs="?")
    report.set_defaults(func=cmd_report)
    sub.add_parser("tick", help="run due schedules and drain the queue once").set_defaults(func=cmd_tick)
    rebuild = sub.add_parser("rebuild", help="discard derived analysis and recompute it from stored signals")
    rebuild.add_argument("--yes", action="store_true", help="confirm the destructive operation")
    rebuild.add_argument("--keep-cursors", action="store_true", help="do not refetch the backfill window")
    rebuild.set_defaults(func=cmd_rebuild)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
