"""My Robots mode: Burmese speech -> ASR -> translator -> Ollama LLM -> translator -> TTS.

``RobotTranslator`` plugs into :func:`my_pipeline.run_my_to_en` in place of a
normal translator: the pipeline calls ``translate(user_burmese)`` and receives
the robot's Burmese reply (shown and spoken by TTS).  Inside one call it:

1. translates the user's Burmese to English (``translator_in``, MY→EN),
2. sends it to the Ollama chat model (``think=false``) together with the
   system prompt and the last ``memory_turns`` exchanges,
3. translates the English reply back to Burmese (``translator_out``, EN→MY)
   and softens written-style endings with :func:`warm_burmese`.

The two translators are independent instances, so the same model type can be
picked for both directions (e.g. VoxNexus for MY→EN and EN→MY) or different
ones.  ``translate_raw()`` is used for text typed in the Write-to-talk window
with "ဘာသာပြန်" switched off: it skips the MY→EN translator and sends the
typed text to the LLM as-is (the reply is still translated to Burmese, unless
it already contains Burmese).
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable

from . import metrics
from .avatar import EMOTIONS
from .my_translator import make_my_translator
from .ollama_client import (
    DEFAULT_MODEL,
    DEFAULT_URL,
    OllamaClient,
    OllamaError,
    normalize_url,
)
from .translator import warm_burmese

DEFAULT_PROMPT = (
    "You are a helpful voice assistant. The user speaks Burmese; their message "
    "is usually translated to English for you, but it may also be typed "
    "directly in Burmese or English. Understand it and reply in English with a "
    "short, natural answer (one or two sentences) that sounds good when read "
    "aloud. Do not use lists, markdown, emoji or stage directions."
)
DEFAULT_MEMORY_TURNS = 6
_MYANMAR_RE = re.compile(r"[\u1000-\u109f\uAA60-\uAA7f]")

# Mood tag appended by the model (stripped before translation / TTS) and the
# instruction that teaches it the format.  The tag drives the 3D avatar's
# facial expression (see avatar.py EMOTIONS).
MOOD_TAG_EXAMPLE = "[mood:happy]"
MOOD_INSTRUCTION = (
    "Mood tag: at the very end of every reply, add exactly one mood tag "
    "chosen from " + ", ".join(EMOTIONS) + " — for example "
    f"{MOOD_TAG_EXAMPLE}. It only sets your avatar's facial expression, so "
    "never explain it, translate it or mention it in the reply text."
)
_MOOD_RE = re.compile(
    r"[\[\(\{]\s*\[?\s*mood\s*[:=]\s*([A-Za-z]+)\s*\]?\s*[\]\)\}]",
    re.IGNORECASE,
)

# The RobotTranslator of the running My Robots session (one at a time).  Other
# features in the same process — e.g. the avatar's LLM poke replies
# (avatar_poke.py) — reuse its already-loaded EN→MY translator instead of
# loading a second copy.
_active_translator: RobotTranslator | None = None


def set_active_translator(translator: RobotTranslator | None) -> None:
    global _active_translator
    _active_translator = translator


def active_translator() -> RobotTranslator | None:
    return _active_translator


def extract_mood(text: str) -> tuple[str, str]:
    """Split ``[mood:happy]`` (or ``[[mood:happy]]`` / ``(mood=happy)``) off a reply.

    Returns ``(clean_text, emotion)``: every mood tag is removed from the text
    and the last *valid* emotion wins (``neutral`` when there is no valid tag).
    """
    raw = str(text or "")
    mood = "neutral"
    for match in _MOOD_RE.finditer(raw):
        value = match.group(1).lower()
        if value in EMOTIONS:
            mood = value
    cleaned = " ".join(_MOOD_RE.sub(" ", raw).split())
    return cleaned, mood


def compose_system_prompt(
    prompt: str | None = None, roleplay: str | None = None
) -> str:
    """Base system instructions + optional role-play text + mood-tag rule.

    The base prompt keeps the answer short, English and TTS-friendly; the
    role-play text lets the user define the robot's character/scenario without
    losing those rules; the mood instruction is always appended so the avatar
    expression follows every reply.  Sent as the ``system`` message each turn.
    """
    base = str(prompt or "").strip() or DEFAULT_PROMPT
    parts = [base]
    extra = str(roleplay or "").strip()
    if extra:
        parts.append(
            "Role-play / character instructions (follow these while keeping the "
            f"reply style above):\n{extra}"
        )
    parts.append(MOOD_INSTRUCTION)
    return "\n\n".join(parts)


class RobotTranslator:
    """Two translators + one Ollama chat model behind ``translate()``."""

    def __init__(
        self,
        translator_in: str = "voxnexus",
        translator_out: str = "voxnexus",
        url: str | None = DEFAULT_URL,
        model: str | None = DEFAULT_MODEL,
        prompt: str | None = DEFAULT_PROMPT,
        roleplay: str | None = "",
        memory_turns: int = DEFAULT_MEMORY_TURNS,
        emit: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_mood: Callable[[str], None] | None = None,
        client: Any | None = None,
        translator_in_obj: Any | None = None,
        translator_out_obj: Any | None = None,
    ) -> None:
        self.translator_in_choice = str(translator_in or "voxnexus").strip().lower()
        self.translator_out_choice = str(translator_out or "voxnexus").strip().lower()
        self.url = normalize_url(url)
        self.model = str(model or "").strip() or DEFAULT_MODEL
        self.base_prompt = str(prompt or "").strip() or DEFAULT_PROMPT
        self.roleplay = str(roleplay or "").strip()
        self.prompt = compose_system_prompt(self.base_prompt, self.roleplay)
        try:
            self.memory_turns = max(0, int(memory_turns))
        except (TypeError, ValueError):
            self.memory_turns = DEFAULT_MEMORY_TURNS
        self._emit = emit
        self._on_status = on_status
        self._on_mood = on_mood
        self._client = client or OllamaClient(url=self.url, model=self.model)
        self._translator_in = translator_in_obj
        self._translator_out = translator_out_obj
        self._history: list[dict[str, str]] = []
        self._lock = threading.Lock()
        self._out_lock = threading.Lock()
        self.last_stages: dict[str, str] = {}
        self.last_mood = "neutral"

    def set_prompt(
        self, prompt: str | None = None, roleplay: str | None = None
    ) -> None:
        """Update the system prompt / role-play for the next turn (thread-safe)."""
        with self._lock:
            if prompt is not None:
                self.base_prompt = str(prompt or "").strip() or DEFAULT_PROMPT
            if roleplay is not None:
                self.roleplay = str(roleplay or "").strip()
            self.prompt = compose_system_prompt(self.base_prompt, self.roleplay)

    def _emit_line(self, line: str) -> None:
        if self._emit is None:
            return
        try:
            self._emit(line)
        except Exception:
            pass

    def _status(self, text: str) -> None:
        if self._on_status is None:
            return
        try:
            self._on_status(text)
        except Exception:
            pass

    def _mood(self, emotion: str) -> None:
        if self._on_mood is None:
            return
        try:
            self._on_mood(emotion)
        except Exception:
            pass

    def load(self) -> RobotTranslator:
        """Load both translators (MY→EN and EN→MY) — status shown in the GUI."""
        if self._translator_in is None:
            self._status(
                f"မော်ဒယ် တင်နေတယ် — Translator MY→EN ({self.translator_in_choice}) …"
            )
            self._translator_in = make_my_translator(
                self.translator_in_choice, source="mya_Mymr", target="eng_Latn"
            )
            self._translator_in.load()
        if self._translator_out is None:
            self._status(
                f"မော်ဒယ် တင်နေတယ် — Translator EN→MY ({self.translator_out_choice}) …"
            )
            self._translator_out = make_my_translator(
                self.translator_out_choice, source="eng_Latn", target="mya_Mymr"
            )
            self._translator_out.load()
        set_active_translator(self)
        return self

    def reset(self) -> None:
        """Forget the conversation history (new chat / 🧹 button)."""
        with self._lock:
            self._history.clear()

    def close(self) -> None:
        if active_translator() is self:
            set_active_translator(None)
        for attr in ("_translator_in", "_translator_out"):
            obj = getattr(self, attr)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
                setattr(self, attr, None)

    def _translate_in(self, text: str) -> str:
        if self._translator_in is None:
            self.load()
        return str(self._translator_in.translate(text) or "").strip()

    def _translate_out(self, text: str) -> str:
        with self._out_lock:
            if self._translator_out is None:
                self.load()
            return str(self._translator_out.translate(text) or "").strip()

    def translate_out_shared(self, text: str) -> str:
        """Thread-safe EN→MY translation with the already-loaded translator.

        Used by other features in the same process (avatar LLM poke replies)
        so they do not have to load a second EN→MY model.  Returns ``""`` when
        the translator is not loaded (closed / never loaded).
        """
        with self._out_lock:
            if self._translator_out is None:
                return ""
            return str(self._translator_out.translate(text) or "").strip()

    def translate(self, text: str) -> str:
        """Pipeline entry: user's Burmese -> robot's Burmese reply."""
        source = " ".join(str(text or "").split())
        if not source:
            return ""
        try:
            started = time.perf_counter()
            english = self._translate_in(source)
            metrics.record_stage("translate_in", time.perf_counter() - started)
        except OllamaError as exc:
            self._emit_error(exc)
            return ""
        if not english:
            self._emit_line(
                f"[{time.strftime('%H:%M:%S')}] ⚠️ MY→EN ဘာသာပြန် မရပါ — ထပ်ပြောကြည့်ပါ။"
            )
            return ""
        return self._reply(english, original=source, raw=False)

    def translate_raw(self, text: str) -> str:
        """Typed text sent straight to the LLM (Write window: translate OFF)."""
        source = " ".join(str(text or "").split())
        if not source:
            return ""
        return self._reply(source, original=source, raw=True)

    def _reply(self, user_text: str, *, original: str, raw: bool) -> str:
        with self._lock:
            messages: list[dict[str, str]] = [
                {"role": "system", "content": self.prompt}
            ]
            if self.memory_turns > 0:
                messages.extend(self._history[-2 * self.memory_turns :])
            messages.append({"role": "user", "content": user_text})
            started = time.perf_counter()
            try:
                reply_en = self._client.chat(messages)
            except OllamaError as exc:
                self._emit_error(exc)
                return ""
            metrics.record_stage("llm", time.perf_counter() - started)
            # Mood tag (e.g. "[mood:happy]") sets the avatar expression and is
            # stripped before the reply is shown, remembered, translated or
            # spoken.
            reply_en, mood = extract_mood(reply_en)
            if not reply_en:
                self._emit_line(
                    f"[{time.strftime('%H:%M:%S')}] ⚠️ Robot ပြန်စာ ဗလာဖြစ်နေပါ — "
                    "ထပ်ပြောကြည့်ပါ။"
                )
                return ""
            self.last_mood = mood
            if self.memory_turns > 0:
                self._history.append({"role": "user", "content": user_text})
                self._history.append({"role": "assistant", "content": reply_en})
                limit = 2 * self.memory_turns
                if len(self._history) > limit:
                    del self._history[:-limit]
        stamp = time.strftime("%H:%M:%S")
        self._mood(mood)
        self._emit_line(f"[{stamp}] ROBOT-EN: {reply_en}")
        if _MYANMAR_RE.search(reply_en):
            # The model already answered in Burmese: speak it without the
            # EN→MY translator (which would only garble it).
            reply_my = reply_en
        else:
            try:
                started = time.perf_counter()
                reply_my = self._translate_out(reply_en)
                metrics.record_stage("translate_out", time.perf_counter() - started)
            except Exception as exc:
                metrics.count_error("translate")
                self._emit_line(
                    f"[{time.strftime('%H:%M:%S')}] translation error: {exc}"
                )
                return ""
        if not reply_my:
            self._emit_line(
                f"[{time.strftime('%H:%M:%S')}] ⚠️ EN→MY ဘာသာပြန် မရပါ — "
                "English ဖြေချက်ပဲ ပြထားတယ်။"
            )
            return ""
        reply_my = warm_burmese(reply_my)
        self.last_stages = {"in": "" if raw else original, "en": reply_en, "my": reply_my}
        return reply_my

    def _emit_error(self, exc: Exception) -> None:
        self._emit_line(f"[{time.strftime('%H:%M:%S')}] ⚠️ {exc}")
