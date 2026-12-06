"""Incremental semantic clustering of pain points.

New pain points join the nearest active cluster when cosine similarity >= the assign threshold, otherwise
they start a new cluster. A daily pass merges clusters whose centroids converged. Cue phrases used to find
complaints ("is there a tool", "I wish") are stripped before embedding so clusters form around the problem,
not around the phrasing.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar.models import OpportunityHistory, PainPoint, PainPointCluster, Signal
from radar.pipeline import lexicon as lx
from radar.textutil import fingerprint_text, normalize_whitespace

_STOPWORDS = set(
    ["a", "an", "the", "and", "or", "but", "if", "then", "else", "of", "to", "in", "on", "for", "with", "without", "at", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those", "there", "their", "they", "them", "we", "our", "you", "your", "i", "me", "my", "he", "she", "his", "her", "not", "no", "yes", "do", "does", "did", "doing", "have", "has", "had", "can", "could", "would", "should", "will", "just", "so", "very", "really", "any", "some", "more", "most", "much", "many", "such", "than", "too", "also", "only", "about", "into", "over", "under", "out", "up", "down", "how", "what", "which", "who", "whom", "why", "when", "where", "all", "each", "other", "one", "two", "get", "got", "use", "used", "using", "make", "made", "like", "want", "need", "way", "thing", "things", "something", "anything", "someone", "people", "tool", "tools", "app", "apps", "wish", "looking", "know", "anyone", "else", "does", "don't", "doesn't", "i'm", "it's", "that's", "there's", "isn't", "can't", "won't", "would've", "let", "still", "even", "though", "while", "because", "since", "lot", "lots", "maybe", "probably", "actually", "pretty", "quite"]
)
_TOKEN = re.compile(r"[a-z][a-z0-9+#.\-]{2,}|[一-鿿]{2,}")


def strip_cues(text: str) -> str:
    for rule in lx.PAIN_RULES:
        if rule.kind in {"demand", "feature"} or not rule.categories:
            text = rule.pattern.sub(" ", text)
    return normalize_whitespace(text)


def clustering_text(statement: str, context: str | None = None) -> str:
    core = strip_cues(statement) or statement
    return f"{core}\n{context}" if context else core


def keywords(texts: list[str], limit: int = 6) -> list[str]:
    counts: Counter[str] = Counter()
    for text in texts:
        tokens = {t for t in _TOKEN.findall(fingerprint_text(text)) if t not in _STOPWORDS}
        counts.update(tokens)
    return [word for word, n in counts.most_common(limit * 2) if n >= 1][:limit]


def assign(session: Session, pain_point: PainPoint, threshold: float) -> PainPointCluster:
    vector = pain_point.embedding
    distance = PainPointCluster.centroid.cosine_distance(vector)
    row = session.execute(
        select(PainPointCluster, distance.label("distance"))
        .where(PainPointCluster.status == "active", PainPointCluster.centroid.is_not(None))
        .order_by(distance)
        .limit(1)
    ).first()
    if row is not None and (1 - float(row.distance)) >= threshold:
        cluster: PainPointCluster = row[0]
        n = max(cluster.mention_count, 1)
        centroid = np.asarray(cluster.centroid, dtype=np.float32) * n + np.asarray(vector, dtype=np.float32)
        cluster.centroid = (centroid / (np.linalg.norm(centroid) or 1.0)).tolist()
        cluster.mention_count = n + 1
    else:
        cluster = PainPointCluster(title=pain_point.statement[:300], centroid=list(vector), mention_count=1,
                                   label_method="medoid")
        session.add(cluster)
        session.flush()
    pain_point.cluster_id = cluster.id
    return cluster


def _week_key(moment: datetime) -> str:
    iso = moment.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def refresh(session: Session, cluster: PainPointCluster, now: datetime | None = None) -> None:
    """Recompute counts, time range, weekly trend, momentum, keywords and the medoid title."""
    now = now or datetime.now(UTC)
    rows = session.execute(
        select(PainPoint, Signal)
        .join(Signal, Signal.id == PainPoint.signal_id)
        .where(PainPoint.cluster_id == cluster.id, Signal.duplicate_of_id.is_(None))
    ).all()
    if not rows:
        cluster.mention_count = 0
        return
    vectors = np.asarray([pp.embedding for pp, _ in rows], dtype=np.float32)
    centroid = vectors.mean(axis=0)
    centroid /= np.linalg.norm(centroid) or 1.0
    cluster.centroid = centroid.tolist()
    medoid_index = int(np.argmax(vectors @ centroid))
    medoid = rows[medoid_index][0]
    if cluster.label_method == "medoid" or not cluster.title:
        cluster.title = medoid.statement[:300]

    moments = [(s.published_at or s.fetched_at) for _, s in rows]
    cluster.mention_count = len(rows)
    cluster.author_count = len({(s.source_id, s.author) for _, s in rows if s.author}) or len(rows)
    cluster.source_count = len({s.source_id for _, s in rows})
    cluster.first_seen_at = min(moments)
    cluster.last_seen_at = max(moments)

    weeks = Counter(_week_key(m) for m in moments)
    timeline = []
    for offset in range(11, -1, -1):
        key = _week_key(now - timedelta(weeks=offset))
        timeline.append({"week": key, "count": weeks.get(key, 0)})
    cluster.weekly_counts = timeline
    recent = sum(1 for m in moments if m >= now - timedelta(days=14))
    prior = sum(1 for m in moments if now - timedelta(days=28) <= m < now - timedelta(days=14))
    observed_days = (now - cluster.first_seen_at).days
    cluster.momentum = None if observed_days < 14 else round((recent - prior) / max(prior, 1), 3)

    cluster.keywords = keywords([pp.statement for pp, _ in rows])
    cluster.categories = [c for c, _ in Counter(c for pp, _ in rows for c in (pp.categories or [])).most_common(4)]
    cluster.audience = [a for a, _ in Counter(a for pp, _ in rows for a in (pp.audience or [])).most_common(4)]
    cluster.updated_at = now


def merge_similar(session: Session, threshold: float) -> list[dict[str, Any]]:
    """Merge active clusters whose centroids are at least `threshold` similar. Returns merge records."""
    from radar.models import Opportunity  # local import to avoid a cycle in type checkers

    merges: list[dict[str, Any]] = []
    clusters = session.scalars(
        select(PainPointCluster).where(PainPointCluster.status == "active", PainPointCluster.centroid.is_not(None))
        .order_by(PainPointCluster.mention_count.desc())
    ).all()
    alive = {c.id: c for c in clusters}
    for big in clusters:
        if big.id not in alive:
            continue
        distance = PainPointCluster.centroid.cosine_distance(big.centroid)
        candidates = session.execute(
            select(PainPointCluster.id, distance.label("distance"))
            .where(PainPointCluster.status == "active", PainPointCluster.id != big.id)
            .order_by(distance)
            .limit(5)
        ).all()
        for cand_id, dist in candidates:
            small = alive.get(cand_id)
            if small is None or (1 - float(dist)) < threshold or small.mention_count > big.mention_count:
                continue
            opp_big = session.scalars(select(Opportunity).where(Opportunity.cluster_id == big.id)).first()
            opp_small = session.scalars(select(Opportunity).where(Opportunity.cluster_id == small.id)).first()
            if opp_big is not None and opp_small is not None:
                continue  # both already tracked separately; keep their histories intact
            for pp in session.scalars(select(PainPoint).where(PainPoint.cluster_id == small.id)):
                pp.cluster_id = big.id
            if opp_small is not None:
                opp_small.cluster_id = big.id
                session.add(OpportunityHistory(opportunity_id=opp_small.id, event_type="merged",
                                               summary=f"痛點群組 #{small.id} 併入 #{big.id}",
                                               data={"from_cluster": small.id, "to_cluster": big.id}))
            small.status, small.merged_into_id = "merged", big.id
            alive.pop(small.id, None)
            merges.append({"from": small.id, "to": big.id, "similarity": round(1 - float(dist), 3)})
            session.flush()
            refresh(session, big)
    return merges
