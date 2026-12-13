"""Serialized local LLM client for Ollama (OpenAI-compatible /v1)."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config.schema import LocalModelConfig


class LocalModelUnavailable(Exception):
    """Ollama is down or the model cannot be reached."""


@dataclass
class LocalCompletion:
    text: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw: dict[str, Any] | None = None

    def parse_json(self) -> dict[str, Any]:
        text = self.text.strip()
        # Strip common markdown fences
        fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if fence:
            text = fence.group(1).strip()
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        # Prefer an object that includes a "draft" key (common for thinking traces).
        for match in re.finditer(r"\{[\s\S]*?\}", text):
            chunk = match.group(0)
            if '"draft"' not in chunk and "'draft'" not in chunk:
                continue
            try:
                data = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and "draft" in data:
                return data
        # Best-effort widest object extraction
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                data = json.loads(text[start : end + 1])
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass
        raise ValueError(f"Local model did not return JSON object: {self.text[:200]!r}")


class LocalLLMClient:
    """One-at-a-time local inference. Never silently falls over to cloud."""

    def __init__(self, config: LocalModelConfig, *, timeout_seconds: float = 120.0) -> None:
        self.config = config
        self.timeout_seconds = timeout_seconds
        self._lock = threading.Lock()
        base = config.base_url.rstrip("/")
        # Accept either .../v1 or bare host
        if base.endswith("/v1"):
            self._chat_url = f"{base}/chat/completions"
            self._root = base[: -len("/v1")]
        else:
            self._chat_url = f"{base}/v1/chat/completions"
            self._root = base

    def is_available(self) -> tuple[bool, str]:
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self._root}/api/tags")
                if resp.status_code != 200:
                    return False, f"Ollama tags HTTP {resp.status_code}"
                names = [m.get("name", "") for m in resp.json().get("models", [])]
                if not any(
                    self.config.model in n or n.startswith(self.config.model.split(":")[0])
                    for n in names
                ):
                    return False, f"Model {self.config.model!r} not pulled"
                return True, "ok"
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)

    def complete(
        self,
        *,
        system: str,
        user: str,
        purpose: str,
        temperature: float = 0.2,
        model: str | None = None,
    ) -> LocalCompletion:
        del purpose  # reserved for logging by caller
        chosen = model or self.config.model
        payload = {
            "model": chosen,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
        }
        # Serialize all local inference
        with self._lock:
            started = time.perf_counter()
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(self._chat_url, json=payload)
            except Exception as exc:  # noqa: BLE001
                raise LocalModelUnavailable(str(exc)) from exc
            latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code >= 400:
            raise LocalModelUnavailable(f"Ollama HTTP {resp.status_code}: {resp.text[:300]}")

        data = resp.json()
        try:
            message = data["choices"][0]["message"]
            text = message.get("content") or ""
            # Qwen3-style thinking models sometimes put the answer only in reasoning.
            if not str(text).strip():
                text = message.get("reasoning") or message.get("reasoning_content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LocalModelUnavailable(f"Unexpected Ollama response: {data!r}") from exc

        usage = data.get("usage") or {}
        return LocalCompletion(
            text=text or "",
            model=chosen,
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            raw=data,
        )
