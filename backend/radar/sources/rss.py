"""Generic RSS/Atom adapter. Stores only title, link, feed-provided excerpt and metadata (no full text)."""

from __future__ import annotations

import calendar
import hashlib
from datetime import UTC, datetime
from typing import Any

import feedparser

from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import SourceError, SourceHttp
from radar.textutil import canonicalize_url, html_to_text, truncate


class RssAdapter(SourceAdapter):
    min_interval_s = 2.0

    def __init__(self, key: str):
        self.key = key

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        feed_url = (config or {}).get("feed_url")
        if not feed_url:
            raise SourceError(f"{self.key}: feed_url is not configured")
        text = http.get_text(feed_url)
        feed = feedparser.parse(text)
        if feed.bozo and not feed.entries:
            raise SourceError(f"{self.key}: could not parse feed ({feed.bozo_exception})")
        region = config.get("region", "global")
        language = config.get("language")
        limit = int(config.get("max_items", 40))
        drafts = [d for d in (self._from_entry(e, region, language) for e in feed.entries[:limit]) if d]
        return FetchResult(drafts=drafts, cursor={"last_sync": now.isoformat()})

    def _from_entry(self, entry: Any, region: str, language: str | None) -> SignalDraft | None:
        link = entry.get("link")
        title = (entry.get("title") or "").strip()
        if not link or not title:
            return None
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        published_at = datetime.fromtimestamp(calendar.timegm(published), tz=UTC) if published else None
        excerpt = truncate(html_to_text(entry.get("summary", "")), 400)
        digest = hashlib.sha1(link.encode("utf-8")).hexdigest()[:16]  # noqa: S324 - identifier only
        return SignalDraft(
            external_id=f"{self.key}:{digest}",
            title=title,
            url=link,
            canonical_url=canonicalize_url(link),
            summary=excerpt,
            author=entry.get("author"),
            published_at=published_at,
            tags=["news", *[t.get("term") for t in entry.get("tags", []) if t.get("term")][:6]],
            raw={"link": link, "title": title, "published": entry.get("published"), "summary": excerpt},
            extra={"kind": "news"},
            region=region,
            language=language,
        )
