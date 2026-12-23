"""Tier 3: LLM-written poke reactions for the 3D avatar viewer.

When the user clicks the avatar (head / face / body) the viewer immediately
plays a canned reaction (speech bubble + cached voice clip) and at the same
time calls ``POST /avatar-poke?kind=<kind>``.  The server asks the *same*
Ollama model the My Robots mode uses — with the user's system prompt and
🎭 Role-play character text — for one very short, in-character English
sentence reacting to the poke (small models write poor Burmese directly, so
the reply is translated to Burmese with the session's EN→MY translator, the
same way the robot's replies are), then softens it with ``warm_burmese`` and
synthesizes a voice clip once with the local Burmese TTS (Nara), cached in
``.cache/avatar/voice/poke-<hash>.wav`` so the viewer can play it with
lip-sync.

The running My Robots session's already-loaded EN→MY translator is reused via
``robots.active_translator()`` (no second model in memory); when there is no
session (demo / tests) a standalone translator is loaded lazily.

Everything is best-effort: any failure returns ``{"ok": False, "code": ...}``
and the viewer simply keeps the canned reaction.  Poke replies are stateless
— they never enter the robot's conversation memory.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import avatar, avatar_voice, robots
from .my_translator import make_my_translator
from .ollama_client import (
    DEFAULT_MODEL,
    DEFAULT_URL,
    OllamaClient,
    OllamaError,
    strip_thinking,
)
from .robots import DEFAULT_PROMPT
from .translator import warm_burmese

POKE_KINDS = ("head", "face", "body")
POKE_KIND_HINTS = {
    "head": "on the top of the head (a playful pat / poke on the head)",
    "face": "on the cheek / face (a playful poke on the cheek)",
    "body": "on the body / shoulder (a light nudge on the shoulder)",
}
POKE_TIMEOUT = 30.0
POKE_TEMPERATURE = 0.9
POKE_MAX_CHARS = 120
DEFAULT_TRANSLATOR_OUT = "voxnexus"
# Keep only the newest N generated poke clips in .cache/avatar/voice.
POKE_VOICE_KEEP = 40

POKE_INSTRUCTION = (
    "Poke reaction: sometimes the user playfully pokes your avatar with the "
    "mouse instead of speaking. When that happens do NOT ask what they want "
    "and do NOT explain anything: react in character with ONE very short, "
    "natural, spoken English sentence (about 5 to 12 words — a full short "
    "sentence, not a single word or interjection) — a spontaneous, "
    "in-character reaction to being poked. No quotes, no emoji, no asterisks, "
    "no stage directions. The app translates your sentence to Burmese."
)

_MYANMAR_RE = re.compile(r"[\u1000-\u109f\uAA60-\uAA7F]")
_LETTER_RE = re.compile(r"[A-Za-z\u1000-\u109f\uAA60-\uAA7F]")
_PREFIX_RE = re.compile(
    r"^(?:avatar|assistant|robot|reply|reaction|poked|user|အဖြေ|ဇာတ်ကောင်)\s*[:：]\s*",
    re.IGNORECASE,
)
_TRIM_CHARS = " \t\r\n\"'“”‘’«»`*-–—•>"

_voice_lock = threading.Lock()
_nara: Any = None
_voice_error = ""
_translator_lock = threading.Lock()
_translator: Any = None


def _env_off(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).strip().lower() in {
        "0",
        "false",
        "off",
        "no",
        "none",
        "",
    }


def poke_llm_enabled() -> bool:
    """LLM poke replies (set ``AVATAR_POKE_LLM=0`` to disable)."""
    return not _env_off("AVATAR_POKE_LLM", "1")


def poke_voice_enabled() -> bool:
    """Voice clips for LLM poke replies (``AVATAR_POKE_TTS=off`` disables)."""
    return not _env_off("AVATAR_POKE_TTS", "nara")


def poke_settings_file() -> Path:
    """The My Robots settings the GUI saves (Ollama URL / model / persona)."""
    return avatar.AVATAR_ASSETS.parent / "robots_models.json"


def poke_settings() -> dict[str, str]:
    """Ollama URL + model + persona + EN→MY translator for poke replies."""
    defaults = {
        "url": DEFAULT_URL,
        "model": DEFAULT_MODEL,
        "prompt": DEFAULT_PROMPT,
        "roleplay": "",
        "translator_out": DEFAULT_TRANSLATOR_OUT,
    }
    try:
        data = json.loads(poke_settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(data, dict):
        return defaults
    return {
        "url": str(data.get("url") or "").strip() or defaults["url"],
        "model": str(data.get("model") or "").strip() or defaults["model"],
        "prompt": str(data.get("prompt") or "").strip() or defaults["prompt"],
        "roleplay": str(data.get("roleplay") or "").strip(),
        "translator_out": str(data.get("translator_out") or "").strip().lower()
        or defaults["translator_out"],
    }


def poke_system_prompt(settings: dict[str, Any] | None = None) -> str:
    """Persona (base prompt + role-play) + poke rule + mood-tag rule."""
    cfg = settings if settings is not None else poke_settings()
    parts = [str(cfg.get("prompt") or "").strip() or DEFAULT_PROMPT]
    roleplay = str(cfg.get("roleplay") or "").strip()
    if roleplay:
        parts.append("Role-play / character instructions:\n" + roleplay)
    parts.append(POKE_INSTRUCTION)
    parts.append(robots.MOOD_INSTRUCTION)
    return "\n\n".join(parts)


def build_poke_messages(
    kind: str, settings: dict[str, Any] | None = None
) -> list[dict[str, str]]:
    hint = POKE_KIND_HINTS.get(str(kind or "").strip().lower(), POKE_KIND_HINTS["body"])
    return [
        {"role": "system", "content": poke_system_prompt(settings)},
        {
            "role": "user",
            "content": (
                f"[poke] The user just poked you {hint}. React in character with "
                "one short English sentence (5 to 12 words) and end with the "
                "mood tag."
            ),
        },
    ]


def _tidy(line: str) -> str:
    line = _PREFIX_RE.sub("", line.strip())
    return " ".join(line.split()).strip(_TRIM_CHARS)


def _truncate(line: str, limit: int = POKE_MAX_CHARS) -> str:
    if len(line) <= limit:
        return line
    cut = line[:limit]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(_TRIM_CHARS) + "…"


def clean_poke_reply(raw: str) -> tuple[str, str]:
    """First usable line of the LLM reply, quotes/labels/mood tag stripped.

    Returns ``(text, emotion)`` — the text may still be English (the normal
    case: it is translated afterwards) or Burmese (when the model answered in
    Burmese directly).  ``text`` is empty when nothing usable is left.
    """
    cleaned = strip_thinking(str(raw or ""))
    _, overall_mood = robots.extract_mood(cleaned)
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line, line_mood = robots.extract_mood(line)
        line = _tidy(line)
        if not line or not _LETTER_RE.search(line):
            continue
        mood = line_mood if line_mood != "neutral" else overall_mood
        return _truncate(line), mood
    return "", overall_mood


def finalize_poke_burmese(text: str) -> str:
    """Tidy a translated/raw Burmese reply; ``""`` when it is not usable."""
    cleaned = _truncate(_tidy(str(text or "")))
    if not cleaned or not _MYANMAR_RE.search(cleaned):
        return ""
    return cleaned


def _nara_synth(text: str) -> tuple[bytes, int]:
    """Synthesize with a lazily-loaded shared Nara speaker (24 kHz int16)."""
    global _nara
    with _voice_lock:
        if _nara is None:
            from .nara import NaraSpeaker

            _nara = NaraSpeaker().load()
        audio, rate = _nara.synthesize(text)
    import numpy as np

    samples = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    pcm = (samples * 32767).astype("<i2")
    return pcm.tobytes(), int(rate)


def _prune_poke_clips(directory: Path, keep: int | None = None) -> None:
    keep = POKE_VOICE_KEEP if keep is None else int(keep)
    try:
        clips = sorted(
            directory.glob("poke-*.wav"), key=lambda path: path.stat().st_mtime, reverse=True
        )
    except OSError:
        return
    for old in clips[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def poke_voice_url(
    text: str, *, synth: Callable[[str], tuple[bytes, int]] | None = None
) -> str | None:
    """URL of the cached voice clip for ``text`` (synthesized once)."""
    global _voice_error
    if not poke_voice_enabled():
        return None
    digest = hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:12]
    name = f"poke-{digest}.wav"
    directory = avatar.avatar_voice_dir()
    target = directory / name
    if not target.is_file():
        try:
            pcm, rate = (synth or _nara_synth)(text)
            if not pcm:
                return None
            avatar_voice._write_wav(target, pcm, rate)
            _prune_poke_clips(directory)
        except Exception as exc:  # noqa: BLE001 - voice is best-effort
            _voice_error = str(exc)
            return None
    return f"/avatar-voice/{name}"


def translate_to_burmese(
    english: str,
    settings: dict[str, Any] | None = None,
    *,
    translator: Any | None = None,
) -> str:
    """EN→MY for a poke line: the robot's loaded translator first, else a
    lazily-loaded standalone one (``translator_out`` from the settings)."""
    global _translator
    text = " ".join(str(english or "").split())
    if not text:
        return ""
    if translator is not None:
        return str(translator.translate(text) or "").strip()
    active = robots.active_translator()
    if active is not None:
        shared = active.translate_out_shared(text)
        if shared:
            return shared
    cfg = settings if settings is not None else poke_settings()
    choice = str(cfg.get("translator_out") or DEFAULT_TRANSLATOR_OUT).strip().lower()
    with _translator_lock:
        if _translator is None:
            tr = make_my_translator(choice, source="eng_Latn", target="mya_Mymr")
            tr.load()
            _translator = tr
        return str(_translator.translate(text) or "").strip()


def poke_reply(
    kind: str,
    *,
    settings: dict[str, Any] | None = None,
    client: Any | None = None,
    synth: Callable[[str], tuple[bytes, int]] | None = None,
    translator: Any | None = None,
) -> dict[str, Any]:
    """One in-character LLM reaction for a poke (never raises)."""
    started = time.perf_counter()
    kind = str(kind or "").strip().lower()
    if kind not in POKE_KINDS:
        return {"ok": False, "code": "bad_kind", "error": "unknown poke kind"}
    if not poke_llm_enabled():
        return {"ok": False, "code": "disabled", "error": "poke LLM replies are disabled"}
    cfg = settings if settings is not None else poke_settings()
    chat = client or OllamaClient(
        url=cfg.get("url"),
        model=cfg.get("model"),
        timeout=POKE_TIMEOUT,
        temperature=POKE_TEMPERATURE,
    )
    try:
        raw = chat.chat(build_poke_messages(kind, cfg))
    except OllamaError as exc:
        return {"ok": False, "code": "llm_error", "error": str(exc)}
    line, emotion = clean_poke_reply(raw)
    if not line:
        return {
            "ok": False,
            "code": "bad_reply",
            "error": "LLM reply had no usable text",
        }
    if _MYANMAR_RE.search(line):
        # The model answered in Burmese directly — no translation needed.
        burmese = finalize_poke_burmese(line)
    else:
        try:
            burmese = finalize_poke_burmese(
                warm_burmese(translate_to_burmese(line, cfg, translator=translator))
            )
        except Exception as exc:  # noqa: BLE001 - translator load/inference errors
            return {"ok": False, "code": "translate_error", "error": str(exc)}
    if not burmese:
        return {
            "ok": False,
            "code": "translate_error",
            "error": "EN→MY translation produced no Burmese text",
        }
    url = poke_voice_url(burmese, synth=synth)
    return {
        "ok": True,
        "kind": kind,
        "text": burmese,
        "en": line,
        "emotion": emotion,
        "url": url,
        "voice": bool(url),
        "ms": int((time.perf_counter() - started) * 1000),
    }
