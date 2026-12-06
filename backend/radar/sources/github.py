"""GitHub REST Search API: feature-request issues (demand) and new repositories (supply/feasibility).

Docs: https://docs.github.com/en/rest/search/search
Unauthenticated search allows 10 requests/minute; with GITHUB_TOKEN 30/minute.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from radar.config import get_settings
from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import RateLimited, SourceError, SourceHttp
from radar.textutil import canonicalize_url, html_to_text, truncate

API = "https://api.github.com"

DEFAULT_CONFIG: dict[str, Any] = {
    "issue_queries": [
        'is:issue is:open label:"feature request" reactions:>=10',
        "is:issue is:open label:enhancement reactions:>=25",
    ],
    "issue_window_days": 30,
    "repo_topics": ["llm", "ai-agents", "edge-ai", "computer-vision", "ocr", "local-llm", "on-device-ai", "robotics"],
    "repo_min_stars": 30,
    "repo_created_within_days": 45,
    "per_page": 25,
}


_CHECKBOX = re.compile(r"^\s*[-*]\s*\[[ xX]\]")
_TEMPLATE_HEADINGS = ("checklist", "describe", "feature", "problem", "solution", "alternative", "additional",
                      "context", "version", "environment", "steps", "expected", "actual", "motivation", "proposal",
                      "summary", "description", "screenshots", "use case", "is your feature request")


def clean_issue_body(body: str) -> str:
    """Drop issue-template boilerplate (checklists, template headings, comments, code, quotes)."""
    body = re.sub(r"<!--.*?-->", " ", body or "", flags=re.S)
    body = re.sub(r"```.*?```", " ", body, flags=re.S)
    kept = []
    for line in body.splitlines():
        text = line.strip()
        if not text or _CHECKBOX.match(text) or text.startswith(">"):
            continue
        if text.startswith("#") and len(text) < 90 and any(k in text.lower() for k in _TEMPLATE_HEADINGS):
            continue
        kept.append(text.lstrip("#").strip())
    return "\n".join(kept)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class GitHubAdapter(SourceAdapter):
    key = "github"

    def make_http(self, config: dict[str, Any]) -> SourceHttp:
        token = get_settings().github_token
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token.get_secret_value()}"
        # Search API: 10 req/min anonymous, 30 req/min authenticated.
        return SourceHttp(source_key=self.key, min_interval_s=2.2 if token else 6.5, headers=headers)

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        drafts: dict[str, SignalDraft] = {}
        notes: list[str] = []
        floor = now - timedelta(days=int(cfg["issue_window_days"]))
        last = _parse_dt(cursor.get("last_sync")) if cursor.get("last_sync") else None
        issue_since = max(floor, (last - timedelta(hours=6)) if last else floor).date().isoformat()

        for query in cfg["issue_queries"]:
            try:
                data = http.get_json(
                    f"{API}/search/issues",
                    params={"q": f"{query} updated:>={issue_since}", "sort": "reactions", "order": "desc",
                            "per_page": int(cfg["per_page"])},
                )
            except RateLimited:
                raise
            except SourceError as exc:
                notes.append(f"issues '{query}': {exc}")
                continue
            for item in data.get("items", []):
                draft = self._from_issue(item)
                if draft:
                    drafts[draft.external_id] = draft

        created_since = (now - timedelta(days=int(cfg["repo_created_within_days"]))).date().isoformat()
        for topic in cfg["repo_topics"]:
            try:
                data = http.get_json(
                    f"{API}/search/repositories",
                    params={
                        "q": f"topic:{topic} created:>={created_since} stars:>={int(cfg['repo_min_stars'])}",
                        "sort": "stars",
                        "order": "desc",
                        "per_page": int(cfg["per_page"]),
                    },
                )
            except RateLimited:
                raise
            except SourceError as exc:
                notes.append(f"repos topic:{topic}: {exc}")
                continue
            for item in data.get("items", []):
                draft = self._from_repo(item, topic)
                if draft:
                    drafts[draft.external_id] = draft

        return FetchResult(drafts=list(drafts.values()), cursor={"last_sync": now.isoformat()}, notes=notes)

    @staticmethod
    def _from_issue(item: dict[str, Any]) -> SignalDraft | None:
        if "pull_request" in item:
            return None
        repo = "/".join(str(item.get("repository_url", "")).rsplit("/", 2)[-2:])
        body = truncate(html_to_text(clean_issue_body(item.get("body") or "")), 2000)
        reactions = item.get("reactions") or {}
        labels = [label.get("name", "") for label in item.get("labels", []) if isinstance(label, dict)]
        return SignalDraft(
            external_id=f"gh:issue:{item['id']}",
            title=item.get("title", "").strip(),
            url=item.get("html_url"),
            canonical_url=canonicalize_url(item.get("html_url")),
            summary=body,
            author=(item.get("user") or {}).get("login"),
            published_at=_parse_dt(item.get("created_at")),
            metrics={
                "reactions": int(reactions.get("total_count") or 0),
                "thumbs_up": int(reactions.get("+1") or 0),
                "comments": int(item.get("comments") or 0),
            },
            tags=["issue", *labels[:8]],
            raw={
                "id": item.get("id"),
                "number": item.get("number"),
                "repository": repo,
                "title": item.get("title"),
                "html_url": item.get("html_url"),
                "user": (item.get("user") or {}).get("login"),
                "labels": labels,
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "comments": item.get("comments"),
                "reactions": {k: reactions.get(k) for k in ("total_count", "+1")},
                "body": body,
            },
            extra={"repository": repo, "labels": labels, "kind": "issue"},
            region="global",
        )

    @staticmethod
    def _from_repo(item: dict[str, Any], topic: str) -> SignalDraft | None:
        description = (item.get("description") or "").strip()
        license_id = ((item.get("license") or {}).get("spdx_id")) or None
        if license_id == "NOASSERTION":
            license_id = None
        return SignalDraft(
            external_id=f"gh:repo:{item['id']}",
            title=f"{item.get('full_name')}: {description}" if description else str(item.get("full_name")),
            url=item.get("html_url"),
            canonical_url=canonicalize_url(item.get("html_url")),
            summary=truncate(description, 1000),
            author=(item.get("owner") or {}).get("login"),
            published_at=_parse_dt(item.get("created_at")),
            type_hint="open_source_project",
            metrics={
                "stars": int(item.get("stargazers_count") or 0),
                "forks": int(item.get("forks_count") or 0),
                "open_issues": int(item.get("open_issues_count") or 0),
            },
            tags=["repository", *(item.get("topics") or [])[:10]],
            raw={
                "id": item.get("id"),
                "full_name": item.get("full_name"),
                "html_url": item.get("html_url"),
                "description": description,
                "owner": (item.get("owner") or {}).get("login"),
                "created_at": item.get("created_at"),
                "pushed_at": item.get("pushed_at"),
                "stargazers_count": item.get("stargazers_count"),
                "forks_count": item.get("forks_count"),
                "language": item.get("language"),
                "topics": item.get("topics"),
                "license": license_id,
                "homepage": item.get("homepage"),
            },
            extra={
                "kind": "repository",
                "full_name": item.get("full_name"),
                "license": license_id,
                "language": item.get("language"),
                "search_topic": topic,
                "pushed_at": item.get("pushed_at"),
            },
            region="global",
        )
