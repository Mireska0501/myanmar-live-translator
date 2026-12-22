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
  which one to show by default (GUI-saved choice → ``AVATAR_MODEL`` env →
  ``default.vrm`` → first file).
* :func:`add_avatar_model` — validate and store a ``.vrm`` uploaded from the
  viewer's ⚙️ Settings panel (or the empty-state picker) so a fresh checkout
  can get a model without touching the filesystem by hand.
"""

from __future__ import annotations

import json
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
AVATAR_UPLOAD_MAX_BYTES = 300 * 1024 * 1024
AVATAR_NAME_MAX_CHARS = 120
MODES = ("idle", "listening", "thinking", "speaking")
EMOTIONS = ("neutral", "happy", "sad", "angry", "surprised", "relaxed")


class AvatarUploadError(ValueError):
    """A rejected model upload (``code`` maps to an HTTP status in web.py)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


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


def avatar_model_file() -> Path:
    """Where the GUI remembers the chosen avatar model (``.cache/``)."""
    return AVATAR_ASSETS.parent / "avatar_model.json"


def load_avatar_model_choice() -> str:
    """The model name saved by the GUI selector ("" when none)."""
    try:
        data = json.loads(avatar_model_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("model") or "").strip()


def save_avatar_model_choice(name: str) -> str:
    """Persist the GUI-selected model (ignores names not in ``.cache/avatar``)."""
    names = [item["name"] for item in list_avatar_models()]
    chosen = str(name or "").strip()
    if chosen not in names:
        chosen = ""
    try:
        path = avatar_model_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"model": chosen}, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(tmp, path)
    except OSError:
        pass
    return chosen


def avatar_model_names() -> list[str]:
    """Model names available for the GUI dropdown."""
    return [item["name"] for item in list_avatar_models()]


def add_avatar_model(
    filename: str, data: bytes, *, overwrite: bool = False
) -> dict[str, str]:
    """Validate a browser-uploaded VRM and store it in ``.cache/avatar``."""
    name = _clean_avatar_filename(filename)
    if len(data) > AVATAR_UPLOAD_MAX_BYTES:
        limit_mb = AVATAR_UPLOAD_MAX_BYTES // (1024 * 1024)
        raise AvatarUploadError(
            "too_large", f"ဖိုင်ကြီးလွန်းပါတယ် — {limit_mb} MB အောက်ပဲ ရပါတယ်"
        )
    if not data:
        raise AvatarUploadError("empty", "ဖိုင် ဗလာဖြစ်နေပါတယ်")
    if data[:4] != b"glTF":
        raise AvatarUploadError(
            "bad_data", "VRM (glTF binary) ဖိုင် မဟုတ်ပါ — `.vrm` ဖိုင် ရွေးပါ"
        )
    try:
        AVATAR_ASSETS.mkdir(parents=True, exist_ok=True)
        target = AVATAR_ASSETS / name
        if target.exists() and not overwrite:
            raise AvatarUploadError(
                "exists", f"`{name}` ရှိပြီးသား — အစားထိုးလိုရင် ထပ်အတည်ပြုပါ"
            )
        tmp = AVATAR_ASSETS / f".{name}.part"
        tmp.write_bytes(data)
        os.replace(tmp, target)
    except OSError as exc:
        raise AvatarUploadError("write_failed", f"ဖိုင်သိမ်းမရပါ: {exc}") from exc
    return {"name": name, "url": f"/avatar-assets/{quote(name)}"}


def _clean_avatar_filename(filename: str) -> str:
    """Safe basename ending in ``.vrm`` (no directories, no dotfiles)."""
    raw = str(filename or "")
    if "/" in raw or "\\" in raw:
        raise AvatarUploadError("bad_name", "ဖိုင်အမည်မှာ folder မပါရပါ")
    name = raw.strip()
    if (
        not name
        or name in {".", ".."}
        or name.startswith(".")
        or "\x00" in name
        or any(ord(ch) < 32 for ch in name)
    ):
        raise AvatarUploadError("bad_name", "ဖိုင်အမည် မမှန်ပါ")
    if len(name) > AVATAR_NAME_MAX_CHARS:
        raise AvatarUploadError("bad_name", "ဖိုင်အမည် ရှည်လွန်းပါတယ်")
    if Path(name).suffix.lower() not in AVATAR_MODEL_SUFFIXES:
        raise AvatarUploadError("bad_type", "`.vrm` ဖိုင်ပဲ လက်ခံပါတယ်")
    return name


def avatar_config() -> dict[str, Any]:
    """Default model (GUI choice → ``AVATAR_MODEL`` → ``default.vrm`` → first) + list."""
    models = list_avatar_models()
    names = [item["name"] for item in models]
    saved = load_avatar_model_choice()
    preferred = os.environ.get("AVATAR_MODEL", "").strip()
    if saved in names:
        chosen = saved
    elif preferred in names:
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
