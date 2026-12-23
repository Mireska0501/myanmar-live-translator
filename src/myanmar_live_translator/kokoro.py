"""English text-to-speech with Kokoro-82M (MLX, voice am_liam).

Uses ``mlx_audio``'s Kokoro implementation (4-bit MLX weights) plus the
``misaki`` English G2P package.  ``espeakng-loader`` ships its own
libespeak-ng + data so no system install is needed.
"""

from __future__ import annotations

import gc
import os
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/kokoro-82m"
DEFAULT_VOICE = "am_liam"
SAMPLE_RATE = 24_000


def model_path() -> Path:
    return Path(os.environ.get("KOKORO_MODEL", str(DEFAULT_MODEL)))


def prepare_espeak() -> None:
    """Point phonemizer / espeak at the bundled espeakng-loader library."""
    try:
        import espeakng_loader

        os.environ["ESPEAK_DATA_PATH"] = espeakng_loader.get_data_path()
        espeakng_loader.make_library_available()
        from phonemizer.backend.espeak.wrapper import EspeakWrapper

        if hasattr(EspeakWrapper, "set_data_path"):
            EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    except Exception:
        pass


class KokoroSpeaker:
    """Lazy-loaded Kokoro TTS producing float32 mono 24 kHz audio."""

    def __init__(
        self,
        model_dir: str | Path | None = None,
        voice: str = DEFAULT_VOICE,
        speed: float = 1.0,
        lang_code: str = "a",
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.voice = voice
        self.speed = speed
        self.lang_code = lang_code
        self._model: Any | None = None

    def load(self) -> KokoroSpeaker:
        if self._model is not None:
            return self
        try:
            from mlx_audio.tts.utils import load_model
        except ImportError:
            # No MLX here (and no test double injected): explain why
            # instead of surfacing a bare ImportError.  On macOS the
            # ImportError is re-raised unchanged.
            if sys.platform != "darwin":
                raise RuntimeError(
                    "Kokoro-82M here is an MLX model and runs on Apple Silicon "
                    "only. On Windows use Nara Mini v1 (TTS=nara, ONNX CPU) "
                    "instead."
                ) from None
            raise
        prepare_espeak()
        os.environ.setdefault("HF_HOME", str(PROJECT_ROOT / ".cache/huggingface"))
        self._model = load_model(str(self.model_dir))
        return self

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Return (float32 mono samples, sample_rate)."""
        if not text or not text.strip():
            return np.zeros(0, dtype=np.float32), SAMPLE_RATE
        self.load()
        assert self._model is not None
        segments = list(
            self._model.generate(
                text=text,
                voice=self.voice,
                speed=self.speed,
                lang_code=self.lang_code,
            )
        )
        if not segments:
            return np.zeros(0, dtype=np.float32), SAMPLE_RATE
        chunks = [np.asarray(seg.audio).reshape(-1) for seg in segments if seg.audio is not None]
        if not chunks:
            return np.zeros(0, dtype=np.float32), SAMPLE_RATE
        audio = np.concatenate(chunks).astype(np.float32)
        rate = int(getattr(segments[0], "sample_rate", SAMPLE_RATE) or SAMPLE_RATE)
        return audio, rate

    def synthesize_stream(self, text: str) -> Any:
        """Yield (float32 mono samples, sample_rate) as each clause is generated.

        English clauses separated by punctuation are synthesized one by one so
        playback can start before the whole sentence is finished (mirrors
        Howard's streaming behaviour).
        """
        if not text or not text.strip():
            return
        self.load()
        assert self._model is not None
        clauses = [
            clause.strip()
            for clause in re.split(r"(?<=[.!?,;:])\s+", text.strip())
            if clause.strip()
        ]
        chunk_text = "\n".join(clauses) if clauses else text.strip()
        for segment in self._model.generate(
            text=chunk_text,
            voice=self.voice,
            speed=self.speed,
            lang_code=self.lang_code,
        ):
            audio = np.asarray(segment.audio).reshape(-1).astype(np.float32)
            if audio.size == 0:
                continue
            rate = int(getattr(segment, "sample_rate", SAMPLE_RATE) or SAMPLE_RATE)
            yield audio, rate

    def close(self) -> None:
        self._model = None
        try:
            import mlx.core as mx

            mx.clear_cache()
        except Exception:
            pass
        gc.collect()


class KokoroStreamSpeaker:
    """Kokoro as a PCM-bytes streaming speaker for the EN -> MY stream worker.

    ``StreamTTSWorker`` (EN -> MY pipeline) expects a speaker with ``load()``
    and ``synthesize_stream(text)`` yielding ``(int16 PCM bytes, rate)`` —
    the same interface as :class:`tts.HowardSpeaker`.  This adapter wraps
    :class:`KokoroSpeaker` so the custom-models mode can use Kokoro there too.
    """

    def __init__(self, speaker: KokoroSpeaker | None = None) -> None:
        self.speaker = speaker or KokoroSpeaker()

    def load(self) -> Any:
        return self.speaker.load()

    def synthesize_stream(self, text: str) -> Any:
        for audio, rate in self.speaker.synthesize_stream(text):
            values = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
            if values.size == 0:
                continue
            yield (values * 32767.0).astype("<i2").tobytes(), int(rate)

    def close(self) -> None:
        self.speaker.close()
