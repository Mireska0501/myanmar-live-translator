"""Streaming Burmese speech recognition with Raj-0.6B (MLX).

Raj-0.6B is a Qwen3-ASR-0.6B fine-tune for Burmese + Burmese-English
code-switching.  Its MLX weights run through the ``mlx-qwen3-asr`` runtime,
which supports real streaming: audio is fed in small PCM blocks and the
transcript is updated in place with a stable prefix.
"""

from __future__ import annotations

import gc
import os
import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/raj-0.6b-mlx/mlx"
SAMPLE_RATE = 16_000


def model_path() -> Path:
    return Path(os.environ.get("RAJ_MLX_MODEL", str(DEFAULT_MODEL)))


def clear_mlx_cache() -> None:
    try:
        import mlx.core as mx

        mx.clear_cache()
    except Exception:
        pass


class RajStreamingASR:
    """Wraps one ``mlx_qwen3_asr.Session`` as a streaming recognizer."""

    # Raj keeps re-decoding its tail for ~1.5 s after speech ends, so the
    # pipeline waits this long (with the audio paused) before finalizing.
    settle_sec = 1.5
    emit_while_speaking = True

    def __init__(
        self,
        model_dir: str | Path | None = None,
        chunk_size_sec: float = 1.0,
        language: str | None = None,
    ) -> None:
        self.model_dir = str(Path(model_dir) if model_dir is not None else model_path())
        self.chunk_size_sec = chunk_size_sec
        self.language = language
        self._session: object | None = None
        self._state: object | None = None

    def load(self) -> RajStreamingASR:
        if self._session is None:
            try:
                from mlx_qwen3_asr import Session
            except ImportError:
                # No MLX here (and no test double injected): explain why
                # instead of surfacing a bare ImportError.  On macOS the
                # ImportError is re-raised unchanged.
                if sys.platform != "darwin":
                    raise RuntimeError(
                        "Raj-0.6B needs Apple Silicon (MLX) and cannot run on "
                        "this platform. Use MY_ASR=frecoco (PyTorch CPU) or "
                        "MY_ASR=nara_sar (ONNX CPU) instead."
                    ) from None
                raise
            self._session = Session(self.model_dir)
        return self

    def start(self) -> RajStreamingASR:
        self.load()
        assert self._session is not None
        self._state = self._session.init_streaming(  # type: ignore[attr-defined]
            chunk_size_sec=self.chunk_size_sec,
            language=self.language,
        )
        return self

    @property
    def text(self) -> str:
        if self._state is None:
            return ""
        return str(getattr(self._state, "text", ""))

    @property
    def stable_text(self) -> str:
        """Prefix of ``text`` that the streaming decoder will not rewrite."""
        if self._state is None:
            return ""
        return str(getattr(self._state, "stable_text", "") or "")

    def feed(self, pcm: np.ndarray) -> str:
        """Feed float32 mono 16 kHz samples; returns the full transcript so far."""
        if self._state is None or self._session is None:
            raise RuntimeError("RajStreamingASR.start() must be called before feed()")
        samples = np.asarray(pcm, dtype=np.float32).reshape(-1)
        if samples.size == 0:
            return self.text
        self._state = self._session.feed_audio(samples, self._state)  # type: ignore[attr-defined]
        return self.text

    def finish(self) -> str:
        """Flush the last words and return the final transcript."""
        if self._state is None or self._session is None:
            return ""
        state = self._session.finish_streaming(self._state)  # type: ignore[attr-defined]
        self._state = None
        return str(getattr(state, "text", ""))

    def finish_utterance(self) -> str:
        """Finalize the current utterance and start a fresh streaming session.

        Used at a pause in the audio: finishing refines the tail of the
        transcript (and adds closing punctuation), and the next utterance
        starts from an empty context so it is not merged with this one.
        """
        try:
            return self.finish()
        finally:
            self.start()

    def close(self) -> None:
        self._state = None
        self._session = None
        clear_mlx_cache()
        gc.collect()


def make_my_asr(backend: str | None = None) -> object:
    """Create the MY -> EN speech recognizer.

    Temporarily (2026-12-18) the default is freococo/myanmar_asr — a 23.8M
    Conformer that decodes an utterance in ~10–30 ms on CPU.  Set
    ``MY_ASR=raj`` to go back to the Raj-0.6B MLX streaming model, or
    ``MY_ASR=nara_sar`` to use Nara SAR (ONNX CPU, Burmese + English).
    """
    choice = (backend or os.environ.get("MY_ASR", "frecoco")).strip().lower()
    if choice in {"raj", "raj-0.6b", "qwen"}:
        # Creating the object is cheap and platform-independent; the
        # Apple Silicon requirement is enforced by RajStreamingASR.load(),
        # which raises a clear error when MLX cannot be imported.
        return RajStreamingASR()
    if choice in {"nara_sar", "nara-sar", "narasr", "sar"}:
        from .nara_sar_asr import NaraSarASR

        return NaraSarASR()
    from .freococo_asr import FrecocoASR

    return FrecocoASR()
