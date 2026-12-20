"""Energy-based voice activity detection and utterance chunking."""

from __future__ import annotations

import array
import math

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2


def pcm_rms(pcm: bytes) -> float:
    """Return RMS in 0..1 for 16-bit mono PCM."""
    if len(pcm) < BYTES_PER_SAMPLE:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // BYTES_PER_SAMPLE * BYTES_PER_SAMPLE])
    if not samples:
        return 0.0
    return math.sqrt(sum(value * value for value in samples) / len(samples)) / 32768.0


class VoiceActivityDetector:
    """Adaptive threshold VAD with hangover to avoid clipping word endings."""

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = 20,
        threshold: float = 0.003,
        noise_floor: float = 0.0005,
        noise_factor: float = 1.5,
        hangover_ms: int = 200,
    ) -> None:
        self.frame_bytes = int(sample_rate * frame_ms / 1000) * BYTES_PER_SAMPLE
        self.threshold = threshold
        self.noise = noise_floor
        self.noise_factor = noise_factor
        self.hangover = max(0, int(hangover_ms / frame_ms))
        self.silence_frames = 0

    def feed(self, frame: bytes) -> tuple[bool, bool]:
        """Return (voiced_now, active) for one frame of PCM."""
        level = pcm_rms(frame)
        if level < self.threshold:
            self.noise = 0.98 * self.noise + 0.02 * level
        effective = max(self.threshold, self.noise * self.noise_factor)
        voiced = level >= effective
        if voiced:
            self.silence_frames = 0
        else:
            self.silence_frames += 1
        return voiced, voiced or self.silence_frames <= self.hangover


class UtteranceChunker:
    """Turns a continuous PCM stream into overlapping speech chunks."""

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = 20,
        max_seconds: float = 4.0,
        min_seconds: float = 0.5,
        silence_ms: int = 350,
        overlap_ms: int = 400,
        threshold: float = 0.003,
        noise_factor: float = 1.5,
    ) -> None:
        self.detector = VoiceActivityDetector(
            sample_rate=sample_rate,
            frame_ms=frame_ms,
            threshold=threshold,
            noise_factor=noise_factor,
        )
        self.frame_bytes = self.detector.frame_bytes
        self.min_bytes = int(min_seconds * sample_rate) * BYTES_PER_SAMPLE
        self.max_bytes = int(max_seconds * sample_rate) * BYTES_PER_SAMPLE
        self.flush_bytes = int(silence_ms / 1000 * sample_rate) * BYTES_PER_SAMPLE
        self.overlap_bytes = int(overlap_ms / 1000 * sample_rate) * BYTES_PER_SAMPLE
        self.preroll_bytes = int(0.12 * sample_rate) * BYTES_PER_SAMPLE

        self._carry = bytearray()
        self._buffer = bytearray()
        self._preroll = bytearray()
        self._active = False
        self._voiced_bytes = 0

    def feed(self, pcm: bytes) -> list[bytes]:
        """Feed arbitrary PCM bytes; return zero or more complete chunks."""
        self._carry.extend(pcm)
        chunks: list[bytes] = []
        while len(self._carry) >= self.frame_bytes:
            frame = bytes(self._carry[: self.frame_bytes])
            del self._carry[: self.frame_bytes]
            voiced, active = self.detector.feed(frame)

            if voiced and not self._active:
                self._active = True
                self._buffer = bytearray(self._preroll)
                self._voiced_bytes = 0

            if self._active:
                self._buffer.extend(frame)
                if voiced:
                    self._voiced_bytes += len(frame)
                if len(self._buffer) >= self.max_bytes:
                    chunks.append(self._emit())
                elif (
                    not active
                    and self.detector.silence_frames * self.frame_bytes
                    >= self.flush_bytes
                ):
                    if self._voiced_bytes >= self.min_bytes:
                        chunks.append(self._emit())
                    else:
                        self._buffer = bytearray()
                        self._active = False
                        self._preroll = bytearray()
                        self._voiced_bytes = 0
            else:
                self._preroll.extend(frame)
                if len(self._preroll) > self.preroll_bytes:
                    del self._preroll[: len(self._preroll) - self.preroll_bytes]
        return chunks

    def flush(self) -> list[bytes]:
        """Emit a final chunk if enough speech is still buffered."""
        if self._active and self._voiced_bytes >= self.min_bytes:
            return [self._emit()]
        return []

    def reset(self) -> None:
        """Forget buffered audio (push-to-talk press starts a fresh turn)."""
        self._carry.clear()
        self._buffer.clear()
        self._preroll.clear()
        self._active = False
        self._voiced_bytes = 0
        self.detector.silence_frames = 0

    def _emit(self) -> bytes:
        chunk = bytes(self._buffer)
        self._preroll = (
            bytearray(chunk[-self.overlap_bytes :]) if self.overlap_bytes else bytearray()
        )
        self._buffer = bytearray()
        self._active = False
        self._voiced_bytes = 0
        return chunk
