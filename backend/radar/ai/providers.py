"""Swappable LLM providers. Each returns raw JSON text; validation happens in `radar.ai.service`.

- Claude uses the official `anthropic` SDK (structured outputs via `output_config.format`).
- OpenAI, OpenAI-compatible endpoints (vLLM, LM Studio, llama.cpp server), Gemini and Ollama use their
  documented REST APIs through httpx.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from radar.config import Settings

PROVIDERS = ("none", "ollama", "anthropic", "openai", "openai_compatible", "gemini")

# USD per 1M tokens. Claude prices from Anthropic's published table (cached 2026-11-03). Other providers'
# prices change often; users enter them in Settings (ai_price_overrides). Local models cost 0.
DEFAULT_PRICES: dict[str, dict[str, float]] = {
    "claude-opus-5-5": {"input": 4.0, "output": 20.0},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-fable-5-2": {"input": 8.0, "output": 40.0},
}
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "ollama": "qwen3:4b", "openai": "", "openai_compatible": "",
                  "gemini": ""}
CLAUDE_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"]
# Models that accept server-side refusal fallbacks (`fallbacks: "default"`).
_CLAUDE_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    latency_ms: int


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class LLMRefusal(LLMError):
    pass


class LLMProvider(ABC):
    name: str = ""

    def __init__(self, model: str):
        self.model = model

    @abstractmethod
    def complete_json(self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> LLMResponse:
        ...

    def price(self, overrides: dict[str, Any]) -> dict[str, float] | None:
        if self.name == "ollama":
            return {"input": 0.0, "output": 0.0}
        price = overrides.get(self.model) or DEFAULT_PRICES.get(self.model)
        return price if price else None


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, api_key: str):
        super().__init__(model)
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=180.0, max_retries=2)

    def complete_json(self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> LLMResponse:
        a = self._anthropic
        started = time.monotonic()
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max(max_tokens, 16000),
            "system": system,
            "messages": [{"role": "user", "content": user}],
            # Extraction and labelling are routine work: low effort keeps thinking (and cost) small.
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        }
        try:
            if self.model in _CLAUDE_FALLBACK_MODELS:
                response = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                response = self.client.messages.create(**kwargs)
        except a.RateLimitError as exc:
            raise LLMError(f"Claude rate limited: {exc}", retryable=True) from exc
        except a.APIStatusError as exc:
            raise LLMError(f"Claude API error {exc.status_code}: {exc.message}", retryable=exc.status_code >= 500) from exc
        except a.APIConnectionError as exc:
            raise LLMError(f"Claude connection error: {exc}", retryable=True) from exc
        if response.stop_reason == "refusal":
            raise LLMRefusal("Claude declined the request")
        text = next((block.text for block in response.content if block.type == "text"), "")
        usage = response.usage
        return LLMResponse(
            text=text,
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            model=str(response.model),
            latency_ms=int((time.monotonic() - started) * 1000),
        )


class OpenAIChatProvider(LLMProvider):
    """OpenAI Chat Completions with JSON-schema response format; also any OpenAI-compatible server."""

    def __init__(self, model: str, base_url: str, api_key: str | None, name: str = "openai"):
        super().__init__(model)
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def complete_json(self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> LLMResponse:
        started = time.monotonic()
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "radar_output", "schema": schema,
                                                                       "strict": True}},
        }
        body["max_completion_tokens" if self.name == "openai" else "max_tokens"] = max_tokens
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = _post_json(f"{self.base_url}/chat/completions", body, headers, self.name)
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        if message.get("refusal"):
            raise LLMRefusal(f"{self.name} refused: {message['refusal']}")
        usage = data.get("usage") or {}
        return LLMResponse(
            text=message.get("content") or "",
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            model=str(data.get("model") or self.model),
            latency_ms=int((time.monotonic() - started) * 1000),
        )


class GeminiProvider(LLMProvider):
    name = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, model: str, api_key: str):
        super().__init__(model)
        self.api_key = api_key

    def complete_json(self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> LLMResponse:
        started = time.monotonic()
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema,
                                 "maxOutputTokens": max_tokens},
        }
        url = f"{self.BASE}/{self.model}:generateContent"
        headers = {"x-goog-api-key": self.api_key}
        try:
            data = _post_json(url, body, headers, self.name)
        except LLMError as exc:
            if "responseJsonSchema" not in str(exc):
                raise
            # Older API versions: fall back to JSON mode; the schema is enforced by validation afterwards.
            body["generationConfig"].pop("responseJsonSchema")
            body["contents"][0]["parts"][0]["text"] = user + "\n\nJSON schema:\n" + str(schema)
            data = _post_json(url, body, headers, self.name)
        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMRefusal(f"Gemini returned no candidates: {data.get('promptFeedback')}")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            text="".join(p.get("text", "") for p in parts),
            input_tokens=int(usage.get("promptTokenCount") or 0),
            output_tokens=int(usage.get("candidatesTokenCount") or 0),
            model=self.model,
            latency_ms=int((time.monotonic() - started) * 1000),
        )


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, model: str, base_url: str):
        super().__init__(model)
        self.base_url = base_url.rstrip("/")

    def complete_json(self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> LLMResponse:
        started = time.monotonic()
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": schema,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": max_tokens},
        }
        data = _post_json(f"{self.base_url}/api/chat", body, {}, self.name, timeout=300)
        return LLMResponse(
            text=(data.get("message") or {}).get("content", ""),
            input_tokens=int(data.get("prompt_eval_count") or 0),
            output_tokens=int(data.get("eval_count") or 0),
            model=str(data.get("model") or self.model),
            latency_ms=int((time.monotonic() - started) * 1000),
        )


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str], name: str, timeout: float = 120) -> dict[str, Any]:
    try:
        resp = httpx.post(url, json=body, headers=headers, timeout=timeout)
    except httpx.HTTPError as exc:
        raise LLMError(f"{name} connection error: {exc}", retryable=True) from exc
    if resp.status_code == 429:
        raise LLMError(f"{name} rate limited", retryable=True)
    if resp.status_code >= 400:
        raise LLMError(f"{name} HTTP {resp.status_code}: {resp.text[:300]}", retryable=resp.status_code >= 500)
    try:
        return resp.json()
    except ValueError as exc:
        raise LLMError(f"{name} returned non-JSON response") from exc


def build_provider(provider: str, model: str, base_url: str, settings: Settings) -> LLMProvider | None:
    """Return a configured provider, or None when the provider is 'none' or lacks credentials."""
    model = model or DEFAULT_MODELS.get(provider, "")
    if provider == "none" or not model:
        return None
    if provider == "anthropic":
        key = settings.anthropic_api_key
        return AnthropicProvider(model, key.get_secret_value()) if key else None
    if provider == "openai":
        key = settings.openai_api_key
        return OpenAIChatProvider(model, "https://api.openai.com/v1", key.get_secret_value(), "openai") if key else None
    if provider == "openai_compatible":
        if not base_url:
            return None
        key = settings.openai_compatible_api_key
        return OpenAIChatProvider(model, base_url, key.get_secret_value() if key else None, "openai_compatible")
    if provider == "gemini":
        key = settings.gemini_api_key
        return GeminiProvider(model, key.get_secret_value()) if key else None
    if provider == "ollama":
        return OllamaProvider(model, base_url or settings.ollama_base_url)
    return None


def ollama_models(base_url: str) -> list[str]:
    try:
        resp = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=3)
        resp.raise_for_status()
        return sorted(m.get("name", "") for m in resp.json().get("models", []) if m.get("name"))
    except (httpx.HTTPError, ValueError):
        return []
