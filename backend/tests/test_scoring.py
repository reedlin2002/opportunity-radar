"""Opportunity scoring is a pure, explainable function of the evidence bundle."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from radar.pipeline.scoring import EvidenceBundle, EvidenceItem, score
from radar.settings_store import DEFAULT_WEIGHTS

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def demand(n: int, sources: int = 1, days_ago: float = 3, severity: int = 1, engagement: int = 20) -> list[EvidenceItem]:
    return [EvidenceItem(signal_id=i, source_key=f"s{i % sources}", author=f"user{i}",
                         published_at=NOW - timedelta(days=days_ago + i), engagement=engagement, comments=5,
                         severity=severity) for i in range(n)]


def bundle(**kwargs) -> EvidenceBundle:
    defaults = {"demand": demand(6, sources=2), "competition": [], "feasibility": [], "first_seen_at": NOW - timedelta(days=40),
                "last_seen_at": NOW - timedelta(days=1), "momentum": 0.5, "competitor_corpus_size": 50, "now": NOW}
    return EvidenceBundle(**{**defaults, **kwargs})


def test_insufficient_demand_withholds_total() -> None:
    card = score(bundle(demand=demand(1)), DEFAULT_WEIGHTS)
    dims = {d.key: d for d in card.dimensions}
    assert dims["demand_evidence"].score is None and dims["demand_evidence"].confidence == "insufficient"
    assert card.total is None and card.evidence_confidence == "insufficient"


def test_every_dimension_explains_itself() -> None:
    card = score(bundle(), DEFAULT_WEIGHTS)
    for dim in card.dimensions:
        assert dim.rationale and dim.confidence in {"high", "medium", "low", "insufficient"}
        assert (dim.score is None) == (dim.confidence == "insufficient")
    assert card.total is not None and 0 <= card.total <= 100


def test_unknown_dimensions_are_excluded_not_zeroed() -> None:
    card = score(bundle(feasibility=[], competitor_corpus_size=5), DEFAULT_WEIGHTS)
    dims = {d.key: d for d in card.dimensions}
    assert dims["technical_feasibility"].score is None and dims["competitive_gap"].score is None
    known = [d for d in card.dimensions if d.score is not None]
    expected = sum(d.score * DEFAULT_WEIGHTS[d.key] for d in known) / sum(DEFAULT_WEIGHTS[d.key] for d in known)
    assert card.total == round(expected, 1)
    assert card.coverage == round(sum(DEFAULT_WEIGHTS[d.key] for d in known) / 100, 3)


def test_more_independent_evidence_scores_higher_and_more_confident() -> None:
    weak = score(bundle(demand=demand(2)), DEFAULT_WEIGHTS)
    strong = score(bundle(demand=demand(12, sources=3)), DEFAULT_WEIGHTS)
    weak_demand = next(d for d in weak.dimensions if d.key == "demand_evidence")
    strong_demand = next(d for d in strong.dimensions if d.key == "demand_evidence")
    assert strong_demand.score > weak_demand.score
    assert strong_demand.confidence == "high" and weak_demand.confidence == "low"


def test_momentum_needs_observation_window() -> None:
    card = score(bundle(first_seen_at=NOW - timedelta(days=5)), DEFAULT_WEIGHTS)
    momentum = next(d for d in card.dimensions if d.key == "market_momentum")
    assert momentum.score is None and "14" in momentum.rationale


def test_strong_competition_lowers_gap() -> None:
    rivals = [EvidenceItem(signal_id=100 + i, source_key="github", author=None, published_at=NOW, similarity=0.7,
                           stars=5000) for i in range(3)]
    open_field = next(d for d in score(bundle(), DEFAULT_WEIGHTS).dimensions if d.key == "competitive_gap")
    crowded = next(d for d in score(bundle(competition=rivals), DEFAULT_WEIGHTS).dimensions if d.key == "competitive_gap")
    assert crowded.score < open_field.score
    assert set(crowded.evidence_ids) <= {100, 101, 102}


def test_weights_are_adjustable() -> None:
    feasible = [EvidenceItem(signal_id=200 + i, source_key="huggingface", author=None, published_at=NOW,
                             similarity=0.6, license="apache-2.0", maturity="production", kind="model") for i in range(5)]
    base = score(bundle(feasibility=feasible), DEFAULT_WEIGHTS)
    tilted = score(bundle(feasibility=feasible), {**DEFAULT_WEIGHTS, "technical_feasibility": 60})
    assert tilted.weights["technical_feasibility"] == 60.0
    assert tilted.total != base.total
