"""Minimal Ollama HTTP client (stdlib urllib only) for the My Robots mode.

Talks to a local or remote Ollama server:

* ``POST {base}/api/chat``  — one chat completion (``stream=false``, ``think=false``)
* ``GET  {base}/api/tags``  — models installed on that server

The ``think`` flag is sent as ``false`` so thinking models (e.g. Bonsai 2,
built on the Qwen 3.5 base) answer directly without a long reasoning block —
the HTTP equivalent of ``ollama run <model> --think=false``.  Older Ollama
builds or models that reject the field get one automatic retry without it,
and any ``<think>…</think>`` block that still comes back is stripped.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "bonsai-2:4b"
DEFAULT_TIMEOUT = 90.0

_THINK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_THINK_OPEN_RE = re.compile(r"<think>", re.IGNORECASE)


class OllamaError(RuntimeError):
    """Raised when the Ollama server cannot be reached or refuses the request."""


class OllamaHTTPError(OllamaError):
    """An HTTP error response from the Ollama server (keeps status + body)."""

    def __init__(self, status: int, detail: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.detail = detail


def normalize_url(url: str | None) -> str:
    """Return a base URL like ``http://127.0.0.1:11434`` (no trailing slash).

    Accepts ``127.0.0.1:11434``, ``http://host:11434/`` or a pasted endpoint
    such as ``.../api/chat`` / ``.../api/generate`` / ``.../api/tags`` and
    trims the endpoint part so requests always target the server root.
    """
    text = str(url or "").strip()
    if not text:
        return DEFAULT_URL
    if "://" not in text:
        text = "http://" + text
    text = text.rstrip("/")
    for suffix in ("/api/chat", "/api/generate", "/api/tags", "/api"):
        if text.lower().endswith(suffix):
            text = text[: -len(suffix)].rstrip("/")
            break
    return text or DEFAULT_URL


def strip_thinking(text: str) -> str:
    """Remove ``<think>…</think>`` blocks (and an unclosed opening block)."""
    if not text:
        return ""
    cleaned = _THINK_RE.sub("", text)
    match = _THINK_OPEN_RE.search(cleaned)
    if match is not None:
        cleaned = cleaned[: match.start()]
    return cleaned.strip()


def _urlopen(request: urllib.request.Request, timeout: float) -> Any:
    """Single seam for tests: everything else goes through urllib."""
    return urllib.request.urlopen(request, timeout=timeout)


class OllamaClient:
    """One Ollama server + model: chat() and list_models()."""

    def __init__(
        self,
        url: str | None = DEFAULT_URL,
        model: str | None = DEFAULT_MODEL,
        timeout: float = DEFAULT_TIMEOUT,
        temperature: float = 0.7,
    ) -> None:
        self.url = normalize_url(url)
        self.model = str(model or "").strip() or DEFAULT_MODEL
        self.timeout = float(timeout)
        self.temperature = float(temperature)

    def _send(self, request: urllib.request.Request) -> dict[str, Any]:
        try:
            with _urlopen(request, self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")
            except Exception:
                detail = ""
            raise OllamaHTTPError(
                exc.code, detail, self._http_message(exc.code, detail)
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise OllamaError(
                f"Ollama server ချိတ်ဆက်မရပါ — {self.url} ({reason})။ "
                "Ollama ဖွင့်ထားရဲ့လား? `ollama serve` run ထားပါ / URL ကို စစ်ပါ။"
            ) from exc
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except ValueError as exc:
            raise OllamaError(
                f"Ollama ဆီက ပြန်စာ ဖတ်မရပါ ({self.url}) — URL မှန်/မမှန် စစ်ပါ။"
            ) from exc
        if not isinstance(data, dict):
            raise OllamaError(f"Ollama ဆီက ပြန်စာ မမှန်ပါ ({self.url})။")
        return data

    def _http_message(self, status: int, detail: str) -> str:
        server_msg = ""
        try:
            parsed = json.loads(detail) if detail else {}
            if isinstance(parsed, dict):
                server_msg = str(parsed.get("error") or "")
        except ValueError:
            server_msg = detail.strip()[:200]
        lowered = server_msg.lower()
        if "model" in lowered and "not found" in lowered:
            return (
                f"Ollama model `{self.model}` မတွေ့ပါ — `ollama pull {self.model}` လုပ်ပါ "
                "သို့မဟုတ် 🔄 စစ်ဆေး နှိပ်ပြီး ရှိတဲ့ model ရွေးပါ။"
            )
        if status == 404:
            return (
                f"Ollama endpoint မတွေ့ပါ ({self.url}) — URL မှန်/မမှန် စစ်ပါ။"
                + (f" ({server_msg})" if server_msg else "")
            )
        return (
            f"Ollama error ({status}): "
            f"{server_msg or detail.strip()[:200] or 'unknown error'}"
        )

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.url + path,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        return self._send(request)

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        think: bool = False,
        temperature: float | None = None,
    ) -> str:
        """Send one chat completion and return the assistant text."""
        options = {
            "temperature": self.temperature if temperature is None else float(temperature)
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [dict(message) for message in messages],
            "stream": False,
            "options": options,
        }
        if think is False:
            payload["think"] = False
        try:
            data = self._post_json("/api/chat", payload)
        except OllamaHTTPError as exc:
            # Older Ollama builds / non-thinking models reject the field.
            if exc.status != 400 or "think" not in exc.detail.lower():
                raise
            payload.pop("think", None)
            data = self._post_json("/api/chat", payload)
        message = data.get("message")
        content = ""
        if isinstance(message, dict):
            content = str(message.get("content") or "")
        if not content:
            content = str(data.get("response") or "")
        text = strip_thinking(content)
        if not text:
            raise OllamaError(
                f"Ollama (`{self.model}`) က ဘာမှ ပြန်မလာပါ — model/URL စစ်ပါ။"
            )
        return text

    def list_models(self) -> list[str]:
        """Names of the models installed on the server (GET /api/tags)."""
        request = urllib.request.Request(
            self.url + "/api/tags",
            method="GET",
            headers={"Accept": "application/json"},
        )
        data = self._send(request)
        models = data.get("models")
        names: list[str] = []
        if isinstance(models, list):
            for item in models:
                if isinstance(item, dict):
                    name = str(item.get("name") or item.get("model") or "").strip()
                    if name:
                        names.append(name)
        return sorted(set(names), key=str.lower)


def fetch_models(url: str | None = None, timeout: float = 5.0) -> list[str]:
    """Convenience wrapper for the GUI "🔄 စစ်ဆေး" button."""
    return OllamaClient(url=url, timeout=timeout).list_models()
