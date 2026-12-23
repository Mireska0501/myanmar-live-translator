"""Local Qwen3-ASR-0.6B transcription of one utterance at a time.

On macOS (Apple Silicon) the MLX model is used.  On Windows/Linux
:func:`make_transcriber` returns :class:`WhisperTranscriber` instead:
OpenAI Whisper (PyTorch CPU, tiny model by default) with the same
``load()`` / ``transcribe(pcm)`` interface, so the pipeline does not care
which one it got.
"""

from __future__ import annotations

import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

ASR_MODEL = "mlx-community/Qwen3-ASR-0.6B-8bit"
#: Default Whisper model on Windows/Linux: smallest model that transcribes
#: English reliably on CPU (~39 MB download).
WHISPER_MODEL = "tiny"
SAMPLE_RATE = 16_000


class Transcriber:
    """Lazily loads the MLX model and transcribes 16 kHz mono int16 PCM."""

    def __init__(
        self,
        model_name: str = ASR_MODEL,
        language: str = "English",
        chunk_duration: float = 30.0,
    ) -> None:
        self.model_name = model_name
        self.language = language
        self.chunk_duration = chunk_duration
        self._model: Any | None = None

    def load(self) -> Any:
        if self._model is None:
            from mlx_audio.stt import load

            self._model = load(self.model_name)
        return self._model

    def transcribe(self, pcm: bytes) -> str:
        if not pcm:
            return ""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chunk.wav"
            with wave.open(str(path), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(SAMPLE_RATE)
                handle.writeframes(pcm)
            result = self.load().generate(
                str(path),
                language=self.language,
                chunk_duration=self.chunk_duration,
            )

        texts: list[str] = []
        for item in getattr(result, "segments", None) or []:
            text = item.get("text", "") if isinstance(item, dict) else getattr(item, "text", "")
            if text and str(text).strip():
                texts.append(str(text).strip())
        if texts:
            return " ".join(texts)
        return str(getattr(result, "text", "") or "").strip()


class MockTranscriber:
    """For pipeline tests without loading a model."""

    def transcribe(self, pcm: bytes) -> str:
        return f"[mock] {len(pcm) // 2} samples"


_WHISPER_LANG_CODES = {"english": "en", "myanmar": "my", "burmese": "my"}


def _whisper_language(language: str) -> str:
    """Map the pipeline's language name to Whisper's ISO code."""

    name = (language or "English").strip().lower()
    if len(name) == 2:
        return name
    return _WHISPER_LANG_CODES.get(name, "en")


class WhisperTranscriber:
    """PyTorch Whisper transcription of one utterance at a time.

    The Windows/Linux replacement for the MLX Qwen3-ASR model: same
    interface as :class:`Transcriber` (``load()`` then
    ``transcribe(pcm)`` with 16 kHz mono int16 PCM).  Runs on CPU
    (``fp16=False``).  Audio is passed as a float32 numpy array, so no
    ffmpeg binary is needed for this path.
    """

    def __init__(
        self,
        model_name: str = WHISPER_MODEL,
        language: str = "English",
        chunk_duration: float = 30.0,
    ) -> None:
        self.model_name = model_name
        self.language = language
        self.chunk_duration = chunk_duration
        self._model: Any | None = None

    def load(self) -> Any:
        if self._model is None:
            import whisper

            self._model = whisper.load_model(self.model_name, device="cpu")
        return self._model

    def transcribe(self, pcm: bytes) -> str:
        if not pcm:
            return ""
        import numpy as np

        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        result = self.load().transcribe(
            audio,
            language=_whisper_language(self.language),
            fp16=False,
            verbose=False,
        )
        texts: list[str] = []
        for segment in result.get("segments", None) or []:
            text = (
                segment.get("text", "")
                if isinstance(segment, dict)
                else getattr(segment, "text", "")
            )
            if text and str(text).strip():
                texts.append(str(text).strip())
        if texts:
            return " ".join(texts)
        return str(result.get("text", "") or "").strip()


def make_transcriber(
    model_name: str | None = None,
    language: str = "English",
    chunk_duration: float = 30.0,
) -> Any:
    """Transcriber for this platform.

    MLX Qwen3-ASR on macOS; Whisper (PyTorch CPU) everywhere else.
    ``model_name`` overrides the platform default in both cases.
    """

    if sys.platform == "darwin":
        return Transcriber(
            model_name=model_name or ASR_MODEL,
            language=language,
            chunk_duration=chunk_duration,
        )
    return WhisperTranscriber(
        model_name=model_name or WHISPER_MODEL,
        language=language,
        chunk_duration=chunk_duration,
    )
