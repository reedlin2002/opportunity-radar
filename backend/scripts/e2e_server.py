"""Isolated backend for Playwright E2E tests.

Fresh `radar_e2e` database, recorded real API responses (tests/fixtures/http) instead of the network, the
offline hashing embedder, an embedded worker polling every second and the scheduler disabled, so the tests
control when collection happens.

    uv run python scripts/e2e_server.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("RADAR_E2E_SERVER_URL", "postgresql+psycopg://radar:radar_local_dev@127.0.0.1:5433")
DATABASE = os.environ.get("RADAR_E2E_DATABASE", "radar_e2e")
os.environ["DATABASE_URL"] = f"{BASE}/{DATABASE}"
os.environ["RADAR_SOURCE_FIXTURES_DIR"] = str(ROOT / "tests" / "fixtures" / "http")
os.environ["RADAR_EMBEDDING_PROVIDER"] = "hashing"
os.environ["RADAR_EMBEDDED_WORKER"] = "true"
os.environ["RADAR_WORKER_POLL_SECONDS"] = "1"
os.environ["RADAR_SCHEDULER_ENABLED"] = "false"
sys.path.insert(0, str(ROOT))


def reset_database() -> None:
    import psycopg

    admin = BASE.replace("postgresql+psycopg", "postgresql") + "/postgres"
    with psycopg.connect(admin, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{DATABASE}"')
    with psycopg.connect(f"{BASE.replace('postgresql+psycopg', 'postgresql')}/{DATABASE}", autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")

    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["database_url"] = os.environ["DATABASE_URL"]
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")

    from radar import db, settings_store
    from radar.jobs.scheduler import sync_catalog

    with db.session_scope() as session:
        sync_catalog(session)
        # The hashing embedder's paraphrase similarity is lower than the neural model's.
        settings_store.update(session, {"cluster_assign_threshold": 0.45})


if __name__ == "__main__":
    import uvicorn

    reset_database()
    uvicorn.run("radar.main:app", host="127.0.0.1", port=int(os.environ.get("E2E_API_PORT", "8100")), log_level="warning")
