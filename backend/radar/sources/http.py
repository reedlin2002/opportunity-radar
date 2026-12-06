"""Outbound HTTP for source adapters.

One `SourceHttp` per collection run. It enforces a polite per-source request interval, retries transient
failures with exponential backoff, turns rate-limit responses into `RateLimited` (so the job queue can
reschedule at the time the source asked for), and counts requests for API-usage monitoring.

Test seam: with `RADAR_SOURCE_FIXTURES_DIR` set, responses are read from recorded files instead of the
network (see `fixture_key`). `RADAR_SOURCE_RECORD_DIR` records live responses into that format.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from radar.config import get_settings

log = logging.getLogger(__name__)


class SourceError(Exception):
    """A source failed in a way that retrying right now will not fix."""


class RateLimited(SourceError):
    def __init__(self, message: str, retry_at: datetime):
        super().__init__(message)
        self.retry_at = retry_at


@dataclass
class UsageCounter:
    requests: int = 0
    errors: int = 0
    rate_limited: int = 0
    last_remaining: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "requests": self.requests,
            "errors": self.errors,
            "rate_limited": self.rate_limited,
            "last_remaining": self.last_remaining,
        }


def fixture_key(method: str, url: str, params: dict[str, Any] | None) -> str:
    query = urlencode(sorted((k, str(v)) for k, v in (params or {}).items()))
    raw = f"{method.upper()} {url}?{query}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]  # noqa: S324 - file naming, not security


def fixture_context(source_key: str) -> tuple[dict[str, Any], datetime] | None:
    """In fixture mode, the recorded config and clock for a source (so replayed requests match recordings)."""
    directory = get_settings().source_fixtures_dir
    if not directory:
        return None
    path = Path(directory) / "configs.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    config = data.get("sources", {}).get(source_key)
    if config is None:
        return None
    return config, datetime.fromisoformat(data["now"]).astimezone(UTC)


def fixture_folder(source_key: str) -> str:
    return source_key.replace(":", "_")  # ':' is not allowed in Windows paths


@dataclass
class SourceHttp:
    source_key: str
    min_interval_s: float = 1.0
    timeout_s: float = 20.0
    max_retries: int = 2
    headers: dict[str, str] = field(default_factory=dict)
    usage: UsageCounter = field(default_factory=UsageCounter)
    _last_request_at: float = 0.0
    _client: httpx.Client | None = None

    def __post_init__(self) -> None:
        settings = get_settings()
        self.fixtures_dir = Path(settings.source_fixtures_dir) if settings.source_fixtures_dir else None
        record = os.environ.get("RADAR_SOURCE_RECORD_DIR")
        self.record_dir = Path(record) if record else None
        base_headers = {"User-Agent": settings.user_agent, "Accept-Encoding": "gzip"}
        base_headers.update(self.headers)
        self.headers = base_headers

    # -- public API ----------------------------------------------------------------------------------------

    def get_json(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
        text, _status, _hdrs = self._request("GET", url, params, headers)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise SourceError(f"{self.source_key}: invalid JSON from {url}") from exc

    def get_text(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> str:
        text, _status, _hdrs = self._request("GET", url, params, headers)
        return text

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    # -- internals ----------------------------------------------------------------------------------------

    def _client_instance(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout_s, follow_redirects=True, headers=self.headers)
        return self._client

    def _throttle(self) -> None:
        wait = self.min_interval_s - (time.monotonic() - self._last_request_at)
        if wait > 0:
            time.sleep(wait)
        self._last_request_at = time.monotonic()

    def _request(
        self, method: str, url: str, params: dict[str, Any] | None, headers: dict[str, str] | None
    ) -> tuple[str, int, dict[str, str]]:
        if self.fixtures_dir is not None:
            return self._from_fixture(method, url, params)

        attempt = 0
        while True:
            attempt += 1
            self._throttle()
            self.usage.requests += 1
            try:
                resp = self._client_instance().request(method, url, params=params, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                self.usage.errors += 1
                if attempt > self.max_retries:
                    raise SourceError(f"{self.source_key}: network error for {url}: {exc}") from exc
                self._backoff(attempt)
                continue

            remaining = resp.headers.get("x-ratelimit-remaining")
            if remaining is not None and remaining.isdigit():
                self.usage.last_remaining = int(remaining)

            if self._is_rate_limited(resp):
                self.usage.rate_limited += 1
                retry_at = self._retry_at(resp)
                raise RateLimited(f"{self.source_key}: rate limited until {retry_at.isoformat()}", retry_at)

            if resp.status_code >= 500:
                self.usage.errors += 1
                if attempt > self.max_retries:
                    raise SourceError(f"{self.source_key}: HTTP {resp.status_code} from {url}")
                self._backoff(attempt)
                continue

            if resp.status_code >= 400:
                self.usage.errors += 1
                raise SourceError(f"{self.source_key}: HTTP {resp.status_code} from {url}: {resp.text[:200]}")

            if self.record_dir is not None:
                self._record(method, url, params, resp)
            return resp.text, resp.status_code, dict(resp.headers)

    @staticmethod
    def _backoff(attempt: int) -> None:
        delay = min(2 ** (attempt - 1), 8) * (0.8 + random.random() * 0.4)
        time.sleep(delay)

    @staticmethod
    def _is_rate_limited(resp: httpx.Response) -> bool:
        if resp.status_code == 429:
            return True
        # GitHub signals primary and secondary limits with 403 plus rate-limit headers.
        return resp.status_code == 403 and (
            resp.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in resp.headers
        )

    @staticmethod
    def _retry_at(resp: httpx.Response) -> datetime:
        now = datetime.now(UTC)
        retry_after = resp.headers.get("retry-after")
        if retry_after and retry_after.isdigit():
            return now + timedelta(seconds=int(retry_after) + 1)
        reset = resp.headers.get("x-ratelimit-reset")
        if reset and reset.isdigit():
            return datetime.fromtimestamp(int(reset) + 1, tz=UTC)
        return now + timedelta(minutes=5)

    def _from_fixture(self, method: str, url: str, params: dict[str, Any] | None) -> tuple[str, int, dict[str, str]]:
        assert self.fixtures_dir is not None
        self.usage.requests += 1
        path = self.fixtures_dir / fixture_folder(self.source_key) / f"{fixture_key(method, url, params)}.json"
        if not path.exists():
            self.usage.errors += 1
            raise SourceError(f"{self.source_key}: no recorded fixture for {method} {url} {params}")
        record = json.loads(path.read_text(encoding="utf-8"))
        status = int(record.get("status", 200))
        if status >= 400:
            self.usage.errors += 1
            raise SourceError(f"{self.source_key}: recorded HTTP {status} from {url}")
        return record["body"], status, record.get("headers", {})

    def _record(self, method: str, url: str, params: dict[str, Any] | None, resp: httpx.Response) -> None:
        assert self.record_dir is not None
        folder = self.record_dir / fixture_folder(self.source_key)
        folder.mkdir(parents=True, exist_ok=True)
        record = {
            "request": {"method": method, "url": url, "params": params or {}},
            "recorded_at": datetime.now(UTC).isoformat(),
            "status": resp.status_code,
            "headers": {k: v for k, v in resp.headers.items() if k.lower() in {"content-type"}},
            "body": resp.text,
        }
        (folder / f"{fixture_key(method, url, params)}.json").write_text(
            json.dumps(record, ensure_ascii=False), encoding="utf-8"
        )
