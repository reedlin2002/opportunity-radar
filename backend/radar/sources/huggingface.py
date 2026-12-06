"""Hugging Face Hub API: trending models. Docs: https://huggingface.co/docs/hub/api"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from radar.config import get_settings
from radar.sources.base import FetchResult, SignalDraft, SourceAdapter
from radar.sources.http import SourceHttp
from radar.textutil import canonicalize_url

API = "https://huggingface.co/api/models"
DEFAULT_CONFIG: dict[str, Any] = {"sort": "trendingScore", "limit": 40}

_PARAMS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([bBmM])(?![a-zA-Z])")
_ACTIVE = re.compile(r"-A(\d+(?:\.\d+)?)[bB]\b")


def estimate_parameters(model_id: str) -> dict[str, Any]:
    """Parameter count parsed from the model name, e.g. 'Qwen3-4B' -> 4.0. Returns {} when absent."""
    name = model_id.split("/")[-1]
    active = _ACTIVE.search(name)
    cleaned = _ACTIVE.sub("", name)
    match = _PARAMS.search(cleaned)
    if not match:
        return {}
    value = float(match.group(1))
    params_b = value / 1000 if match.group(2).lower() == "m" else value
    result: dict[str, Any] = {"params_b": round(params_b, 3), "basis": "依模型名稱中的參數量估算"}
    if active:
        result["active_params_b"] = float(active.group(1))
    # Rough weight memory: fp16 = 2 bytes/param, 4-bit quantised ~0.55 bytes/param. Excludes KV cache.
    result["fp16_gb"] = round(params_b * 2, 1)
    result["int4_gb"] = round(params_b * 0.55, 1)
    return result


class HuggingFaceAdapter(SourceAdapter):
    key = "huggingface"
    min_interval_s = 1.0

    def make_http(self, config: dict[str, Any]) -> SourceHttp:
        token = get_settings().hf_token
        headers = {"Authorization": f"Bearer {token.get_secret_value()}"} if token else {}
        return SourceHttp(source_key=self.key, min_interval_s=self.min_interval_s, headers=headers)

    def fetch(self, http: SourceHttp, cursor: dict[str, Any], config: dict[str, Any], now: datetime) -> FetchResult:
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        models = http.get_json(API, params={"sort": cfg["sort"], "limit": int(cfg["limit"])}) or []
        drafts = [d for d in (self._from_model(m) for m in models) if d]
        return FetchResult(drafts=drafts, cursor={"last_sync": now.isoformat()})

    @staticmethod
    def _from_model(model: dict[str, Any]) -> SignalDraft | None:
        model_id = model.get("id") or model.get("modelId")
        if not model_id:
            return None
        tags: list[str] = list(model.get("tags") or [])
        license_id = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), None)
        task = model.get("pipeline_tag")
        library = model.get("library_name")
        hardware = estimate_parameters(model_id)
        parts = ["Hugging Face 模型"]
        if task:
            parts.append(f"任務：{task}")
        if library:
            parts.append(f"框架：{library}")
        if license_id:
            parts.append(f"授權：{license_id}")
        if hardware.get("params_b"):
            parts.append(f"參數量約 {hardware['params_b']}B")
        created = model.get("createdAt")
        url = f"https://huggingface.co/{model_id}"
        return SignalDraft(
            external_id=f"hf:model:{model_id}",
            title=model_id,
            url=url,
            canonical_url=canonicalize_url(url),
            summary="，".join(parts) + "。",
            author=model_id.split("/")[0] if "/" in model_id else None,
            published_at=datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
            type_hint="technology_release",
            metrics={
                "likes": int(model.get("likes") or 0),
                "downloads": int(model.get("downloads") or 0),
                "trending": int(model.get("trendingScore") or 0),
            },
            tags=["model", *[t for t in tags if not t.startswith(("region:", "endpoints_"))][:12]],
            raw={k: model.get(k) for k in ("id", "likes", "downloads", "trendingScore", "pipeline_tag",
                                            "library_name", "tags", "createdAt")},
            extra={"kind": "model", "license": license_id, "task": task, "library": library, "hardware": hardware},
            region="global",
        )
