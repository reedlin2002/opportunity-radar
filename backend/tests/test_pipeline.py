"""Ingestion, de-duplication and the intelligence pipeline against a real PostgreSQL database."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from radar import settings_store
from radar.ai.guard import verify_quote
from radar.models import (
    Opportunity,
    OpportunityEvidence,
    OpportunityHistory,
    OpportunityScore,
    PainPoint,
    RawSignal,
    Signal,
    Startup,
    Technology,
)
from radar.pipeline.ingest import ingest_drafts
from radar.pipeline.runner import analyze, process_pending

WAYLAND = [
    ("gh:issue:1", "[Feature Request] Support Wayland natively in the desktop client", "user1"),
    ("gh:issue:2", "Add Wayland support to the desktop client overlay", "user2"),
    ("gh:issue:3", "Native Wayland support for the desktop client please", "user3"),
]


@pytest.fixture(autouse=True)
def _hashing_threshold(session):
    # Tests use the offline hashing embedder; its paraphrase similarity (~0.5-0.65) is lower than the neural
    # model the threshold is calibrated for.
    settings_store.update(session, {"cluster_assign_threshold": 0.45})
    session.commit()


def ingest_wayland(session, catalog, make_draft):
    drafts = [make_draft(eid, title, "The client only runs through XWayland and crashes.", author=a,
                         tags=["issue", "feature request"], extra={"kind": "issue", "labels": ["feature request"],
                                                                     "repository": "acme/desktop"})
              for eid, title, a in WAYLAND]
    return ingest_drafts(session, catalog["github"], drafts)


def test_ingest_is_idempotent_and_detects_content_changes(session, catalog, make_draft) -> None:
    source = catalog["hackernews"]
    first = ingest_drafts(session, source, [make_draft("hn:1", "Is there a tool to OCR receipts offline?")])
    again = ingest_drafts(session, source, [make_draft("hn:1", "Is there a tool to OCR receipts offline?")])
    changed = ingest_drafts(session, source, [make_draft("hn:1", "Is there a tool to OCR invoices offline?")])
    session.commit()
    assert (first.inserted, again.unchanged, changed.updated) == (1, 1, 1)
    assert session.scalar(select(func.count(Signal.id))) == 1
    assert session.scalar(select(func.count(RawSignal.id))) == 1
    signal = session.scalars(select(Signal)).one()
    assert signal.processed_at is None and "invoices" in signal.title


def test_cross_source_duplicates_are_linked_not_counted_twice(session, catalog, make_draft) -> None:
    article = "https://news.example.com/ai-ocr-launch?utm_source=hn"
    ingest_drafts(session, catalog["rss:ithome"], [make_draft("rss:a", "AI OCR startup launches", url="https://news.example.com/ai-ocr-launch")])
    ingest_drafts(session, catalog["hackernews"], [make_draft("hn:9", "AI OCR startup launches today", url="https://news.ycombinator.com/item?id=9",
                                                              canonical_url="https://news.example.com/ai-ocr-launch")])
    ingest_drafts(session, catalog["manual"], [make_draft("manual:1", "AI OCR startup launches", url=article)])
    session.commit()
    stats = process_pending(session)
    session.commit()
    assert stats["duplicates"] == 2
    primary, *dups = session.scalars(select(Signal).order_by(Signal.id)).all()
    assert primary.duplicate_of_id is None
    assert {d.duplicate_of_id for d in dups} == {primary.id}
    assert {d.duplicate_reason for d in dups} <= {"url", "content"}


def test_pipeline_builds_traceable_opportunity(session, catalog, make_draft) -> None:
    ingest_wayland(session, catalog, make_draft)
    session.commit()
    stats = process_pending(session)
    session.commit()
    assert stats["pain_points"] == 3 and stats["opportunities_created"] == 1

    # Every pain point quotes its own signal verbatim.
    for pain in session.scalars(select(PainPoint)):
        signal = session.get(Signal, pain.signal_id)
        assert verify_quote(pain.quote, signal.title, signal.summary)

    opp = session.scalars(select(Opportunity)).one()
    evidence = session.scalars(select(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id)).all()
    assert {e.kind for e in evidence} == {"demand"} and len(evidence) == 3
    # Evidence -> signal -> raw record -> source URL is an unbroken chain.
    for e in evidence:
        signal = session.get(Signal, e.signal_id)
        raw = session.get(RawSignal, signal.raw_signal_id)
        assert raw is not None and raw.external_id == signal.external_id and signal.url
    score = session.scalars(select(OpportunityScore).where(OpportunityScore.opportunity_id == opp.id)).one()
    demand_dim = next(d for d in score.dimensions if d["key"] == "demand_evidence")
    assert set(demand_dim["evidence_ids"]) <= {e.signal_id for e in evidence}
    assert opp.score_total is not None and opp.evidence_confidence in {"low", "medium"}
    assert session.scalars(select(OpportunityHistory).where(OpportunityHistory.event_type == "created")).first()


def test_new_signals_update_an_existing_opportunity(session, catalog, make_draft) -> None:
    ingest_wayland(session, catalog, make_draft)
    session.commit()
    process_pending(session)
    session.commit()
    opp = session.scalars(select(Opportunity)).one()
    before_scores = session.scalar(select(func.count(OpportunityScore.id)))

    ingest_drafts(session, catalog["github"], [make_draft(
        "gh:issue:4", "Please add Wayland support to the desktop client", "Still broken under XWayland.", author="user4",
        tags=["issue", "feature request"], extra={"kind": "issue", "labels": ["feature request"]})])
    session.commit()
    stats = process_pending(session)
    session.commit()

    assert stats["opportunities_updated"] == 1
    session.refresh(opp)
    assert opp.demand_count == 4
    events = [h.summary for h in session.scalars(select(OpportunityHistory).where(
        OpportunityHistory.opportunity_id == opp.id, OpportunityHistory.event_type == "evidence_added"))]
    assert any("需求證據 1 筆" in e for e in events)
    assert session.scalar(select(func.count(OpportunityScore.id))) > before_scores  # history kept, not overwritten


def test_supply_signals_become_feasibility_or_competition_evidence(session, catalog, make_draft) -> None:
    ingest_wayland(session, catalog, make_draft)
    session.commit()
    process_pending(session)
    session.commit()
    ingest_drafts(session, catalog["github"], [make_draft(
        "gh:repo:1", "acme/wayland-desktop-client: Native Wayland support for the desktop client",
        "Native Wayland support for the desktop client without XWayland", author="acme", type_hint="open_source_project",
        metrics={"stars": 3000}, extra={"kind": "repository", "full_name": "acme/wayland-desktop-client", "license": "MIT"})])
    session.commit()
    process_pending(session)
    session.commit()
    supply = session.scalars(select(OpportunityEvidence).where(OpportunityEvidence.kind != "demand")).all()
    assert supply, "a closely matching repository should be linked to the opportunity"
    tech = session.scalars(select(Technology)).one()
    assert tech.license == "MIT" and tech.maturity == "emerging"


def test_launch_hn_creates_startup_and_daily_analysis_is_stable(session, catalog, make_draft) -> None:
    ingest_drafts(session, catalog["hackernews"], [make_draft(
        "hn:launch", "Launch HN: Acme (YC W26) – Offline OCR for receipts", "We built Acme.",
        extra={"launch": {"name": "Acme", "batch": "W26", "tagline": "Offline OCR for receipts"}})])
    ingest_wayland(session, catalog, make_draft)
    session.commit()
    process_pending(session)
    session.commit()
    startup = session.scalars(select(Startup)).one()
    assert (startup.name, startup.batch, startup.source) == ("Acme", "W26", "hn_launch")
    first = analyze(session)
    session.commit()
    second = analyze(session)
    session.commit()
    assert first["opportunities"] == second["opportunities"] == 1
    # Re-running analysis with unchanged evidence does not add score snapshots.
    snapshots = session.scalar(select(func.count(OpportunityScore.id)))
    analyze(session)
    session.commit()
    assert session.scalar(select(func.count(OpportunityScore.id))) == snapshots
