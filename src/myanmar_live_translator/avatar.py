"""3D avatar bridge for My Robots mode.

The avatar viewer is a small React / three.js app in ``avatar/`` (built into
``avatar/dist``) served by the same LAN HTTP server as the audio page
(``web.py``) at ``/avatar/``.  It is a *dumb* viewer: it only shows the VRM
model, moves its mouth from the existing ``/pcm`` TTS stream (silent — the
viewer never plays audio) and follows the state pushed over ``/events``
(server-sent events).

This module owns:

* :class:`AvatarState` / :data:`avatar_state` — the thread-safe state the
  viewer follows (``mode`` idle/listening/thinking, ``emotion``, the robot's
  ``text`` bubble, what the user ``heard``, ``enabled`` = a My Robots session
  is running).  Every change is fanned out to connected viewers.
* :func:`list_avatar_models` / :func:`avatar_config` — the VRM models the user
  dropped into ``.cache/avatar`` (models are never bundled with the repo) and
  which one to show by default (``AVATAR_MODEL`` env → ``default.vrm`` →
  first file).
"""

from __future__ import annotations

import os
import queue
import threading
from pathlib import Path
from typing import Any
from urllib.parse import quote

# Workspace root (models, GUI settings and ``.cache/avatar`` VRM models live
# in ``<workspace>/.cache``); the viewer sources live in the repo (``avatar/``).
PROJECT_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = Path(__file__).resolve().parents[2]
AVATAR_DIR = REPO_ROOT / "avatar"
AVATAR_DIST = AVATAR_DIR / "dist"
AVATAR_ASSETS = PROJECT_ROOT / ".cache" / "avatar"
AVATAR_MODEL_SUFFIXES = (".vrm",)
MODES = ("idle", "listening", "thinking", "speaking")
EMOTIONS = ("neutral", "happy", "sad", "angry", "surprised", "relaxed")


class AvatarState:
    """Current avatar state, fanned out to every connected viewer (SSE)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._seq = 0
        self._state: dict[str, Any] = {
            "enabled": False,
            "mode": "idle",
            "emotion": "neutral",
            "text": "",
            "heard": "",
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {**self._state, "seq": self._seq}

    def update(
        self,
        *,
        mode: str | None = None,
        emotion: str | None = None,
        text: str | None = None,
        heard: str | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        """Apply the given fields; notify subscribers only when something changed."""
        with self._lock:
            changed = False
            if mode is not None and str(mode) in MODES and mode != self._state["mode"]:
                self._state["mode"] = str(mode)
                changed = True
            if (
                emotion is not None
                and str(emotion) in EMOTIONS
                and emotion != self._state["emotion"]
            ):
                self._state["emotion"] = str(emotion)
                changed = True
            if text is not None and str(text) != self._state["text"]:
                self._state["text"] = str(text)
                changed = True
            if heard is not None and str(heard) != self._state["heard"]:
                self._state["heard"] = str(heard)
                changed = True
            if enabled is not None and bool(enabled) != self._state["enabled"]:
                self._state["enabled"] = bool(enabled)
                changed = True
            if not changed:
                return {**self._state, "seq": self._seq}
            self._seq += 1
            payload = {**self._state, "seq": self._seq}
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(payload)
            except queue.Full:
                # Slow viewer: keep the newest state, drop the stale one.
                try:
                    subscriber.get_nowait()
                except queue.Empty:
                    pass
                try:
                    subscriber.put_nowait(payload)
                except queue.Full:
                    pass
        return payload

    def reset(self, *, enabled: bool = False) -> None:
        """Session start/stop: idle, neutral, cleared text, enabled flag."""
        self.update(mode="idle", emotion="neutral", text="", heard="", enabled=enabled)

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        subscriber: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=8)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)


avatar_state = AvatarState()


def list_avatar_models() -> list[dict[str, str]]:
    """VRM models in ``.cache/avatar`` (served as-is to the viewer)."""
    models: list[dict[str, str]] = []
    try:
        if AVATAR_ASSETS.is_dir():
            for path in sorted(AVATAR_ASSETS.iterdir()):
                if path.is_file() and path.suffix.lower() in AVATAR_MODEL_SUFFIXES:
                    models.append(
                        {"name": path.name, "url": f"/avatar-assets/{quote(path.name)}"}
                    )
    except OSError:
        pass
    return models


def avatar_config() -> dict[str, Any]:
    """Default model (``AVATAR_MODEL`` → ``default.vrm`` → first) + full list."""
    models = list_avatar_models()
    names = [item["name"] for item in models]
    preferred = os.environ.get("AVATAR_MODEL", "").strip()
    if preferred in names:
        chosen = preferred
    elif "default.vrm" in names:
        chosen = "default.vrm"
    elif names:
        chosen = names[0]
    else:
        chosen = ""
    return {
        "model": f"/avatar-assets/{quote(chosen)}" if chosen else None,
        "name": chosen or None,
        "models": models,
    }
