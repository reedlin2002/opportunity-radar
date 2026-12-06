"""arXiv API (Atom). Docs: https://info.arxiv.org/help/api/  Terms: one request every 3 seconds."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime
from typing import Any

import feedparser

from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import SourceHttp
from radar.textutil import canonicalize_url, normalize_whitespace, truncate

API = "https://export.arxiv.org/api/query"
DEFAULT_CONFIG: dict[str, Any] = {
    "search_query": (
        "(cat:cs.AI OR cat:cs.CL OR cat:cs.CV OR cat:cs.LG OR cat:cs.RO) AND "
        '(abs:"on-device" OR abs:edge OR abs:agent OR abs:OCR OR abs:"small language model" '
        'OR abs:"efficient inference" OR abs:multimodal)'
    ),
    "max_results": 40,
}


class ArxivAdapter(SourceAdapter):
    key = "arxiv"
    min_interval_s = 3.1

    def make_http(self, config: dict[str, Any]) -> SourceHttp:
        return SourceHttp(source_key=self.key, min_interval_s=self.min_interval_s, timeout_s=40)

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        text = http.get_text(
            API,
            params={
                "search_query": cfg["search_query"],
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": int(cfg["max_results"]),
            },
        )
        feed = feedparser.parse(text)
        drafts = [d for d in (self._from_entry(e) for e in feed.entries) if d]
        return FetchResult(drafts=drafts, cursor={"last_sync": now.isoformat()})

    @staticmethod
    def _from_entry(entry: Any) -> SignalDraft | None:
        arxiv_url = entry.get("id", "")
        if not arxiv_url:
            return None
        arxiv_id = arxiv_url.rsplit("/abs/", 1)[-1]
        base_id = arxiv_id.split("v")[0] if "v" in arxiv_id else arxiv_id
        published = entry.get("published_parsed")
        published_at = datetime.fromtimestamp(calendar.timegm(published), tz=UTC) if published else None
        authors = [a.get("name") for a in entry.get("authors", []) if a.get("name")]
        categories = [t.get("term") for t in entry.get("tags", []) if t.get("term")]
        abstract = normalize_whitespace(entry.get("summary", ""))
        title = normalize_whitespace(entry.get("title", ""))
        abs_url = f"https://arxiv.org/abs/{base_id}"
        return SignalDraft(
            external_id=f"arxiv:{base_id}",
            title=title,
            url=abs_url,
            canonical_url=canonicalize_url(abs_url),
            summary=truncate(abstract, 2000),
            author=", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
            published_at=published_at,
            type_hint="research_paper",
            metrics={},
            tags=["paper", *categories[:6]],
            raw={"id": arxiv_id, "title": title, "authors": authors[:20], "categories": categories,
                 "published": entry.get("published"), "summary": truncate(abstract, 2000)},
            extra={"kind": "paper", "categories": categories, "license": "metadata: CC0-1.0"},
            region="global",
            language="en",
        )
