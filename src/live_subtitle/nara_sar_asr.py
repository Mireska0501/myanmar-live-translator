"""Burmese/English speech recognition with Nara SAR (YeeNyunn/nara-sar).

https://huggingface.co/YeeNyunn/nara-sar — a 325M omniASR-CTC-300M
fine-tune for Burmese, English and mixed speech.  It ships as an INT8 ONNX
acoustic graph (CPU, ~366 MB) plus a portable CTC prefix-beam decoder with
a bilingual character 6-gram language model and Burmese syllable rules.

The model is utterance-level (completed audio, ~8–10 s chunks), not a
streaming recognizer.  This wrapper buffers the utterance and re-decodes the
growing buffer every ``decode_interval`` seconds **in a background thread**
for live display only (``feed()`` never blocks on a partial decode, so the
audio/VAD loop and the pause-triggered final decode are not delayed).
``stable_text`` stays empty because partial decodes are not prefix-stable
(a later decode can rewrite earlier words; emitting them mid-utterance
duplicated audio and lost subtitles).  ``finish_utterance()`` decodes the
complete utterance at a pause (``settle_sec = 0.0``).

Model files live in ``.cache/models/nara-sar`` (override with
``NARA_SAR_MODEL``): ``onnx/acoustic.onnx``, ``language.lm``, ``sar.json``,
``sar_decoder.py``, ``sar_syllables.py``.
"""

from __future__ import annotations

import gc
import importlib.util
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/nara-sar"
SAMPLE_RATE = 16_000
MAX_CHUNK_SAMPLES = 160_000  # 10 s — matches transcribe.py / sar.json maxChunkSeconds
TOP_K = 10


def model_path() -> Path:
    return Path(os.environ.get("NARA_SAR_MODEL", str(DEFAULT_MODEL)))


def normalize(samples: np.ndarray) -> np.ndarray:
    """Zero-mean, unit-variance normalization with epsilon 1e-5 (per chunk)."""
    values = np.asarray(samples, dtype=np.float64)
    values = values - values.mean()
    return (values / math.sqrt(float(np.mean(values * values)) + 1e-5)).astype(np.float32)


def trim_trailing_silence(
    samples: np.ndarray,
    frame: int = 320,
    threshold: float = 0.01,
    pad_sec: float = 0.05,
) -> np.ndarray:
    """Drop trailing silence from an utterance before decoding.

    The pipeline keeps feeding audio (and silence) until the VAD pause
    fires, so the buffer ends with ~0.8 s of silence.  Nara SAR is sensitive
    to that tail (it can add a stray final syllable) and decodes faster
    without it.  Keeps ``pad_sec`` after the last frame above ``threshold``.
    """
    total = samples.size
    frames = total // frame
    if frames == 0:
        return samples
    rms = np.sqrt(np.mean(samples[: frames * frame].reshape(frames, frame) ** 2, axis=1))
    loud = np.where(rms > threshold)[0]
    if loud.size == 0:
        return samples
    end = min(total, int((loud[-1] + 1) * frame + pad_sec * SAMPLE_RATE))
    return samples[:end]


def chunk_bounds(samples: np.ndarray, max_samples: int = MAX_CHUNK_SAMPLES):
    """Yield ``(start, end)`` bounds of <=10 s chunks, preferring quiet splits.

    Same splitting rule as the upstream ``transcribe.py``: look for the
    lowest-energy 200 ms window near the end of the chunk and cut there.
    """
    total = len(samples)
    start = 0
    while start < total:
        end = min(start + max_samples, total)
        if end < total:
            limit, quietest = end, math.inf
            for at in range(limit - 32000, limit - 3200 + 1, 320):
                window = samples[at : at + 3200].astype(np.float64)
                energy = float(np.sum(window * window))
                if energy < quietest:
                    quietest = energy
                    end = max(start + 128000, at + 1600)
        if total - end < 4000:
            end = total
        yield start, end
        start = end


def top_rows(logits: np.ndarray, top_k: int = TOP_K):
    """Stable top-k rows (increasing token id at ties), like transcribe.py."""
    for row in logits:
        ids = np.argsort(-row, kind="stable")[:top_k]
        yield [(int(index), float(row[index])) for index in ids]


def _load_decoder_module(model_dir: Path) -> Any:
    """Import ``sar_decoder.py`` (and its ``sar_syllables``) from model_dir."""
    decoder_path = model_dir / "sar_decoder.py"
    syllables_path = model_dir / "sar_syllables.py"
    if not decoder_path.exists():
        raise FileNotFoundError(f"Nara SAR decoder not found: {decoder_path}")
    if not syllables_path.exists():
        raise FileNotFoundError(f"Nara SAR syllable rules not found: {syllables_path}")

    def load(name: str, path: Path) -> Any:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    load("sar_syllables", syllables_path)
    return load("sar_decoder", decoder_path)


