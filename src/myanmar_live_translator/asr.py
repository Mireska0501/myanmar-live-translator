"""Local Qwen3-ASR-0.6B transcription of one utterance at a time."""

from __future__ import annotations

import tempfile
import wave
from pathlib import Path
from typing import Any

ASR_MODEL = "mlx-community/Qwen3-ASR-0.6B-8bit"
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
