from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from radar.sources.http import SourceHttp


@dataclass
class SignalDraft:
    """A normalised observation produced by an adapter. `raw` keeps the trimmed original payload."""

    external_id: str
    title: str
    url: str | None
    summary: str = ""
    author: str | None = None
    published_at: datetime | None = None
    type_hint: str | None = None
    language: str | None = None
    region: str | None = None
    canonical_url: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class FetchResult:
    drafts: list[SignalDraft]
    cursor: dict[str, Any]
    notes: list[str] = field(default_factory=list)


class SourceAdapter(ABC):
    key: str = ""
    min_interval_s: float = 1.0

    def make_http(self, config: dict[str, Any]) -> SourceHttp:
        return SourceHttp(source_key=self.key, min_interval_s=self.min_interval_s)

    @abstractmethod
    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        """Return new or updated drafts since `cursor`. Must not write to the database."""