class NaraSarASR:
    """Streaming-style wrapper around Nara SAR (ONNX CPU + LM beam decoder).

    ``feed()`` appends 16 kHz mono float32 audio to the current utterance and
    schedules a background re-decode of the buffer every ``decode_interval``
    seconds (``0`` disables partial decodes); the partial transcript is for
    live display only and is updated asynchronously (see
    :meth:`wait_until_decoded`).  A slow decode stretches the next interval
    (2.5x the last decode time) so partial decoding never saturates the CPU.
    ``finish_utterance()`` decodes the complete utterance and resets for the
    next one.  ``decoder`` (optional) replaces the neural model with any
    callable ``samples -> text``; used by the unit tests.
    """

    # The model is utterance-level and partial decodes are not prefix-stable
    # (a later decode may rewrite earlier words), so nothing is cut/translated
    # while speaking: the whole utterance is decoded at the pause.
    settle_sec = 0.0
    emit_while_speaking = False
    # Partial decode is asynchronous, so a short utterance may end before any
    # preview text exists: let the pipeline finalize at a VAD pause whenever
    # voice was heard (no need to wait for the first partial decode).
    finalize_on_pause = True
    # Its output is already punctuated; 0.6 s of silence closes a sentence and
    # saves 0.2 s compared with the pipeline's 0.8 s default.
    pause_sec = 0.6

    def __init__(
        self,
        model_dir: str | Path | None = None,
        precision: str = "int8",
        threads: int = 4,
        decode_interval: float = 1.0,
        min_audio_sec: float = 0.25,
        max_buffer_sec: float = 30.0,
        decoder: Callable[[np.ndarray], str] | None = None,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.precision = "fp32" if str(precision).lower() == "fp32" else "int8"
        self.threads = max(1, min(32, int(threads)))
        self.decode_interval = float(decode_interval)
        self.min_audio_sec = float(min_audio_sec)
        self.max_buffer_sec = float(max_buffer_sec)
        self._decoder = decoder
        self._owns_decoder = decoder is None
        self._session: Any | None = None
        self._sar_decoder: Any | None = None
        self._wake = threading.Condition()
        self._thread: threading.Thread | None = None
        self._closed = False
        self._generation = 0
        self._pending: tuple[np.ndarray, int] | None = None
        self._decoding = False
        self._error: BaseException | None = None
        self._buffer = np.zeros(0, dtype=np.float32)
        self._seen = 0
        self._last_decode_seen = 0
        self._last_decode_sec = 0.0
        self._text = ""

    # ------------------------------------------------------------------ load
    def load(self) -> NaraSarASR:
        if self._decoder is not None:
            return self
        import onnxruntime as ort

        model_dir = self.model_dir
        if not (model_dir / "sar.json").exists():
            raise FileNotFoundError(f"Nara SAR config not found: {model_dir / 'sar.json'}")
        if not (model_dir / "language.lm").exists():
            raise FileNotFoundError(
                f"Nara SAR language model not found: {model_dir / 'language.lm'}"
            )
        onnx_name = "acoustic.onnx" if self.precision == "int8" else "acoustic-fp32.onnx"
        onnx_path = model_dir / "onnx" / onnx_name
        if not onnx_path.exists():
            raise FileNotFoundError(f"Nara SAR acoustic model not found: {onnx_path}")
        module = _load_decoder_module(model_dir)
        options = ort.SessionOptions()
        options.intra_op_num_threads = self.threads
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(onnx_path), options, providers=["CPUExecutionProvider"]
        )
        decoder = module.Decoder(model_dir)

        def decode(samples: np.ndarray) -> str:
            if samples.size < int(self.min_audio_sec * SAMPLE_RATE):
                return ""
            samples = trim_trailing_silence(samples)
            parts: list[str] = []
            for start, end in chunk_bounds(samples):
                values = normalize(samples[start:end])
                if not np.any(np.abs(values) > 1e-5):
                    continue
                logits = session.run(None, {"audio": values[None]})[0][0]
                if logits.ndim != 2 or not np.isfinite(logits).all():
                    raise ValueError("Nara SAR returned invalid acoustic output")
                text = str(decoder.decode(top_rows(logits)) or "").strip()
                if text:
                    parts.append(text)
            return " ".join(parts)

        self._session = session
        self._sar_decoder = decoder
        self._decoder = decode
        return self

    # -------------------------------------------------------------- streaming
    def start(self) -> NaraSarASR:
        self.load()
        self._closed = False
        self._reset()
        with self._wake:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._worker, daemon=True, name="nara-sar-decode"
                )
                self._thread.start()
        return self

    @property
    def text(self) -> str:
        return self._text

    @property
    def stable_text(self) -> str:
        # Partial decodes are for display only: they can be rewritten by a
        # later decode, so they must not be emitted/translated mid-utterance.
        return ""

    def _reset(self) -> None:
        with self._wake:
            self._buffer = np.zeros(0, dtype=np.float32)
            self._seen = 0
            self._last_decode_seen = 0
            self._last_decode_sec = 0.0
            self._text = ""
            self._pending = None
            self._generation += 1
            self._wake.notify_all()

    def _decode(self, samples: np.ndarray) -> str:
        if self._decoder is None:
            raise RuntimeError("NaraSarASR.start() must be called before feed()")
        return " ".join(str(self._decoder(samples) or "").split())

    def _worker(self) -> None:
        """Background partial decoder: decodes the latest submitted snapshot."""
        while True:
            with self._wake:
                while self._pending is None and not self._closed:
                    self._wake.wait()
                if self._closed:
                    return
                snapshot, end_seen = self._pending
                self._pending = None
                generation = self._generation
                self._decoding = True
            started = time.perf_counter()
            text: str | None = None
            error: BaseException | None = None
            try:
                text = self._decode(snapshot)
            except Exception as exc:  # surfaced once from feed()
                error = exc
            elapsed = time.perf_counter() - started
            with self._wake:
                self._decoding = False
                if generation == self._generation:
                    if error is not None:
                        self._error = error
                    elif text is not None:
                        self._text = text
                        self._last_decode_seen = end_seen
                        self._last_decode_sec = elapsed
                self._wake.notify_all()

    def wait_until_decoded(self, timeout: float = 5.0) -> str:
        """Block until queued/in-flight partial decodes finish; return text."""
        deadline = time.monotonic() + timeout
        with self._wake:
            while self._pending is not None or self._decoding:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._wake.wait(remaining)
            return self._text

    def feed(self, samples: np.ndarray) -> str:
        """Feed float32 mono 16 kHz samples; returns the transcript so far.

        Never blocks on a decode: the partial re-decode of the growing buffer
        runs in a background thread and updates :attr:`text` asynchronously.
        """
        if self._decoder is None:
            raise RuntimeError("NaraSarASR.start() must be called before feed()")
        chunk = np.asarray(samples, dtype=np.float32).reshape(-1)
        with self._wake:
            error = self._error
            self._error = None
            if chunk.size:
                self._buffer = (
                    np.concatenate([self._buffer, chunk])
                    if self._buffer.size
                    else chunk.copy()
                )
                self._seen += chunk.size
                limit = int(self.max_buffer_sec * SAMPLE_RATE)
                if self._buffer.size > limit:
                    dropped = self._buffer.size - limit
                    self._buffer = self._buffer[dropped:]
            # Re-decode the growing buffer every decode_interval seconds for
            # the live partial display only; a slow decode stretches the next
            # interval (2.5x) so partial decoding stays below ~30% of the CPU.
            if self.decode_interval > 0:
                step = int(
                    max(self.decode_interval, self._last_decode_sec * 2.5)
                    * SAMPLE_RATE
                )
            else:
                step = 0
            min_samples = int(self.min_audio_sec * SAMPLE_RATE)
            worker_alive = self._thread is not None and self._thread.is_alive()
            if (
                step > 0
                and worker_alive
                and self._pending is None
                and not self._decoding
                and self._buffer.size >= min_samples
                and self._seen - self._last_decode_seen >= step
            ):
                self._pending = (self._buffer.copy(), self._seen)
                self._wake.notify_all()
            text = self._text
        if error is not None:
            raise error
        return text

    def finish_utterance(self) -> str:
        """Decode the complete utterance and reset for the next one."""
        if self._decoder is None:
            self._reset()
            return ""
        with self._wake:
            self._pending = None
            while self._decoding:
                self._wake.wait()
            snapshot = self._buffer.copy() if self._buffer.size else None
            already = self._seen == self._last_decode_seen and bool(self._text)
            reuse_text = self._text
            self._generation += 1
        try:
            if snapshot is None or snapshot.size == 0:
                text = ""
            elif already:
                text = reuse_text
            else:
                text = self._decode(snapshot)
        finally:
            self._reset()
        return text

    def finish(self) -> str:
        """Flush the last words and return the final transcript."""
        return self.finish_utterance()

    def close(self) -> None:
        with self._wake:
            self._closed = True
            self._pending = None
            self._wake.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        self._thread = None
        self._reset()
        if self._sar_decoder is not None:
            try:
                self._sar_decoder.close()
            except Exception:
                pass
            self._sar_decoder = None
        self._session = None
        if self._owns_decoder:
            self._decoder = None
        gc.collect()
