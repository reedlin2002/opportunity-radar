"""Hacker News: official Firebase API (lists) + Algolia HN Search API (pain phrases, Launch HN).

Docs: https://github.com/HackerNews/API and https://hn.algolia.com/api
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import SourceError, SourceHttp
from radar.textutil import canonicalize_url, first_sentence, html_to_text, split_sentences, truncate

FIREBASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_URL = "https://news.ycombinator.com/item?id={id}"

DEFAULT_CONFIG: dict[str, Any] = {
    "lists": ["askstories", "showstories"],
    "list_limit": 30,
    "pain_queries": [
        "is there a tool",
        "is there an app",
        "I wish there was",
        "looking for a tool",
        "frustrated with",
        "alternative to",
        "how do you manage",
        "would pay for",
        "too expensive",
        "why is there no",
    ],
    "query_hits": 25,
    "launch_hits": 30,
    "backfill_days": 45,
}

LAUNCH_RE = re.compile(
    r"^Launch HN:\s*(?P<name>.+?)\s*\((?:YC\s+)?(?P<batch>[A-Z]\d{2}|[A-Z][a-z]+ \d{4})\)\s*[–—:-]+\s*(?P<tagline>.+)$"
)
SHOW_RE = re.compile(r"^Show HN:\s*(?P<name>.+?)\s*[–—:]\s*(?P<tagline>.+)$")


def comment_title(body: str, matched_query: str | None) -> str:
    """A readable title for a comment: the sentence that matched the search phrase, else the first
    substantial sentence. Short replies like "Sure." make useless titles."""
    sentences = [s for s in split_sentences(body) if not s.startswith(">")]
    if matched_query:
        needle = matched_query.lower()
        for sentence in sentences:
            if needle in sentence.lower():
                return truncate(sentence, 180)
    for sentence in sentences:
        if len(sentence) >= 30:
            return truncate(sentence, 180)
    return first_sentence(body, 160)


def parse_launch_title(title: str) -> dict[str, str] | None:
    match = LAUNCH_RE.match(title.strip())
    if not match:
        return None
    return {k: v.strip() for k, v in match.groupdict().items()}


def parse_show_title(title: str) -> dict[str, str] | None:
    match = SHOW_RE.match(title.strip())
    if not match:
        return None
    name = match.group("name").strip()
    if len(name) > 60:  # "Show HN: I built a thing that ..." has no product name
        return None
    return {"name": name, "tagline": match.group("tagline").strip()}


class HackerNewsAdapter(SourceAdapter):
    key = "hackernews"
    min_interval_s = 0.25

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        backfill_floor = int((now - timedelta(days=int(cfg["backfill_days"]))).timestamp())
        since = max(int(cursor.get("last_created_i", 0)) - 3600, backfill_floor)
        drafts: dict[str, SignalDraft] = {}
        notes: list[str] = []
        newest = since

        # 1) Official lists (Ask HN, Show HN): rank-ordered ids, then item details.
        for list_name in cfg["lists"]:
            try:
                ids = http.get_json(f"{FIREBASE}/{list_name}.json") or []
            except SourceError as exc:
                notes.append(f"{list_name}: {exc}")
                continue
            for item_id in ids[: int(cfg["list_limit"])]:
                item = http.get_json(f"{FIREBASE}/item/{item_id}.json")
                if not item or item.get("deleted") or item.get("dead"):
                    continue
                if int(item.get("time", 0)) < backfill_floor:
                    continue
                draft = self._from_firebase(item, list_name)
                if draft:
                    drafts[draft.external_id] = draft
                    newest = max(newest, int(item.get("time", 0)))

        # 2) Algolia: pain phrases across stories and comments since the cursor.
        for phrase in cfg["pain_queries"]:
            hits = self._algolia(http, f'"{phrase}"', "(story,comment)", since, int(cfg["query_hits"]))
            for hit in hits:
                draft = self._from_algolia(hit, matched_query=phrase)
                if draft and draft.external_id not in drafts:
                    drafts[draft.external_id] = draft
                    newest = max(newest, int(hit.get("created_at_i", 0)))

        # 3) Launch HN posts: YC companies announcing themselves through HN's own API.
        for hit in self._algolia(http, '"Launch HN"', "story", since, int(cfg["launch_hits"])):
            if not str(hit.get("title", "")).startswith("Launch HN"):
                continue
            draft = self._from_algolia(hit, matched_query="Launch HN")
            if draft:
                drafts[draft.external_id] = draft
                newest = max(newest, int(hit.get("created_at_i", 0)))

        return FetchResult(drafts=list(drafts.values()), cursor={"last_created_i": newest}, notes=notes)

    # -- helpers -------------------------------------------------------------------------------------------

    @staticmethod
    def _algolia(http: SourceHttp, query: str, tags: str, since: int, hits: int) -> list[dict[str, Any]]:
        data = http.get_json(
            ALGOLIA,
            params={"query": query, "tags": tags, "numericFilters": f"created_at_i>{since}", "hitsPerPage": hits},
        )
        return list(data.get("hits", [])) if isinstance(data, dict) else []

    def _from_firebase(self, item: dict[str, Any], list_name: str) -> SignalDraft | None:
        title = (item.get("title") or "").strip()
        if not title:
            return None
        text = html_to_text(item.get("text"))
        item_url = ITEM_URL.format(id=item["id"])
        link = item.get("url")
        tags = ["ask_hn" if list_name == "askstories" else "show_hn" if list_name == "showstories" else "story"]
        extra = self._title_facts(title)
        if link:
            extra["link_url"] = link
        return SignalDraft(
            external_id=f"hn:{item['id']}",
            title=title,
            url=item_url,
            canonical_url=canonicalize_url(link) or canonicalize_url(item_url),
            summary=truncate(text, 2000),
            author=item.get("by"),
            published_at=datetime.fromtimestamp(int(item.get("time", 0)), tz=UTC),
            metrics={"points": int(item.get("score") or 0), "comments": int(item.get("descendants") or 0)},
            tags=tags,
            raw={k: item.get(k) for k in ("id", "by", "time", "title", "url", "score", "descendants", "type")}
            | {"text": truncate(text, 2000)},
            extra=extra,
            language=None,
            region="global",
        )

    def _from_algolia(self, hit: dict[str, Any], matched_query: str) -> SignalDraft | None:
        tags = hit.get("_tags") or []
        object_id = hit.get("objectID")
        if not object_id:
            return None
        created = datetime.fromtimestamp(int(hit.get("created_at_i", 0)), tz=UTC)
        item_url = ITEM_URL.format(id=object_id)
        if "comment" in tags:
            body = html_to_text(hit.get("comment_text"))
            if len(body) < 40:
                return None
            story_title = hit.get("story_title") or ""
            return SignalDraft(
                external_id=f"hn:{object_id}",
                title=comment_title(body, matched_query),
                url=item_url,
                canonical_url=canonicalize_url(item_url),
                summary=truncate(body, 2000),
                author=hit.get("author"),
                published_at=created,
                metrics={"points": int(hit.get("points") or 0), "comments": 0},
                tags=["comment"],
                raw={
                    "objectID": object_id,
                    "author": hit.get("author"),
                    "created_at_i": hit.get("created_at_i"),
                    "story_id": hit.get("story_id"),
                    "story_title": story_title,
                    "comment_text": truncate(body, 2000),
                },
                extra={"story_title": story_title, "story_id": hit.get("story_id"), "matched_query": matched_query},
                region="global",
            )
        title = (hit.get("title") or "").strip()
        if not title:
            return None
        text = html_to_text(hit.get("story_text"))
        link = hit.get("url")
        extra = self._title_facts(title) | {"matched_query": matched_query}
        if link:
            extra["link_url"] = link
        kind = "ask_hn" if "ask_hn" in tags else "show_hn" if "show_hn" in tags else "story"
        return SignalDraft(
            external_id=f"hn:{object_id}",
            title=title,
            url=item_url,
            canonical_url=canonicalize_url(link) or canonicalize_url(item_url),
            summary=truncate(text, 2000),
            author=hit.get("author"),
            published_at=created,
            metrics={"points": int(hit.get("points") or 0), "comments": int(hit.get("num_comments") or 0)},
            tags=[kind],
            raw={
                "objectID": object_id,
                "author": hit.get("author"),
                "created_at_i": hit.get("created_at_i"),
                "title": title,
                "url": link,
                "points": hit.get("points"),
                "num_comments": hit.get("num_comments"),
                "story_text": truncate(text, 2000),
            },
            extra=extra,
            region="global",
        )

    @staticmethod
    def _title_facts(title: str) -> dict[str, Any]:
        launch = parse_launch_title(title)
        if launch:
            return {"launch": launch}
        show = parse_show_title(title)
        if show:
            return {"show": show}
        return {}
