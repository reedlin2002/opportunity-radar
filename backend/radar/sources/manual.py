"""Manual imports: Markdown, a single URL, and startup lists (CSV/JSON). Provenance is kept in import_batches."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar.config import get_settings
from radar.models import DataSource, ImportBatch, Startup
from radar.pipeline.ingest import IngestStats, ingest_drafts
from radar.sources.base import SignalDraft
from radar.sources.netguard import UrlRejected, check_url_allowed, robots_allows
from radar.textutil import canonicalize_url, normalize_name, normalize_whitespace, truncate

MAX_URL_BYTES = 2_000_000
_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$", re.M)


class ImportError_(ValueError):
    pass


@dataclass
class ImportResult:
    batch_id: int
    stats: IngestStats
    errors: list[str] = field(default_factory=list)


def manual_source(session: Session) -> DataSource:
    source = session.scalars(select(DataSource).where(DataSource.key == "manual")).first()
    if source is None:
        source = DataSource(key="manual", name="手動匯入", kind="manual", region="global", enabled=True, config={},
                            cursor={})
        session.add(source)
        session.flush()
    return source


def split_markdown(markdown: str, fallback_title: str) -> list[tuple[str, str]]:
    """Split on #, ## or ### headings. Text before the first heading becomes its own item."""
    text = markdown.replace("\r\n", "\n").strip()
    matches = list(_HEADING.finditer(text))
    if not matches:
        first_line = text.split("\n", 1)[0].strip().lstrip("#").strip()
        return [(truncate(first_line or fallback_title, 200), text)]
    sections: list[tuple[str, str]] = []
    preface = text[: matches[0].start()].strip()
    if preface:
        sections.append((fallback_title, preface))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        if body or len(matches) == 1:
            sections.append((match.group(2).strip(), body))
    return sections


def import_markdown(session: Session, markdown: str, label: str, original_url: str | None = None,
                    note: str | None = None, region: str = "global",
                    published_at: datetime | None = None) -> ImportResult:
    if not markdown or not markdown.strip():
        raise ImportError_("內容是空的。")
    if len(markdown) > 200_000:
        raise ImportError_("內容超過 200,000 字元，請分批匯入。")
    source = manual_source(session)
    batch = ImportBatch(kind="markdown", label=label[:200] or "Markdown 匯入", original_url=original_url, note=note)
    session.add(batch)
    session.flush()
    drafts = []
    for index, (title, body) in enumerate(split_markdown(markdown, batch.label)):
        drafts.append(SignalDraft(
            external_id=f"manual:{batch.id}:{index}", title=title, url=original_url,
            canonical_url=None, summary=truncate(body, 4000), published_at=published_at, tags=["manual", "markdown"],
            region=region, raw={"title": title, "body": truncate(body, 4000), "batch": batch.id},
            extra={"kind": "manual", "import_batch": batch.id, "original_url": original_url},
        ))
    stats = ingest_drafts(session, source, drafts, import_batch_id=batch.id)
    batch.item_count = stats.inserted + stats.updated
    return ImportResult(batch.id, stats)


def _fetch_page(url: str) -> tuple[str, str]:
    """GET with manual redirects (each hop re-validated against SSRF rules) and a size cap."""
    settings = get_settings()
    headers = {"User-Agent": settings.user_agent, "Accept": "text/html,text/plain;q=0.9"}
    with httpx.Client(timeout=15, headers=headers, follow_redirects=False) as client:
        current = url
        for _ in range(4):
            check_url_allowed(current)
            if not robots_allows(current, client):
                raise UrlRejected("此網址的 robots.txt 不允許自動擷取，請改為手動貼上內容。")
            with client.stream("GET", current) as resp:
                if resp.status_code in {301, 302, 303, 307, 308} and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"])
                    continue
                if resp.status_code >= 400:
                    raise ImportError_(f"網站回應 HTTP {resp.status_code}。")
                content_type = resp.headers.get("content-type", "")
                if not any(t in content_type for t in ("text/html", "text/plain", "application/xhtml")):
                    raise ImportError_(f"不支援的內容類型：{content_type or '未知'}。")
                chunks, size = [], 0
                for chunk in resp.iter_bytes():
                    size += len(chunk)
                    if size > MAX_URL_BYTES:
                        raise ImportError_("頁面超過 2 MB。")
                    chunks.append(chunk)
                encoding = resp.encoding or "utf-8"
                return current, b"".join(chunks).decode(encoding, errors="replace")
        raise ImportError_("重新導向次數過多。")


def extract_page(html_text: str) -> dict[str, Any]:
    soup = BeautifulSoup(html_text, "html.parser")

    def meta(*names: str) -> str | None:
        for name in names:
            tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return normalize_whitespace(str(tag["content"]))
        return None

    title = meta("og:title", "twitter:title") or (normalize_whitespace(soup.title.get_text()) if soup.title else "")
    description = meta("og:description", "description", "twitter:description") or ""
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()
    container = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [normalize_whitespace(p.get_text(" ")) for p in container.find_all(["h1", "h2", "h3", "p", "li"])]
    body = "\n".join(p for p in paragraphs if len(p) > 30)
    published = meta("article:published_time", "og:published_time", "datePublished")
    return {"title": title, "description": description, "body": body, "published": published}


