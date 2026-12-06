"""Test setup: a real PostgreSQL test database (radar_test), deterministic offline embeddings, no network.

Override the database with RADAR_TEST_DATABASE_URL. The schema is rebuilt with Alembic once per session and
all tables are truncated before each test.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

TEST_DB = os.environ.get(
    "RADAR_TEST_DATABASE_URL", "postgresql+psycopg://radar:radar_local_dev@127.0.0.1:5433/radar_test"
)
os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("RADAR_EMBEDDING_PROVIDER", "hashing")
# Safety net: any collection that slips through replays recorded responses instead of calling the network.
os.environ["RADAR_SOURCE_FIXTURES_DIR"] = str(Path(__file__).parent / "fixtures" / "http")

from radar import db  # noqa: E402
from radar.ai.embeddings import HashingEmbedder, reset_embedder  # noqa: E402
from radar.config import get_settings  # noqa: E402
from radar.models import Base, DataSource  # noqa: E402
from radar.sources.base import SignalDraft  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    get_settings.cache_clear()
    engine = db.configure(TEST_DB)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parent.parent
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    config.attributes["database_url"] = TEST_DB
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    reset_embedder(HashingEmbedder())
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with db.engine().begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    reset_embedder(HashingEmbedder())
    yield
    # A failing assertion can leave a test's session open with locks held; never let it block the next test.
    from sqlalchemy.orm import close_all_sessions

    close_all_sessions()


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    try:
        yield s
        s.commit()
    finally:
        s.close()


@pytest.fixture
def catalog(session: Session) -> dict[str, DataSource]:
    from radar.jobs.scheduler import sync_catalog

    sync_catalog(session)
    session.commit()
    return {s.key: s for s in session.query(DataSource).all()}


def draft(external_id: str, title: str, summary: str = "", author: str | None = "alice", days_ago: float = 1,
          url: str | None = None, **kwargs: Any) -> SignalDraft:
    published = datetime.now(UTC) - timedelta(days=days_ago)
    return SignalDraft(
        external_id=external_id, title=title, summary=summary, author=author, published_at=published,
        url=url or f"https://example.test/{external_id}", **kwargs,
    )


@pytest.fixture
def make_draft() -> Any:
    return draft
