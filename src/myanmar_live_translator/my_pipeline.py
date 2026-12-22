"""Live Burmese -> English pipeline.

Microphone / system audio (16 kHz) -> ASR (MY) (freococo/myanmar_asr by
default, Raj streaming as fallback) -> sentence buffer -> translator (my -> en)
-> Kokoro TTS (am_liam) -> stream / speakers / virtual microphone output.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from collections import deque
from typing import Any, Callable

import numpy as np

from . import metrics

SAMPLE_RATE = 16_000
HUB_SAMPLE_RATE = 24_000  # web.py /pcm stream format (s16le mono)
SENTENCE_ENDINGS = "။.!?"
_TOKEN_RE = re.compile(r"[^။.!?]+[။.!?]*")
_TERMINATORS = set(SENTENCE_ENDINGS)
_REPEAT_UNIT_RE = re.compile(r"([\s\S]{2,40}?)\1{2,}")


def _collapse_token_runs(tokens: list[str], min_repeats: int = 3) -> list[str]:
    """Collapse runs of the same token group (``a b a b a b a b`` -> ``a b``)."""
    out: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        collapsed = False
        for p in range(1, (n - i) // min_repeats + 1):
            unit = tokens[i : i + p]
            j = i + p
            reps = 1
            while j + p <= n and tokens[j : j + p] == unit:
                reps += 1
                j += p
            if reps >= min_repeats:
                out.extend(unit)
                i = j
                collapsed = True
                break
        if not collapsed:
            out.append(tokens[i])
            i += 1
    return out


def collapse_repetitions(
    text: str, min_repeats: int = 3, max_passes: int = 3
) -> str:
    """Collapse an ASR hallucination loop such as ``"X X X X X"`` to ``"X"``.

    Raj streaming can get stuck repeating one short phrase on silence or
    noise: the transcript then grows by another copy on every chunk.  Any
    unit of 2-40 characters repeated three or more times in a row is reduced
    to a single copy so the loop never reaches the translator / TTS.
    """
    if not text:
        return text
    current = text
    for _ in range(max_passes):
        updated = current
        if any(char.isspace() for char in updated):
            updated = " ".join(_collapse_token_runs(updated.split(), min_repeats))
        updated = _REPEAT_UNIT_RE.sub(r"\1", updated)
        updated = re.sub(r"[ \t]+", " ", updated).strip()
        if updated == current:
            break
        current = updated
    return current


def is_repetition_loop(text: str) -> bool:
    """True when the transcript is mostly one phrase repeated over and over."""
    stripped = (text or "").strip()
    if len(stripped) < 24:
        return False
    return len(collapse_repetitions(stripped)) < len(stripped) * 0.6

# Raj's streaming decoder writes words separated by spaces but does not emit
# "။" until an utterance is finished, so a long stretch of speech without a
# pause has to be cut somewhere.  Cutting after one of these spoken-Burmese
# clause/sentence-final words gives whole clauses instead of an arbitrary
# mid-sentence slice at the last space.
_CLAUSE_FINAL = frozenset(
    {
        "တယ်", "မယ်", "ဘူး", "လား", "ပြီ", "သည်", "၏", "နော်", "လေ", "ချေ",
        "စေ", "လိုက်", "ဦး", "ပါ့", "ရဲ့", "ခဲ့", "လို့", "တော့", "ပြီး",
        "ပေမယ့်", "ပေမဲ့", "ဆိုတော့", "ဒါကြောင့်", "ဒါပေမယ့်", "ဒါပေမဲ့",
        "သော်လည်း", "အောင်", "ဖို့", "ရင်", "လျှင်",
    }
)


def split_sentences(text: str) -> list[str]:
    """Split text into sentence pieces ending at Burmese/ASCII terminators."""
    if not text:
        return []
    pieces = [piece.strip() for piece in _TOKEN_RE.findall(text)]
    return [piece for piece in pieces if piece]


class SentenceBuffer:
    """Turns growing streaming text into ready-to-speak sentences.

    The ASR rewrites only the tail of its transcript; ``spoken`` remembers the
    prefix that was already handed to translation/TTS so each sentence is
    processed exactly once.
    """

    def __init__(self) -> None:
        self.spoken = ""

    def pending(self, text: str) -> str:
        text = text or ""
        if text.startswith(self.spoken):
            return text[len(self.spoken) :]
        return text

    def push(self, text: str) -> list[str]:
        """Return newly completed sentences (terminator followed by more text).

        A sentence that ends exactly at the end of the streaming text is held
        back: the ASR rewrites its tail (e.g. "တယ်." -> "တယ်။"), so only a
        sentence followed by further words is final.  The last sentence is
        flushed on silence or on ``finish()``.
        """
        text = text or ""
        if not text.startswith(self.spoken):
            # A rollback rewrote part of the already-spoken prefix; wait for
            # the next update instead of speaking duplicate text.
            return []
        pending = text[len(self.spoken) :]
        last = -1
        for index, char in enumerate(pending):
            if char in _TERMINATORS:
                last = index
        if last < 0 or last >= len(pending) - 1:
            return []
        ready = pending[: last + 1]
        self.spoken += ready
        return split_sentences(ready)

    def flush(self, text: str) -> list[str]:
        """Return all remaining text as sentences (used on stop/silence)."""
        text = text or ""
        pending = self.pending(text)
        self.spoken = text
        return split_sentences(pending)


def _to_int16_bytes(audio: np.ndarray) -> bytes:
    clipped = np.clip(audio.astype(np.float32), -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


class StreamingSegmenter:
    """Turns a growing streaming transcript into speakable chunks.

    Raj streaming exposes ``text`` (best transcript so far) and ``stable`` (a
    prefix that will not be rewritten).  While the speaker is still talking,
    only **complete sentences** are emitted (a terminator inside the stable
    prefix) or, when the speaker goes on for a long time without any
    punctuation, a whole clause cut after a clause-final Burmese word.  The
    translator therefore receives meaningful units instead of mid-sentence
    fragments.  Without a stable prefix it falls back to
    :class:`SentenceBuffer` (a sentence is final only once more words follow
    its terminator).  A pause in the audio flushes the remaining tail.
    """

    def __init__(self, max_chars: int = 80, min_chars: int = 24) -> None:
        self.spoken = ""
        self.max_chars = max_chars
        self.min_chars = min_chars

    def pending(self, text: str) -> str:
        text = text or ""
        if text.startswith(self.spoken):
            return text[len(self.spoken) :]
        return text

    def _pieces(self, chunk: str) -> list[str]:
        # Drop chunks that carry only punctuation (e.g. a late "။").
        return [
            piece
            for piece in split_sentences(chunk)
            if any(char.isalnum() for char in piece)
        ]

    def _clause_cut(self, text: str) -> int:
        """End index of the last clause-final word (0 when there is none)."""
        best = 0
        position = 0
        for token in text.split(" "):
            end = position + len(token)
            if token.strip("။.!?,;:") in _CLAUSE_FINAL and end >= self.min_chars:
                best = end
            position = end + 1
        return best

    def _cut_stable(self, new: str) -> int:
        stripped = new.rstrip()
        last = -1
        for index, char in enumerate(stripped):
            if char in _TERMINATORS:
                last = index
        if last >= 0 and stripped[:last].strip():
            return last + 1
        if len(stripped) < self.max_chars:
            return 0
        # Long speech without any sentence ending: cut after the last
        # clause-final word so the listener does not wait for a monologue to
        # end and the translator still gets a complete clause.
        clause = self._clause_cut(stripped)
        if clause > 0:
            return clause
        space = stripped.rfind(" ")
        if space >= self.min_chars:
            return space
        return len(stripped)

    def update(self, text: str, stable: str = "") -> list[str]:
        """Return newly speakable chunks for the latest transcript."""
        text = text or ""
        stable = stable or ""
        if not text:
            return []
        if self.spoken and not text.startswith(self.spoken):
            # A rewrite touched the emitted prefix: keep only the shared part.
            common = 0
            for left, right in zip(self.spoken, text):
                if left != right:
                    break
                common += 1
            self.spoken = self.spoken[:common]
        if stable and stable.startswith(self.spoken) and len(stable) > len(self.spoken):
            new = stable[len(self.spoken) :]
            cut = self._cut_stable(new)
            if cut <= 0:
                return []
            self.spoken = stable[: len(self.spoken) + cut]
            return self._pieces(new[:cut])
        return self._push_unstable(text)

    def _push_unstable(self, text: str) -> list[str]:
        """Fallback: emit sentences whose terminator is followed by more text."""
        pending = text[len(self.spoken) :]
        last = -1
        for index, char in enumerate(pending):
            if char in _TERMINATORS:
                last = index
        if last < 0 or last >= len(pending) - 1:
            return []
        ready = pending[: last + 1]
        self.spoken += ready
        return self._pieces(ready)

    def flush(self, text: str) -> list[str]:
        """Return everything not yet emitted (used on pause / finish)."""
        text = text or ""
        pending = text[len(self.spoken) :] if text.startswith(self.spoken) else text
        self.spoken = text
        return self._pieces(pending)


def run_my_to_en(
    source: Any,
    asr: Any,
    translator: Any | None,
    tts: Any | None,
    sink: Any | None,
    emit: Callable[[str], None],
    should_stop: Callable[[], bool] | None = None,
    on_partial: Callable[[str], None] | None = None,
    window: Any | None = None,
    silence_sec: float = 3.0,
    pause_sec: float = 0.8,
    settle_sec: float = 1.5,
    max_utterance_sec: float = 12.0,
    hub: Any | None = None,
    translate: bool = True,
    source_code: str = "MY",
    target_code: str = "EN",
    speak_source: bool = False,
    gate: Any | None = None,
    typed_queue: Any | None = None,
    on_job_start: Callable[[], None] | None = None,
    on_job_end: Callable[[], None] | None = None,
) -> None:
    """Run the MY -> EN pipeline until the source ends or ``should_stop`` is set.

    An utterance is finalized when the audio has paused (``pause_sec`` of
    silence, detected with a VAD) and the transcript has settled.  How long
    "settled" takes is declared by the ASR (``asr.settle_sec``): Raj streaming
    keeps re-decoding its tail for ~1.5 s after the speaker stops, while
    freococo decodes the complete buffer at once (0 s).  ``silence_sec`` is
    the fallback when the VAD never sees silence (e.g. loud background music):
    that many seconds without any change in the transcript finalizes the
    utterance.  An ASR that declares ``emit_while_speaking = False`` (e.g.
    freococo, whose partial decodes can re-tokenize earlier syllables) is
    only translated at the pause; any monologue longer than
    ``max_utterance_sec`` is finalized anyway (which also restarts a streaming
    ASR session so its state cannot grow without bound).  ASR text produced
    while the VAD heard no voice at all in the utterance is a silence
    hallucination: it is discarded (no subtitle/translation/speech) and the
    ASR session restarted.  A transcript that turns into a repeated
    hallucination loop is collapsed and the ASR session restarted.  ``hub``
    (optional) receives
    the English audio + subtitles for the LAN web page (``/pcm`` +
    ``/subtitle``).  ``sink`` is the local/virtual output device (``None``
    when no local audio is wanted).  With ``translate=False`` only the
    source transcript is shown (no translation, no speech).  With
    ``speak_source=True`` and no translator (``translator=None``, same input
    and output language) the transcript itself is spoken by TTS.  The emitted
    subtitle lines use ``source_code`` / ``target_code`` as their prefix
    (defaults ``MY`` / ``EN``).  When ``tts``
    provides ``synthesize_stream()`` its audio chunks are published as soon
    as they are ready; otherwise ``synthesize()`` is used.  ``gate`` (optional,
    a ``threading.Event`` or a callable returning bool) turns the pipeline into
    push-to-talk: while it is closed all incoming audio is dropped before the
    VAD/ASR (nothing is transcribed, translated or spoken); opening it starts
    a fresh ASR session and closing it finalizes the utterance immediately
    instead of waiting for the silence/settle timeout.  ``typed_queue``
    (optional) receives ``(text, translate)`` tuples from the Write-to-talk
    window: each one is queued like a final transcript (translated when
    ``translate`` is True, spoken as-is otherwise) without touching the ASR,
    the VAD or the repetition guards.  When the translator exposes
    ``translate_raw(text)`` (My Robots mode), a typed item with
    ``translate=False`` is sent to ``translate_raw`` instead of being spoken
    as-is: the text goes straight to the LLM without the inbound translator.
    ``on_job_start`` / ``on_job_end`` (optional) are called around every
    queued job in the worker thread — the Robots mode uses them to keep the
    mic closed (busy) while the LLM is answering and the reply is spoken.
    """
    # Bounded so a slow translator/TTS never piles up stale sentences in RAM.
    jobs: queue.Queue[Any] = queue.Queue(maxsize=8)
    # An ASR may declare how long its transcript needs to settle after the
    # speech ends (Raj revises its tail for ~1.5 s; freococo is deterministic
    # and needs no extra wait).
    settle_attr = getattr(asr, "settle_sec", None)
    effective_settle = float(settle_attr) if settle_attr is not None else float(settle_sec)
    emit_while_speaking = bool(getattr(asr, "emit_while_speaking", True))
    # An ASR may declare its own end-of-utterance pause (Nara SAR: 0.6 s) and
    # whether a VAD pause may finalize even before any partial text exists
    # (its partial decode is asynchronous, so short utterances have no
    # preview yet when the pause arrives).
    pause_attr = getattr(asr, "pause_sec", None)
    effective_pause = float(pause_attr) if pause_attr is not None else float(pause_sec)
    finalize_on_pause = bool(getattr(asr, "finalize_on_pause", False))

    def put_job(item: Any) -> None:
        """Queue one job, dropping the oldest when the worker is behind."""
        try:
            jobs.put_nowait(item)
            metrics.set_gauge("translate_queue", jobs.qsize())
        except queue.Full:
            try:
                jobs.get_nowait()
                metrics.count_drop("pipeline_queue_full")
            except queue.Empty:
                pass
            try:
                jobs.put_nowait(item)
                metrics.set_gauge("translate_queue", jobs.qsize())
            except queue.Full:
                metrics.count_drop("pipeline_queue_full")

    def stopping() -> bool:
        return should_stop is not None and bool(should_stop())

    # An ASR may provide format_text() to turn its raw output (e.g. freococo's
    # syllable-spaced text) into normally spaced Burmese.  It is applied per
    # emitted chunk / partial, never to the streaming text itself (word
    # segmentation of a growing transcript is not prefix-stable).
    formatter = getattr(asr, "format_text", None)
    if not callable(formatter):
        formatter = None

    def display_text(text: str) -> str:
        text = (text or "").strip()
        if formatter is not None and text:
            try:
                formatted = str(formatter(text) or "").strip()
                if formatted:
                    return formatted
            except Exception:
                pass
        return text

    def publish_hub(pcm: bytes, rate: int) -> None:
        if hub is None:
            return
        try:
            if int(rate) != HUB_SAMPLE_RATE:
                from .tts import resample_pcm

                pcm = resample_pcm(pcm, int(rate), HUB_SAMPLE_RATE)
            hub.publish(pcm)
        except Exception as exc:
            metrics.count_error("stream")
            emit(f"[{time.strftime('%H:%M:%S')}] stream error: {exc}")

    def process_job(item: Any) -> None:
        source_text, target_text = item[:2]
        # Typed text from the Write-to-talk window (see typed_queue below):
        # the user's exact words, so the repetition guards are skipped.
        typed = bool(item[2]) if len(item) > 2 else False
        # Robots mode: typed text with translate OFF goes straight to the LLM
        # through translator.translate_raw() (no inbound translator).
        raw = bool(item[3]) if len(item) > 3 else False
        if not translate and not speak_source:
            if window is not None and not stopping():
                try:
                    window.show("", target_text or source_text)
                except Exception:
                    pass
            return
        if not target_text:
            if translator is None:
                # Same-language run: speak the transcript itself.
                target_text = source_text
            else:
                try:
                    started = time.perf_counter()
                    if raw and callable(getattr(translator, "translate_raw", None)):
                        target_text = translator.translate_raw(source_text)
                    else:
                        target_text = translator.translate(source_text)
                    metrics.record_stage("translate", time.perf_counter() - started)
                except Exception as exc:
                    metrics.count_error("translate")
                    emit(f"[{time.strftime('%H:%M:%S')}] translation error: {exc}")
                    return
        if not typed:
            target_text = collapse_repetitions(target_text)
        if not target_text or stopping():
            return
        stamp = time.strftime("%H:%M:%S")
        emit(f"[{stamp}] {target_code}: {target_text}")
        if window is not None:
            try:
                window.show(target_text, source_text)
            except Exception:
                pass
        if hub is not None:
            try:
                hub.set_text(source_text, target_text)
            except Exception:
                pass
        if tts is None or (hub is None and sink is None) or stopping():
            return

        def deliver(audio: Any, rate: int) -> None:
            if audio is None or not len(audio) or stopping():
                return
            pcm = _to_int16_bytes(audio)
            publish_hub(pcm, int(rate))
            if sink is not None:
                try:
                    sink.write(pcm, int(rate))
                except Exception as exc:
                    metrics.count_error("stream")
                    emit(f"[{time.strftime('%H:%M:%S')}] output error: {exc}")

        try:
            stream_fn = getattr(tts, "synthesize_stream", None)
            started = time.perf_counter()
            timed = False
            if callable(stream_fn):
                # Chunked TTS (Kokoro per clause): audio starts playing
                # before the whole sentence has been synthesized.
                for audio, rate in stream_fn(target_text):
                    if not timed:
                        metrics.record_stage("tts", time.perf_counter() - started)
                        timed = True
                    if stopping():
                        break
                    deliver(audio, rate)
            else:
                audio, rate = tts.synthesize(target_text)
                metrics.record_stage("tts", time.perf_counter() - started)
                deliver(audio, rate)
        except Exception as exc:
            metrics.count_error("tts")
            emit(f"[{time.strftime('%H:%M:%S')}] tts error: {exc}")

    def worker_loop() -> None:
        while True:
            item = jobs.get()
            metrics.set_gauge("translate_queue", jobs.qsize())
            if item is None:
                return
            if stopping():
                # User pressed Stop: discard queued work without translating,
                # speaking or publishing.
                continue
            if on_job_start is not None:
                try:
                    on_job_start()
                except Exception:
                    pass
            try:
                process_job(item)
            finally:
                if on_job_end is not None:
                    try:
                        on_job_end()
                    except Exception:
                        pass

    recent_loop_phrase = ""
    recent_loop_at = 0.0

    def enqueue(sentence: str) -> None:
        nonlocal recent_loop_phrase, recent_loop_at
        sentence = display_text(sentence)
        looped = is_repetition_loop(sentence)
        sentence = collapse_repetitions(sentence)
        if not sentence or stopping():
            return
        now = time.monotonic()
        if (
            recent_loop_phrase
            and sentence == recent_loop_phrase
            and now - recent_loop_at < 20.0
        ):
            # Same phrase coming back right after a hallucination loop.
            metrics.count_drop("loop_guard")
            return
        if looped:
            # Show/speak a hallucinated repetition at most once.
            metrics.count_drop("loop_guard")
            recent_loop_phrase = sentence
            recent_loop_at = now
        stamp = time.strftime("%H:%M:%S")
        emit(f"[{stamp}] {source_code}: {sentence}")
        put_job((sentence, ""))

    worker = threading.Thread(target=worker_loop, daemon=True, name="my2en-tts")
    worker.start()
    typed_stop = threading.Event()
    typed_thread: threading.Thread | None = None
    if typed_queue is not None:

        def typed_loop() -> None:
            while not typed_stop.is_set() and not stopping():
                try:
                    item = typed_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is None:
                    return
                try:
                    text, translate_typed = item
                except (TypeError, ValueError):
                    continue
                text = " ".join(str(text or "").split())
                if not text or stopping():
                    continue
                if translate_typed:
                    # Same path as a final transcript (source language text).
                    stamp = time.strftime("%H:%M:%S")
                    emit(f"[{stamp}] {source_code}: {text}")
                    put_job((text, "", True, False))
                elif callable(getattr(translator, "translate_raw", None)):
                    # Robots mode ("ဘာသာပြန်" OFF): the typed text goes straight
                    # to the LLM without the inbound translator.
                    stamp = time.strftime("%H:%M:%S")
                    emit(f"[{stamp}] {source_code}: {text}")
                    put_job((text, "", True, True))
                else:
                    # Typed in the output language: speak it as-is.
                    put_job(("", text, True, False))

        typed_thread = threading.Thread(
            target=typed_loop, daemon=True, name="typed-text"
        )
        typed_thread.start()
    segmenter = StreamingSegmenter()
    last_partial = ""
    unchanged = 0.0
    utterance_sec = 0.0
    # End-of-utterance detection: an utterance is finalized when the audio has
    # paused (VAD) and the transcript has settled (see settle_sec above).
    # Cutting at the first short silence froze a half-revised Raj tail and
    # changed the meaning, so the ASR's own settle time is respected.
    from .vad import VoiceActivityDetector, pcm_rms

    vad = VoiceActivityDetector()
    vad_carry = bytearray()
    heard_voice = False

    def audio_paused(pcm: bytes) -> bool:
        """Feed PCM to the VAD; True when speech is followed by ``pause_sec`` silence."""
        nonlocal heard_voice
        vad_carry.extend(pcm)
        while len(vad_carry) >= vad.frame_bytes:
            frame = bytes(vad_carry[: vad.frame_bytes])
            del vad_carry[: vad.frame_bytes]
            voiced, _active = vad.feed(frame)
            if voiced:
                heard_voice = True
        return heard_voice and vad.silence_frames * 0.02 >= effective_pause

    def finalize_utterance() -> None:
        """Flush the current utterance as one complete chunk and reset the ASR."""
        nonlocal segmenter, last_partial, unchanged, heard_voice, utterance_sec
        finish_utterance = getattr(asr, "finish_utterance", None)
        restarted = False
        final_text = last_partial
        if callable(finish_utterance):
            try:
                refined = str(finish_utterance() or "")
                if refined.strip():
                    final_text = refined
            except Exception as exc:
                metrics.count_error("asr")
                emit(f"[{time.strftime('%H:%M:%S')}] asr error: {exc}")
            restarted = True
        if final_text and heard_voice:
            for chunk in segmenter.flush(final_text):
                enqueue(chunk)
        if restarted:
            # The ASR session starts over: its transcript is empty again.
            segmenter = StreamingSegmenter()
            last_partial = ""
        # else: the session keeps its transcript; ``segmenter.spoken`` already
        # covers the flushed text, so the same text is not emitted twice.
        unchanged = 0.0
        utterance_sec = 0.0
        heard_voice = False
        vad.silence_frames = 0
        if on_partial is not None:
            on_partial("")

    def reset_utterance_quiet() -> None:
        """Restart the ASR session and clear local state without emitting."""
        nonlocal segmenter, last_partial, unchanged, heard_voice, utterance_sec
        finish_utterance = getattr(asr, "finish_utterance", None)
        if callable(finish_utterance):
            try:
                finish_utterance()
            except Exception as exc:
                metrics.count_error("asr")
                emit(f"[{time.strftime('%H:%M:%S')}] asr error: {exc}")
        segmenter = StreamingSegmenter()
        last_partial = ""
        unchanged = 0.0
        utterance_sec = 0.0
        heard_voice = False
        vad.silence_frames = 0
        vad_carry.clear()
        if on_partial is not None:
            on_partial("")

    def discard_utterance() -> None:
        """Drop ASR text produced without any voice (silence hallucination).

        The VAD heard no voice at all in this utterance, so whatever the ASR
        returned is noise: show nothing, translate/speak nothing and restart
        the ASR session so the hallucinated text cannot accumulate in it.
        """
        metrics.count_drop("no_voice")
        reset_utterance_quiet()

    gate_open: Callable[[], bool] | None = None
    if gate is not None:
        if callable(gate):
            gate_open = lambda: bool(gate())  # noqa: E731
        else:
            gate_open = gate.is_set

    asr.start()
    stopped = False
    gate_was_open = False
    try:
        for pcm in source.frames():
            if stopping():
                stopped = True
                break
            if not pcm:
                continue
            if gate_open is not None:
                is_open = gate_open()
                if is_open and not gate_was_open:
                    # Push-to-talk pressed: start a clean ASR session so no
                    # stale audio/context from before leaks into this turn.
                    reset_utterance_quiet()
                    gate_was_open = True
                elif not is_open:
                    if gate_was_open:
                        # Released: confirm the utterance right now (no
                        # pause/settle wait); discard if no voice was heard.
                        gate_was_open = False
                        if heard_voice:
                            finalize_utterance()
                        elif last_partial.strip():
                            discard_utterance()
                        else:
                            reset_utterance_quiet()
                    # Gate closed: ignore mic audio entirely (ambient noise).
                    continue
            block_sec = len(pcm) / 2 / SAMPLE_RATE
            utterance_sec += block_sec
            paused = audio_paused(pcm)
            metrics.set_audio_level(pcm_rms(pcm), vad.noise)
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            started = time.perf_counter()
            text = asr.feed(samples)
            metrics.record_stage("asr", time.perf_counter() - started)
            if text != last_partial:
                if text.strip() and not heard_voice:
                    # VAD heard only silence in this utterance: the text is a
                    # silence hallucination -> discard it and restart the ASR.
                    discard_utterance()
                    continue
                if is_repetition_loop(text):
                    # Raj (streaming) can get stuck repeating one phrase on
                    # silence/noise: the transcript keeps changing so it never
                    # settles.  Flush a single collapsed copy and restart the
                    # ASR session instead of feeding the loop to TTS forever.
                    last_partial = text
                    finalize_utterance()
                    continue
                last_partial = text
                stable = ""
                try:
                    stable = str(getattr(asr, "stable_text", "") or "")
                except Exception:
                    stable = ""
                if emit_while_speaking:
                    for chunk in segmenter.update(text, stable):
                        enqueue(chunk)
                unchanged = 0.0
                if on_partial is not None:
                    on_partial(display_text(segmenter.pending(text)))
            else:
                unchanged += block_sec
            # Finalize only when the transcript has settled: either the audio
            # is silent and the text has been unchanged for the settle time,
            # or (noisy source where the VAD never sees silence) unchanged for
            # silence_sec.  A monologue running past max_utterance_sec is
            # finalized anyway so the ASR session never grows without bound.
            long_monologue = utterance_sec >= max_utterance_sec
            has_text = bool(last_partial.strip())
            ready = has_text or (finalize_on_pause and heard_voice)
            if ready and (
                long_monologue
                or (
                    gate_open is None
                    and (
                        (has_text and unchanged >= silence_sec)
                        or (paused and unchanged >= effective_settle)
                    )
                )
            ):
                finalize_utterance()
        stopped = stopping()
        if not stopped:
            final_text = asr.finish()
            if final_text and heard_voice:
                for chunk in segmenter.flush(final_text):
                    enqueue(chunk)
                if on_partial is not None:
                    on_partial("")
    finally:
        typed_stop.set()
        if typed_thread is not None:
            typed_thread.join(timeout=2.0)
        stopped = stopped or stopping()
        if stopped:
            # On Stop, discard queued sentences without translating/speaking.
            while True:
                try:
                    jobs.get_nowait()
                except queue.Empty:
                    break
        # Wake the worker with a sentinel.  On a normal end the sentinel goes
        # behind every queued sentence so all of them are still spoken.
        deadline = time.monotonic() + (1.0 if stopped else 30.0)
        while True:
            try:
                jobs.put(None, timeout=0.5)
                break
            except queue.Full:
                if stopped or time.monotonic() >= deadline:
                    break
        # On Stop, do not wait for slow TTS/translation work or audio drain.
        worker.join(timeout=2.0 if stopped else 120)
        if sink is not None:
            try:
                sink.close(drain=not stopped)
            except TypeError:
                try:
                    sink.close()
                except Exception:
                    pass
            except Exception:
                pass
