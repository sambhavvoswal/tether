"""Provider-independent language-model adapters.

The rest of the app only calls ``get_llm().chat(...)``. Switching between a
local Ollama model, an approved external OpenAI-compatible provider, or the
built-in deterministic provider is a configuration change.
"""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from app.core.config import settings

log = logging.getLogger("tether.ai")


class AIUnavailable(RuntimeError):
    """The model provider could not produce a response."""


class LLMProvider(Protocol):
    name: str

    def chat(
        self,
        system: str,
        messages: list[dict[str, str]],
        *,
        task: str,
        hints: dict | None = None,
        temperature: float = 0.6,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> str: ...


class OllamaProvider:
    def __init__(self, base_url: str, model: str, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.name = f"ollama:{model}"

    def chat(self, system, messages, *, task, hints=None, temperature=0.6, max_tokens=700, json_mode=False):
        payload: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            resp = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            log.warning("Ollama request failed: %s", exc)
            raise AIUnavailable(str(exc)) from exc


class OpenAICompatibleProvider:
    """Any approved provider exposing an OpenAI-style /chat/completions API
    (including self-hosted vLLM / TGI servers)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.name = f"openai_compatible:{model}"

    def chat(self, system, messages, *, task, hints=None, temperature=0.6, max_tokens=700, json_mode=False):
        payload: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            resp = httpx.post(f"{self.base_url}/chat/completions", json=payload, headers=headers, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            log.warning("AI provider request failed: %s", exc)
            raise AIUnavailable(str(exc)) from exc


def get_llm() -> LLMProvider:
    from app.ai.local import LocalProvider

    if settings.ai_provider == "ollama":
        return OllamaProvider(settings.ollama_base_url, settings.ai_model, settings.ai_timeout_seconds)
    if settings.ai_provider == "openai_compatible":
        return OpenAICompatibleProvider(
            settings.openai_base_url, settings.openai_api_key, settings.ai_model, settings.ai_timeout_seconds
        )
    return LocalProvider()


def get_fallback_llm() -> LLMProvider:
    from app.ai.local import LocalProvider

    return LocalProvider()
