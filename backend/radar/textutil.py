"""Text helpers shared by adapters and the pipeline."""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

_WS = re.compile(r"\s+")
_CJK = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？])\s+|(?<=[。！？])|\n{2,}")
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "ref_url",
    "source",
    "igshid",
    "si",
}


def html_to_text(value: str | None) -> str:
    if not value:
        return ""
    if "<" not in value and "&" not in value:
        return normalize_whitespace(value)
    soup = BeautifulSoup(value, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    for br in soup.find_all(["br", "p", "li", "pre"]):
        br.insert_before("\n")
    text = soup.get_text(" ")
    text = html.unescape(text)
    lines = [normalize_whitespace(line) for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def normalize_whitespace(value: str) -> str:
    return _WS.sub(" ", value or "").strip()


def strip_control_chars(value: str) -> str:
    return "".join(ch for ch in value if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


def truncate(value: str, limit: int) -> str:
    value = value or ""
    if len(value) <= limit:
        return value
    cut = value[: limit - 1]
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut.rstrip() + "…"


def cjk_ratio(value: str) -> float:
    if not value:
        return 0.0
    letters = [ch for ch in value if not ch.isspace()]
    if not letters:
        return 0.0
    return len(_CJK.findall(value)) / len(letters)


def detect_language(value: str, default: str | None = None) -> str:
    if cjk_ratio(value) >= 0.15:
        return default if default and default.startswith("zh") else "zh"
    return "en"


def fingerprint_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").lower()
    value = _PUNCT.sub(" ", value)
    return normalize_whitespace(value)


def content_hash(title: str, summary: str) -> str:
    basis = fingerprint_text(title) + "\n" + fingerprint_text(summary)[:600]
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def canonicalize_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return None
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    query_items = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(sorted(query_items))
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    return urlunsplit(("https", host + port, path, query, ""))


def split_sentences(value: str) -> list[str]:
    parts = [normalize_whitespace(p) for p in _SENTENCE_SPLIT.split(value or "")]
    return [p for p in parts if p]


def first_sentence(value: str, limit: int = 140) -> str:
    sentences = split_sentences(value)
    return truncate(sentences[0] if sentences else normalize_whitespace(value), limit)


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").strip().lower()
    value = re.sub(r"[\s_]+", " ", value)
    return value[:300]
