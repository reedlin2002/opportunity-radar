"""REST API integration tests (FastAPI TestClient against the real test database)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from radar import settings_store
from radar.jobs.worker import Worker
from radar.pipeline.ingest import ingest_drafts
from radar.pipeline.runner import process_pending


@pytest.fixture
def client() -> Iterator[TestClient]:
    from radar.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def seeded(session, catalog, make_draft) -> dict[str, int]:
    """A small, explicitly synthetic test corpus (lives only in the test database)."""
    settings_store.update(session, {"cluster_assign_threshold": 0.45})
    drafts = [
        make_draft(f"gh:issue:{i}", title, "The client only runs through XWayland.", author=f"user{i}",
                   tags=["issue", "feature request"], extra={"kind": "issue", "labels": ["feature request"]})
        for i, title in enumerate([
            "Support Wayland natively in the desktop client",
            "Native Wayland support for the desktop client please",
            "Please add Wayland support to the desktop client",
        ])
    ]
    ingest_drafts(session, catalog["github"], drafts)
    ingest_drafts(session, catalog["rss:ithome"], [make_draft("rss:tw1", "台灣新創完成 A 輪募資，推出離線 OCR", "", region="taiwan")])
    session.commit()
    process_pending(session)
    session.commit()
    from sqlalchemy import select

    from radar.models import Opportunity

    return {"opportunity": session.scalars(select(Opportunity)).one().id}


def test_health_and_empty_overview(client, catalog) -> None:
    health = client.get("/api/health").json()
    assert health["status"] == "ok" and health["database"] == "ok" and health["fixture_mode"] is True
    overview = client.get("/api/overview").json()
    assert overview["counts"]["signals_total"] == 0 and overview["top_opportunities"] == []
    assert {s["key"] for s in overview["sources"]} >= {"hackernews", "github"}


def test_signal_search_filters_and_detail(client, seeded) -> None:
    all_signals = client.get("/api/signals").json()
    assert all_signals["total"] == 4
    assert all("pain_quote" in s for s in all_signals["items"])
    by_type = client.get("/api/signals", params={"type": "feature_request"}).json()
    assert by_type["total"] == 3
    taiwan = client.get("/api/signals", params={"region": "taiwan"}).json()
    assert taiwan["total"] == 1 and taiwan["items"][0]["signal_type"] == "funding"
    search = client.get("/api/signals", params={"q": "wayland", "sort": "relevance"}).json()
    assert search["total"] >= 3 and search["semantic"] is True
    empty = client.get("/api/signals", params={"from": "2001-01-01", "to": "2001-01-02"}).json()
    assert empty["total"] == 0
    detail = client.get(f"/api/signals/{search['items'][0]['id']}").json()
    assert detail["raw"]["content_hash"] and detail["classification_history"] and detail["pain_point"]["quote"]
    assert client.get("/api/signals/999999").status_code == 404


def test_bookmarks_round_trip(client, seeded) -> None:
    signal_id = client.get("/api/signals").json()["items"][0]["id"]
    assert client.post("/api/bookmarks", json={"target_type": "signal", "target_id": signal_id}).status_code == 201
    assert client.post("/api/bookmarks", json={"target_type": "signal", "target_id": signal_id}).status_code == 201
    marked = client.get("/api/signals", params={"bookmarked": True}).json()
    assert [s["id"] for s in marked["items"]] == [signal_id] and marked["items"][0]["bookmarked"]
    client.delete("/api/bookmarks", params={"target_type": "signal", "target_id": signal_id})
    assert client.get("/api/signals", params={"bookmarked": True}).json()["total"] == 0


def test_opportunity_detail_workspace_notes_and_brief(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    detail = client.get(f"/api/opportunities/{opp_id}").json()
    assert detail["counts"]["demand"] == 3 and len(detail["evidence"]) == 3
    assert detail["score"]["dimensions"] and detail["history"][0]["event_type"]
    assert all(e["signal"]["url"] for e in detail["evidence"])

    updated = client.patch(f"/api/opportunities/{opp_id}", json={"workspace_status": "researching"}).json()
    assert updated["workspace_status"] == "researching"
    assert client.patch(f"/api/opportunities/{opp_id}", json={"workspace_status": "bogus"}).status_code == 400
    board = client.get("/api/workspace").json()
    assert [c["items"][0]["id"] for c in board["columns"] if c["status"] == "researching"] == [opp_id]

    note = client.post(f"/api/opportunities/{opp_id}/notes", json={"kind": "validation", "title": "Interviewed 3 users",
                                                                   "body": "All three use XWayland today."}).json()
    assert note["id"]
    brief = client.get(f"/api/opportunities/{opp_id}/brief.md")
    assert brief.status_code == 200 and brief.headers["content-type"].startswith("text/markdown")
    text = brief.text
    for heading in ("# Product Brief", "## 問題", "## 評分", "## 證據清單", "## 給 AI Coding Agent 的指示", "Interviewed 3 users"):
        assert heading in text
    assert "https://example.test/gh:issue:0" in text  # evidence links back to the original sources

    history = client.get(f"/api/opportunities/{opp_id}").json()["history"]
    assert {"status_changed", "note_added"} <= {h["event_type"] for h in history}
    assert client.delete(f"/api/notes/{note['id']}").status_code == 200


def test_watchlist_and_alerts(client, seeded, session, make_draft, catalog) -> None:
    assert client.post("/api/watchlist", json={"kind": "keyword"}).status_code == 422
    watch = client.post("/api/watchlist", json={"kind": "keyword", "query": "wayland"}).json()
    assert watch["created"] is True
    assert client.post("/api/watchlist", json={"kind": "keyword", "query": "wayland"}).json()["created"] is False
    opp_watch = client.post("/api/watchlist", json={"kind": "opportunity", "target_id": seeded["opportunity"]}).json()
    assert opp_watch["created"]

    ingest_drafts(session, catalog["github"], [make_draft("gh:issue:9", "Wayland support for the desktop client is still missing",
                                                          "Same XWayland crash.", author="user9", tags=["issue", "feature request"],
                                                          extra={"kind": "issue", "labels": ["feature request"]})])
    session.commit()
    process_pending(session)
    session.commit()
    alerts = client.get("/api/alerts").json()
    kinds = {a["kind"] for a in alerts["items"]}
    assert "new_signals" in kinds and "demand_increase" in kinds and alerts["unread"] >= 2
    # Re-evaluating without new data does not repeat alerts.
    process_pending(session)
    session.commit()
    assert client.get("/api/alerts").json()["unread"] == alerts["unread"]
    client.post("/api/alerts/read-all")
    assert client.get("/api/alerts", params={"unread": True}).json()["items"] == []


def test_sources_sync_dedupe_and_fixture_collection(client, catalog) -> None:
    sources = client.get("/api/sources").json()
    keys = {s["key"] for s in sources["sources"]}
    assert {"hackernews", "github", "huggingface", "arxiv", "rss:ithome"} <= keys
    assert any(c["key"] == "ycombinator" and "scraping" in c["terms"] for c in sources["catalog"])
    first = client.post("/api/sources/hackernews/sync").json()
    second = client.post("/api/sources/hackernews/sync").json()
    assert first["created"] is True and second["created"] is False and first["job"]["id"] == second["job"]["id"]
    assert client.patch("/api/sources/arxiv", json={"enabled": False}).json()["enabled"] is False
    assert client.post("/api/sources/arxiv/sync").status_code == 409

    # The worker replays recorded real API responses (fixture mode) and the pipeline stores them.
    Worker(worker_id="test").drain(max_jobs=5, time_budget_s=120)
    signals = client.get("/api/signals").json()
    assert signals["total"] > 0
    assert all(s["source"]["key"] == "hackernews" for s in signals["items"])
    jobs = client.get("/api/jobs").json()["items"]
    assert {j["job_type"] for j in jobs} >= {"collect", "process"} and all(j["status"] == "succeeded" for j in jobs)


def test_settings_validation(client) -> None:
    view = client.get("/api/settings").json()
    assert view["values"]["llm_provider"] == "none" and "ANTHROPIC" not in str(view["values"])
    assert client.put("/api/settings", json={"changes": {"llm_provider": "skynet"}}).status_code == 400
    assert client.put("/api/settings", json={"changes": {"scoring_weights": {"demand_evidence": 10}}}).status_code == 400
    ok = client.put("/api/settings", json={"changes": {"ai_daily_budget_usd": 0.5}}).json()
    assert ok["values"]["ai_daily_budget_usd"] == 0.5


def test_markdown_and_url_imports(client, catalog) -> None:
    result = client.post("/api/imports/markdown", json={
        "markdown": "## 痛點一\n有沒有離線辨識發票的工具？\n\n## 痛點二\n每天手動整理報表很麻煩。", "label": "訪談摘要",
    }).json()
    assert result["stats"]["inserted"] == 2 and result["job"]["job_type"] == "process"
    batches = client.get("/api/imports").json()["items"]
    assert batches[0]["label"] == "訪談摘要" and batches[0]["item_count"] == 2

    blocked = client.post("/api/imports/url", json={"url": "https://www.ycombinator.com/rfs"})
    assert blocked.status_code == 400 and "條款" in blocked.json()["detail"]
    private = client.post("/api/imports/url", json={"url": "http://127.0.0.1:8000/api/health"})
    assert private.status_code == 400
    scheme = client.post("/api/imports/url", json={"url": "file:///etc/passwd"})
    assert scheme.status_code == 400


def test_startup_import_csv(client, catalog) -> None:
    csv = "name,website,one_liner,batch,industries\nAcme OCR,https://acme.test,Offline receipt OCR,W26,Finance;Productivity\n,missing,,,"
    result = client.post("/api/imports/startups", json={"content": csv, "format": "csv", "label": "測試名單"}).json()
    assert result["stats"]["inserted"] == 1 and result["errors"]
    startups = client.get("/api/startups").json()
    assert startups["items"][0]["name"] == "Acme OCR" and startups["items"][0]["industries"] == ["Finance", "Productivity"]


def test_reports_generate_and_export(client, seeded) -> None:
    report = client.post("/api/reports/generate", json={"kind": "weekly"}).json()
    assert report["kind"] == "weekly" and "## 值得關注的產品機會" in report["markdown"]
    exported = client.get(f"/api/reports/{report['id']}.md")
    assert exported.status_code == 200 and exported.text.startswith("# 每週情報")
    assert client.get("/api/reports").json()["items"][0]["id"] == report["id"]


def test_search_endpoint(client, seeded) -> None:
    results = client.get("/api/search", params={"q": "Wayland"}).json()
    assert results["signals"] and results["opportunities"]


def test_internal_tick_requires_token(client) -> None:
    assert client.post("/api/internal/tick").status_code == 404  # disabled without RADAR_INTERNAL_TOKEN


def test_opportunity_list_reports_evidence_independence(client, seeded) -> None:
    item = client.get("/api/opportunities").json()["items"][0]
    assert item["evidence_summary"]["independent_authors"] == 3
    assert item["evidence_summary"]["independent_sources"] == 1
    assert item["evidence_summary"]["demand_sources"] == ["github"]


def test_integrations_describe_agent_access_without_secrets(client, monkeypatch) -> None:
    from radar.config import get_settings

    open_view = client.get("/api/integrations").json()
    assert open_view["agent_api"]["auth"] == "none" and open_view["agent_api"]["read_only"] is True
    assert any(t["tool"] == "search_opportunities" for t in open_view["tools"])
    monkeypatch.setenv("RADAR_AGENT_API_TOKENS", "super-secret-token-1,super-secret-token-2")
    get_settings.cache_clear()
    try:
        locked = client.get("/api/integrations")
        assert locked.json()["agent_api"]["auth"] == "bearer" and locked.json()["agent_api"]["token_count"] == 2
        assert "super-secret" not in locked.text
    finally:
        monkeypatch.delenv("RADAR_AGENT_API_TOKENS")
        get_settings.cache_clear()