def import_url(session: Session, url: str, note: str | None = None, region: str = "global") -> ImportResult:
    final_url, html_text = _fetch_page(check_url_allowed(url))
    page = extract_page(html_text)
    if not page["title"] and not page["body"]:
        raise ImportError_("無法從頁面擷取標題或內容。")
    source = manual_source(session)
    batch = ImportBatch(kind="url", label=truncate(page["title"] or final_url, 200), original_url=final_url, note=note)
    session.add(batch)
    session.flush()
    published_at = None
    if page["published"]:
        try:
            published_at = datetime.fromisoformat(page["published"].replace("Z", "+00:00"))
        except ValueError:
            published_at = None
    canonical = canonicalize_url(final_url)
    digest = hashlib.sha1((canonical or final_url).encode("utf-8")).hexdigest()[:16]  # noqa: S324 - identifier only
    summary = truncate("\n".join(x for x in (page["description"], page["body"]) if x), 4000)
    draft = SignalDraft(
        external_id=f"url:{digest}", title=truncate(page["title"] or final_url, 300), url=final_url,
        canonical_url=canonical, summary=summary, published_at=published_at, tags=["manual", "url"], region=region,
        raw={"url": final_url, "title": page["title"], "description": page["description"],
             "excerpt": truncate(page["body"], 4000)},
        extra={"kind": "manual", "import_batch": batch.id, "original_url": final_url},
    )
    stats = ingest_drafts(session, source, [draft], import_batch_id=batch.id)
    batch.item_count = 1
    return ImportResult(batch.id, stats)


STARTUP_FIELDS = ["name", "website", "one_liner", "description", "batch", "industries", "technologies", "region",
                  "country", "founded_year", "business_model", "status", "funding_stage", "funding_amount_usd",
                  "funding_date", "source_url"]


def _split_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in re.split(r"[;,、|]", str(value or "")) if v.strip()]


def parse_startups(content: str, fmt: str) -> list[dict[str, Any]]:
    if fmt == "json":
        data = json.loads(content)
        if isinstance(data, dict):
            data = data.get("startups") or data.get("companies") or []
        if not isinstance(data, list):
            raise ImportError_("JSON 必須是陣列，或含有 startups 陣列的物件。")
        return [row for row in data if isinstance(row, dict)]
    reader = csv.DictReader(io.StringIO(content.lstrip("﻿")))
    return [dict(row) for row in reader]


def import_startups(session: Session, content: str, fmt: str, label: str, original_url: str | None = None,
                    note: str | None = None) -> ImportResult:
    rows = parse_startups(content, fmt)
    if not rows:
        raise ImportError_("沒有可匯入的資料列。")
    if len(rows) > 5000:
        raise ImportError_("一次最多匯入 5,000 筆。")
    source = manual_source(session)
    batch = ImportBatch(kind="startups", label=label[:200] or "新創名單匯入", original_url=original_url, note=note)
    session.add(batch)
    session.flush()
    drafts, errors = [], []
    for index, row in enumerate(rows, start=1):
        name = normalize_whitespace(str(row.get("name") or ""))
        if not name:
            errors.append(f"第 {index} 列缺少 name")
            continue
        normalized = normalize_name(name)
        startup = session.scalars(select(Startup).where(Startup.normalized_name == normalized)).first()
        if startup is None:
            startup = Startup(name=name[:300], normalized_name=normalized, source="manual")
            session.add(startup)
        year = str(row.get("founded_year") or "").strip()
        amount = str(row.get("funding_amount_usd") or "").replace(",", "").strip()
        startup.website = row.get("website") or startup.website
        startup.one_liner = row.get("one_liner") or startup.one_liner
        startup.description = row.get("description") or startup.description
        startup.batch = (row.get("batch") or startup.batch or None)
        startup.industries = _split_list(row.get("industries")) or startup.industries
        startup.technologies = _split_list(row.get("technologies")) or startup.technologies
        startup.region = row.get("region") or startup.region
        startup.country = row.get("country") or startup.country
        startup.founded_year = int(year) if year.isdigit() else startup.founded_year
        startup.business_model = row.get("business_model") or startup.business_model
        startup.status = row.get("status") or startup.status
        if row.get("funding_stage") or amount:
            startup.funding = {"stage": row.get("funding_stage") or None,
                               "amount_usd": float(amount) if amount.replace(".", "", 1).isdigit() else None,
                               "date": row.get("funding_date") or None, "source_url": row.get("source_url") or None}
        startup.source_url = row.get("source_url") or original_url or startup.source_url
        startup.import_batch_id = batch.id
        startup.updated_at = datetime.now(UTC)
        text = " ".join(x for x in (startup.one_liner, startup.description) if x)
        drafts.append(SignalDraft(
            external_id=f"startup:{normalized}", title=f"{name}: {startup.one_liner}" if startup.one_liner else name,
            url=startup.website or startup.source_url, canonical_url=None, summary=truncate(text, 2000),
            type_hint=None, tags=["manual", "startup", *([startup.batch] if startup.batch else [])],
            region="taiwan" if (startup.region or "").lower() in {"taiwan", "台灣", "臺灣", "tw"} else "global",
            raw={k: row.get(k) for k in STARTUP_FIELDS if row.get(k) not in (None, "")},
            extra={"kind": "startup", "import_batch": batch.id, "startup_name": name},
        ))
    session.flush()
    stats = ingest_drafts(session, source, drafts, import_batch_id=batch.id)
    batch.item_count = len(drafts)
    return ImportResult(batch.id, stats, errors)
