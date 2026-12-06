"""Entity extraction: repositories, models, papers, companies/products and technology topics.

Also maintains the Startup Explorer (Launch HN + manual imports) and Technology Radar tables.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar.models import Entity, RawSignal, Signal, SignalEntity, Startup, Technology
from radar.textutil import normalize_name

_GITHUB_URL = re.compile(r"https?://github\.com/([A-Za-z0-9][\w.-]*)/([\w.-]+)")
_GITHUB_RESERVED = {"orgs", "topics", "features", "settings", "marketplace", "sponsors", "about", "pricing", "login"}


def facts_for(session: Session, signal: Signal) -> dict[str, Any]:
    raw = session.get(RawSignal, signal.raw_signal_id)
    return dict((raw.payload or {}).get("_facts") or {}) if raw else {}


def upsert_entity(session: Session, kind: str, name: str, url: str | None = None,
                  description: str | None = None, attributes: dict[str, Any] | None = None) -> Entity:
    normalized = normalize_name(name)
    entity = session.scalars(select(Entity).where(Entity.kind == kind, Entity.normalized_name == normalized)).first()
    now = datetime.now(UTC)
    if entity is None:
        entity = Entity(kind=kind, name=name[:300], normalized_name=normalized, url=url, description=description,
                        attributes=attributes or {}, mention_count=0, first_seen_at=now, last_seen_at=now)
        session.add(entity)
        session.flush()
    entity.mention_count += 1
    entity.last_seen_at = now
    if url and not entity.url:
        entity.url = url
    if description and not entity.description:
        entity.description = description
    if attributes:
        entity.attributes = {**(entity.attributes or {}), **attributes}
    return entity


def link(session: Session, signal: Signal, entity: Entity, role: str = "mentions") -> None:
    session.execute(
        insert(SignalEntity).values(signal_id=signal.id, entity_id=entity.id, role=role).on_conflict_do_nothing()
    )


def _maturity_for_model(metrics: dict[str, Any]) -> str:
    downloads = int(metrics.get("downloads") or 0)
    if downloads >= 1_000_000:
        return "production"
    if downloads >= 10_000:
        return "emerging"
    return "experimental"


def _maturity_for_repo(metrics: dict[str, Any]) -> str:
    stars = int(metrics.get("stars") or 0)
    if stars >= 20_000:
        return "production"
    if stars >= 2_000:
        return "emerging"
    return "experimental"


def upsert_technology(session: Session, signal: Signal, entity: Entity, kind: str, facts: dict[str, Any]) -> None:
    normalized = normalize_name(entity.name)
    tech = session.scalars(select(Technology).where(Technology.kind == kind, Technology.normalized_name == normalized)).first()
    now = datetime.now(UTC)
    categories = list(dict.fromkeys([*(signal.topics or []), *([facts["task"]] if facts.get("task") else [])]))
    if kind == "model":
        maturity = _maturity_for_model(signal.metrics or {})
    elif kind == "repository":
        maturity = _maturity_for_repo(signal.metrics or {})
    else:
        maturity = "research"
    if tech is None:
        tech = Technology(entity_id=entity.id, name=entity.name, normalized_name=normalized, kind=kind,
                          source_signal_id=signal.id, first_seen_at=now)
        session.add(tech)
    tech.summary = signal.summary[:1000] if signal.summary else tech.summary
    tech.url = signal.url
    tech.license = facts.get("license") or tech.license
    tech.hardware = facts.get("hardware") or tech.hardware or {}
    tech.maturity = maturity
    tech.categories = categories
    tech.metrics = signal.metrics or {}
    tech.last_seen_at = now


def upsert_startup_from_launch(session: Session, signal: Signal, launch: dict[str, str], link_url: str | None) -> None:
    name = launch["name"]
    normalized = normalize_name(name)
    entity = upsert_entity(session, "company", name, url=link_url, description=launch.get("tagline"))
    link(session, signal, entity, role="launches")
    startup = session.scalars(select(Startup).where(Startup.normalized_name == normalized)).first()
    if startup is None:
        startup = Startup(name=name, normalized_name=normalized, source="hn_launch", first_signal_id=signal.id)
        session.add(startup)
    startup.entity_id = entity.id
    startup.batch = launch.get("batch") or startup.batch
    startup.one_liner = launch.get("tagline") or startup.one_liner
    startup.website = link_url or startup.website
    startup.source_url = signal.url
    startup.industries = list(dict.fromkeys([*(startup.industries or []), *(signal.industries or [])]))
    startup.technologies = list(dict.fromkeys([*(startup.technologies or []), *(signal.topics or [])]))
    if signal.embedding is not None:
        startup.embedding = signal.embedding


def extract(session: Session, signal: Signal, source_key: str, companies: list[str] | None = None) -> int:
    """Create entity links for one signal. Returns the number of entities linked."""
    facts = facts_for(session, signal)
    count = 0
    kind = facts.get("kind")

    if source_key == "github" and kind == "repository" and facts.get("full_name"):
        entity = upsert_entity(session, "repository", facts["full_name"], url=signal.url,
                               attributes={"license": facts.get("license"), "language": facts.get("language")})
        link(session, signal, entity, "subject")
        upsert_technology(session, signal, entity, "repository", facts)
        count += 1
    elif source_key == "github" and kind == "issue" and facts.get("repository"):
        entity = upsert_entity(session, "repository", facts["repository"],
                               url=f"https://github.com/{facts['repository']}")
        link(session, signal, entity, "mentions")
        count += 1
    elif source_key == "huggingface":
        entity = upsert_entity(session, "model", signal.title, url=signal.url, attributes={"license": facts.get("license")})
        link(session, signal, entity, "subject")
        upsert_technology(session, signal, entity, "model", facts)
        count += 1
    elif source_key == "arxiv":
        entity = upsert_entity(session, "paper", signal.title, url=signal.url)
        link(session, signal, entity, "subject")
        upsert_technology(session, signal, entity, "paper", facts)
        count += 1

    if kind == "startup" and facts.get("startup_name"):
        startup = session.scalars(select(Startup).where(
            Startup.normalized_name == normalize_name(facts["startup_name"]))).first()
        entity = upsert_entity(session, "company", facts["startup_name"], url=signal.url)
        link(session, signal, entity, "subject")
        if startup is not None:
            startup.entity_id = entity.id
            startup.first_signal_id = startup.first_signal_id or signal.id
            if signal.embedding is not None:
                startup.embedding = signal.embedding
        count += 1

    if facts.get("launch"):
        upsert_startup_from_launch(session, signal, facts["launch"], facts.get("link_url"))
        count += 1
    elif facts.get("show"):
        entity = upsert_entity(session, "product", facts["show"]["name"], url=facts.get("link_url"),
                               description=facts["show"].get("tagline"))
        link(session, signal, entity, "launches")
        count += 1

    text = f"{signal.title}\n{signal.summary}\n{facts.get('link_url') or ''}"
    for owner, repo in dict.fromkeys(_GITHUB_URL.findall(text)):
        if owner.lower() in _GITHUB_RESERVED:
            continue
        repo = repo.removesuffix(".git")
        entity = upsert_entity(session, "repository", f"{owner}/{repo}", url=f"https://github.com/{owner}/{repo}")
        link(session, signal, entity, "mentions")
        count += 1

    for topic in signal.topics or []:
        link(session, signal, upsert_entity(session, "technology", topic), "mentions")
        count += 1

    for company in companies or []:
        if 2 <= len(company) <= 80:
            link(session, signal, upsert_entity(session, "company", company), "mentions")
            count += 1
    return count
