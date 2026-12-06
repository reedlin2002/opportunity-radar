"""End-to-end: the Skill's CLI and MCP server (separate processes, standard library only) against a real Radar
API server (uvicorn on a free port, real test database). Nothing is mocked between the processes.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from radar import settings_store
from radar.config import get_settings
from radar.pipeline.ingest import ingest_drafts
from radar.pipeline.runner import process_pending

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "radar-intelligence" / "scripts"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server_url() -> Iterator[str]:
    from radar.main import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "API server did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def corpus(session, catalog, make_draft) -> int:
    settings_store.update(session, {"cluster_assign_threshold": 0.45})
    ingest_drafts(session, catalog["github"], [
        make_draft(f"gh:issue:{i}", title, "The client only runs through XWayland.", author=f"user{i}",
                   tags=["issue", "feature request"], extra={"kind": "issue", "labels": ["feature request"]})
        for i, title in enumerate(["Support Wayland natively in the desktop client",
                                   "Native Wayland support for the desktop client please",
                                   "Please add Wayland support to the desktop client"])
    ])
    session.commit()
    process_pending(session)
    session.commit()
    from sqlalchemy import select

    from radar.models import Opportunity

    return session.scalars(select(Opportunity)).one().id


def run(script: str, *args: str, url: str, token: str | None = None, stdin: str | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("RADAR_API")}
    env.update(RADAR_API_URL=url, RADAR_TIMEOUT="10")
    if token:
        env["RADAR_API_TOKEN"] = token
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], input=stdin, capture_output=True,
                          env=env, timeout=60, encoding="utf-8")


def test_cli_answers_with_sources(server_url, corpus) -> None:
    status = run("radar_cli.py", "status", url=server_url)
    assert status.returncode == 0, status.stderr
    assert "測試用錄製資料 fixture" in status.stdout and "github" in status.stdout

    opps = run("radar_cli.py", "opportunities", "--q", "wayland", url=server_url)
    assert opps.returncode == 0 and f"[O{corpus}]" in opps.stdout and "證據可信度" in opps.stdout

    evidence = run("radar_cli.py", "evidence", str(corpus), "--kind", "demand", url=server_url)
    assert evidence.returncode == 0 and "https://example.test/gh:issue:" in evidence.stdout

    as_json = run("radar_cli.py", "pain-points", "--q", "wayland", "--json", url=server_url)
    body = json.loads(as_json.stdout)
    assert body["data"][0]["sample_quotes"][0]["url"].startswith("https://example.test/")

    brief = run("radar_cli.py", "brief", str(corpus), url=server_url)
    assert brief.returncode == 0 and "## 證據清單" in brief.stdout


def test_cli_reports_failures_with_exit_codes(server_url, corpus) -> None:
    missing = run("radar_cli.py", "opportunity", "999999", url=server_url)
    assert missing.returncode == 5 and "RADAR_NOT_FOUND" in missing.stderr
    invalid = run("radar_cli.py", "opportunities", "--page-size", "99", url=server_url)
    assert invalid.returncode == 7 and "page_size" in invalid.stderr

    down = run("radar_cli.py", "status", url=f"http://127.0.0.1:{_free_port()}")
    assert down.returncode == 3 and "RADAR_UNAVAILABLE" in down.stderr and "不要捏造" in down.stderr
    assert down.stdout == ""


def test_cli_sends_the_token(server_url, corpus, monkeypatch) -> None:
    monkeypatch.setenv("RADAR_AGENT_API_TOKENS", "integration-token")
    get_settings.cache_clear()
    try:
        denied = run("radar_cli.py", "status", url=server_url)
        assert denied.returncode == 4 and "RADAR_UNAUTHORIZED" in denied.stderr
        allowed = run("radar_cli.py", "status", url=server_url, token="integration-token")
        assert allowed.returncode == 0
    finally:
        monkeypatch.delenv("RADAR_AGENT_API_TOKENS")
        get_settings.cache_clear()


def _mcp(url: str, *messages: dict) -> dict[int, dict]:
    stdin = "\n".join(json.dumps(m) for m in messages) + "\n"
    result = run("radar_mcp.py", url=url, stdin=stdin)
    replies = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    return {r["id"]: r for r in replies}


def test_mcp_server_speaks_the_protocol(server_url, corpus) -> None:
    replies = _mcp(
        server_url,
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "search_pain_points", "arguments": {"q": "wayland"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "get_opportunity_evidence", "arguments": {"id": corpus, "format": "json"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "get_pain_point_cluster", "arguments": {"id": 999999}}},
        {"jsonrpc": "2.0", "id": 6, "method": "resources/subscribe"},
    )
    assert replies[1]["result"]["protocolVersion"] == "2025-06-18"
    tools = replies[2]["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"search_signals", "search_pain_points", "get_pain_point_cluster", "search_opportunities",
            "get_opportunity_details", "get_opportunity_evidence", "get_opportunity_history", "search_startups",
            "search_technologies", "get_market_trends", "get_source_status"} <= names
    assert all(t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"] for t in tools)
    assert replies[3]["result"]["isError"] is False and "https://example.test/" in replies[3]["result"]["content"][0]["text"]
    evidence = json.loads(replies[4]["result"]["content"][0]["text"])
    assert evidence["page"]["total"] == 3
    assert replies[5]["result"]["isError"] is True and "RADAR_NOT_FOUND" in replies[5]["result"]["content"][0]["text"]
    assert replies[6]["error"]["code"] == -32601


def test_mcp_reports_unavailable_radar_as_tool_error() -> None:
    replies = _mcp(f"http://127.0.0.1:{_free_port()}",
                   {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_source_status", "arguments": {}}})
    result = replies[1]["result"]
    assert result["isError"] is True and "RADAR_UNAVAILABLE" in result["content"][0]["text"]
