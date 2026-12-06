"""Agent API (/api/agent/v1): read-only, token-protected, privacy-preserving access for AI agents.

Behaviour is verified through HTTP only, against the real test database.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from radar import settings_store
from radar.config import get_settings
from radar.models import Opportunity
from radar.pipeline.ingest import ingest_drafts
from radar.pipeline.runner import process_pending

AGENT = "/api/agent/v1"


@pytest.fixture
def client() -> Iterator[TestClient]:
    from radar.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def seeded(session, catalog, make_draft) -> dict[str, int]:
    """Explicitly synthetic corpus (test database only): one Wayland opportunity, one Taiwan funding signal."""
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
    opp = session.scalars(select(Opportunity)).one()
    return {"opportunity": opp.id, "cluster": opp.cluster_id}


@pytest.fixture
def configure(monkeypatch) -> Iterator[object]:
    """Set RADAR_* environment variables for one test and rebuild the cached settings."""

    def apply(**env: str) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()

    yield apply
    get_settings.cache_clear()


def test_token_is_required_when_configured(configure, catalog) -> None:
    from radar.main import create_app

    configure(RADAR_AGENT_API_TOKENS="old-token, new-token")
    with TestClient(create_app()) as c:
        missing = c.get(f"{AGENT}/status")
        assert missing.status_code == 401 and missing.headers["www-authenticate"] == "Bearer"
        assert "RADAR_API_TOKEN" in missing.json()["detail"]
        assert c.get(f"{AGENT}/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
        for token in ("old-token", "new-token"):  # several tokens allow rotation
            assert c.get(f"{AGENT}/status", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_production_without_token_refuses_to_serve(configure, catalog) -> None:
    from radar.main import create_app

    configure(RADAR_ENV="production")
    with TestClient(create_app()) as c:
        response = c.get(f"{AGENT}/status")
        assert response.status_code == 503 and "RADAR_AGENT_API_TOKENS" in response.json()["detail"]


def test_rate_limit_returns_429_with_retry_after(configure, catalog) -> None:
    from radar.main import create_app

    configure(RADAR_AGENT_RATE_LIMIT_PER_MINUTE="3")
    with TestClient(create_app()) as c:
        assert [c.get(f"{AGENT}/status").status_code for _ in range(3)] == [200, 200, 200]
        limited = c.get(f"{AGENT}/status")
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1


def test_agent_api_is_read_only(client) -> None:
    from sqlalchemy import text as sql

    from radar.api.agent import read_only_db

    paths = {p: ops for p, ops in client.get("/openapi.json").json()["paths"].items() if p.startswith(AGENT)}
    assert len(paths) >= 12 and all(set(ops) == {"get"} for ops in paths.values())
    session_iter = read_only_db()
    session = next(session_iter)
    with pytest.raises(Exception, match="read-only transaction"):
        session.execute(sql("INSERT INTO user_settings (key, value, updated_at) VALUES ('x', '1', now())"))
    session_iter.close()


def test_agent_only_app_exposes_nothing_else(catalog) -> None:
    from radar.main import create_app

    with TestClient(create_app(agent_only=True)) as c:
        assert c.get("/api/health").json()["mode"] == "agent-only"
        assert c.get(f"{AGENT}/status").status_code == 200
        for private in ("/api/opportunities", "/api/settings", "/api/sources", "/api/signals"):
            assert c.get(private).status_code == 404
        assert c.post("/api/sync").status_code in {404, 405}


def test_search_opportunities_returns_envelope_without_personal_fields(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    client.patch(f"/api/opportunities/{opp_id}", json={"workspace_status": "researching"})
    client.post(f"/api/opportunities/{opp_id}/notes", json={"title": "PRIVATE-NOTE", "body": "secret interview"})

    body = client.get(f"{AGENT}/opportunities").json()

    assert body["meta"]["api_version"] == "1" and body["meta"]["untrusted_content"] is True
    assert body["meta"]["data_mode"] == "fixture"  # the test settings replay recorded responses
    assert body["page"] == {"page": 1, "page_size": 20, "total": 1, "has_more": False, "next_page": None}
    item = body["data"][0]
    assert item["id"] == opp_id
    assert item["evidence_confidence"] in {"low", "medium", "high", "insufficient"}
    assert item["score"]["method"] == "rules" and "total" in item["score"]
    assert item["evidence_summary"]["demand_mentions"] == 3
    assert item["evidence_summary"]["independent_authors"] == 3
    assert item["evidence_summary"]["independent_sources"] == 1
    text = str(body)
    for private in ("workspace_status", "validation_status", "bookmarked", "watch_id", "PRIVATE-NOTE", "notes"):
        assert private not in text


def test_search_signals_with_filters_provenance_and_pagination(client, seeded) -> None:
    body = client.get(f"{AGENT}/signals", params={"q": "wayland", "page_size": 2}).json()
    assert body["page"]["total"] == 3 and body["page"]["has_more"] is True and body["page"]["next_page"] == 2
    item = body["data"][0]
    assert item["provenance"]["source"] == "github" and item["provenance"]["origin"] == "collected"
    assert item["provenance"]["url"].startswith("https://example.test/") and item["provenance"]["published_at"]
    assert item["analysis"]["method"] == "rules" and item["pain_quote"]
    assert "bookmarked" not in item and "raw" not in item

    taiwan = client.get(f"{AGENT}/signals", params={"region": "taiwan"}).json()
    assert taiwan["page"]["total"] == 1 and taiwan["data"][0]["signal_type"] == "funding"
    assert client.get(f"{AGENT}/signals", params={"technology": "ocr"}).json()["page"]["total"] == 1
    assert client.get(f"{AGENT}/signals", params={"source": "github", "type": "feature_request"}).json()["page"]["total"] == 3
    assert client.get(f"{AGENT}/signals", params={"from": "2001-01-01", "to": "2001-01-02"}).json()["data"] == []
    assert client.get(f"{AGENT}/signals", params={"q": "wayland", "mode": "keyword"}).json()["page"]["total"] == 3
    assert client.get(f"{AGENT}/signals", params={"page_size": 51}).status_code == 422


def test_get_signal_traces_back_to_the_raw_record(client, seeded) -> None:
    signal_id = client.get(f"{AGENT}/signals", params={"q": "wayland"}).json()["data"][0]["id"]
    detail = client.get(f"{AGENT}/signals/{signal_id}").json()["data"]
    assert detail["provenance"]["external_id"].startswith("gh:issue:") and len(detail["provenance"]["content_hash"]) == 64
    assert detail["pain_point"]["quote"] and detail["pain_point"]["cluster_id"]
    assert detail["opportunities"] and detail["opportunities"][0]["evidence_kind"] == "demand"
    assert "payload" not in str(detail)
    assert client.get(f"{AGENT}/signals/999999").status_code == 404


def test_search_pain_points_returns_quotes_with_sources(client, seeded) -> None:
    body = client.get(f"{AGENT}/pain-points", params={"q": "wayland"}).json()
    assert body["page"]["total"] == 1
    cluster = body["data"][0]
    assert cluster["id"] == seeded["cluster"] and cluster["mention_count"] == 3 and cluster["author_count"] == 3
    assert cluster["opportunity"]["id"] == seeded["opportunity"]
    quote = cluster["sample_quotes"][0]
    assert quote["quote"] and quote["url"].startswith("https://example.test/") and quote["published_at"]
    assert client.get(f"{AGENT}/pain-points", params={"min_sources": 2}).json()["data"] == []
    assert client.get(f"{AGENT}/pain-points", params={"source": "rss:ithome"}).json()["data"] == []
    assert client.get(f"{AGENT}/pain-points", params={"region": "global"}).json()["page"]["total"] == 1


def test_get_pain_point_cluster_lists_every_mention(client, seeded) -> None:
    detail = client.get(f"{AGENT}/pain-points/{seeded['cluster']}").json()["data"]
    assert len(detail["mentions"]) == 3 and detail["mentions_total"] == 3
    mention = detail["mentions"][0]
    assert mention["quote"] and mention["signal"]["provenance"]["url"] and mention["method"] == "rules"
    assert detail["evidence_summary"]["independent_authors"] == 3
    assert isinstance(detail["existing_solutions"], list)
    assert client.get(f"{AGENT}/pain-points/999999").status_code == 404


def _add_personal_state(client, opp_id: int) -> None:
    client.patch(f"/api/opportunities/{opp_id}", json={"workspace_status": "validating", "validation_status": "validated"})
    client.post(f"/api/opportunities/{opp_id}/notes", json={"title": "PRIVATE-NOTE", "body": "secret interview notes"})
    client.post("/api/bookmarks", json={"target_type": "opportunity", "target_id": opp_id})


def test_opportunity_details_explain_score_and_confidence_separately(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    _add_personal_state(client, opp_id)
    detail = client.get(f"{AGENT}/opportunities/{opp_id}").json()["data"]
    card = detail["score_card"]
    assert card["method"] == "rules" and card["evidence_confidence"] == detail["evidence_confidence"]
    demand = next(d for d in card["dimensions"] if d["key"] == "demand_evidence")
    assert demand["rationale"] and demand["confidence"] and demand["inputs"]["mentions"] == 3
    assert set(card["weights"]) == {d["key"] for d in card["dimensions"]}
    assert detail["evidence_summary"]["demand_mentions"] == 3
    assert {"existing_solutions", "oss_resources", "assessments", "mvp_scope", "risks"} <= set(detail)
    assert detail["narrative"]["method"] == "rules"
    for private in ("PRIVATE-NOTE", "secret interview", "validating", "validated", "workspace", "bookmarked"):
        assert private not in str(detail)
    assert client.get(f"{AGENT}/opportunities/999999").status_code == 404


def test_opportunity_evidence_is_paged_and_traceable(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    body = client.get(f"{AGENT}/opportunities/{opp_id}/evidence", params={"kind": "demand", "page_size": 2}).json()
    assert body["page"]["total"] == 3 and len(body["data"]["items"]) == 2 and body["page"]["has_more"]
    item = body["data"]["items"][0]
    assert item["kind"] == "demand" and item["signal"]["provenance"]["url"] and item["added_at"]
    assert body["data"]["summary"]["independent_authors"] == 3
    assert client.get(f"{AGENT}/opportunities/{opp_id}/evidence", params={"kind": "competition"}).json()["data"]["items"] == []


def test_opportunity_history_hides_personal_events(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    _add_personal_state(client, opp_id)
    history = client.get(f"{AGENT}/opportunities/{opp_id}/history").json()["data"]
    assert history["scores"] and history["scores"][0]["evidence_confidence"]
    assert "demand_evidence" in history["scores"][0]["dimensions"]
    events = {e["event_type"] for e in history["events"]}
    assert "created" in events and not events & {"note_added", "status_changed"}
    assert "PRIVATE-NOTE" not in str(history)


def test_product_brief_for_agents_excludes_research_notes(client, seeded) -> None:
    opp_id = seeded["opportunity"]
    _add_personal_state(client, opp_id)
    brief = client.get(f"{AGENT}/opportunities/{opp_id}/brief.md")
    assert brief.status_code == 200 and brief.headers["content-type"].startswith("text/markdown")
    assert "## 證據清單" in brief.text and "https://example.test/gh:issue:0" in brief.text
    assert "PRIVATE-NOTE" not in brief.text and "## 研究筆記" not in brief.text
    # The owner's own export (full API) still includes notes.
    assert "PRIVATE-NOTE" in client.get(f"/api/opportunities/{opp_id}/brief.md").text


def test_search_startups_by_keyword_industry_and_batch(client, catalog) -> None:
    csv = ("name,website,one_liner,batch,industries,technologies\n"
           "Acme OCR,https://acme.test,Offline receipt OCR for accountants,W26,Finance;Productivity,OCR\n"
           "Beta Robotics,https://beta.test,Warehouse picking robots,S25,Logistics,Robotics\n")
    client.post("/api/imports/startups", json={"content": csv, "format": "csv", "label": "測試名單"})
    found = client.get(f"{AGENT}/startups", params={"q": "receipt", "mode": "keyword"}).json()
    assert [s["name"] for s in found["data"]] == ["Acme OCR"]
    assert found["data"][0]["provenance"]["origin"] == "manual_import"
    assert client.get(f"{AGENT}/startups", params={"industry": "logistics"}).json()["data"][0]["name"] == "Beta Robotics"
    assert client.get(f"{AGENT}/startups", params={"batch": "W26"}).json()["page"]["total"] == 1
    assert client.get(f"{AGENT}/startups", params={"technology": "ocr"}).json()["page"]["total"] == 1


def test_search_technologies_from_recorded_sources(client, catalog) -> None:
    from radar.jobs.worker import Worker

    client.post("/api/sources/huggingface/sync")
    Worker(worker_id="test").drain(max_jobs=5, time_budget_s=120)
    everything = client.get(f"{AGENT}/technologies", params={"page_size": 50}).json()
    assert everything["page"]["total"] > 0
    tech = everything["data"][0]
    assert tech["kind"] == "model" and tech["provenance"]["url"] and "license" in tech and "hardware" in tech
    popular = client.get(f"{AGENT}/technologies", params={"sort": "popular", "page_size": 5}).json()["data"]
    likes = [t["metrics"].get("likes", 0) for t in popular]
    assert likes == sorted(likes, reverse=True)
    assert client.get(f"{AGENT}/technologies", params={"kind": "paper"}).json()["data"] == []


def test_market_trends_summarise_recent_change(client, seeded) -> None:
    trends = client.get(f"{AGENT}/trends", params={"days": 7}).json()["data"]
    assert trends["window_days"] == 7 and trends["signal_volume"]["current"] == 4
    assert any(t["topic"] == "OCR" for t in trends["topics"])
    assert trends["opportunities_with_new_evidence"][0]["id"] == seeded["opportunity"]
    assert trends["rising_pain_points"][0]["id"] == seeded["cluster"]
    assert "已蒐集" in trends["note"]
    # Collection began inside the comparison window, so growth figures must not be read as market change.
    assert trends["comparison"]["reliable"] is False and trends["comparison"]["collection_started_at"]
    assert "蒐集" in trends["comparison"]["warning"]
    taiwan = client.get(f"{AGENT}/trends", params={"days": 7, "region": "taiwan"}).json()["data"]
    assert taiwan["signal_volume"]["current"] == 1
    assert client.get(f"{AGENT}/trends", params={"days": 3}).status_code == 422


def test_regional_trends_scope_technologies_and_collection_start(client, seeded, session) -> None:
    from datetime import UTC, datetime, timedelta

    from radar.models import Signal, Technology

    now = datetime.now(UTC)
    for signal in session.scalars(select(Signal)):
        signal.created_at = now - timedelta(days=1 if signal.region == "taiwan" else 30)
        session.add(Technology(
            name=f"Technology {signal.id}", normalized_name=f"technology-{signal.id}", kind="model",
            source_signal_id=signal.id, last_seen_at=now,
        ))
    session.commit()
    global_data = client.get(f"{AGENT}/trends").json()["data"]
    regional = client.get(f"{AGENT}/trends", params={"region": "taiwan"}).json()["data"]
    expected = session.scalar(select(Signal.id).where(Signal.region == "taiwan"))
    assert [t["name"] for t in regional["technologies"]] == [f"Technology {expected}"]
    assert global_data["comparison"]["reliable"] is True
    assert regional["comparison"]["reliable"] is False
