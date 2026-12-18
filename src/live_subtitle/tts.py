"""Local Howard 0.6B Burmese TTS sent to a dedicated output device."""

from __future__ import annotations

import os
import queue
import threading
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_DIR = PROJECT_ROOT / ".cache/models/mlx"
DEFAULT_REF_WAV = PROJECT_ROOT / ".cache/models/assets/voice-reference.wav"
REF_TEXT = (
    "မြန်မာဘာသာစကားအတွက် AI အသံပလက်ဖောင်းဖြစ်ပါတယ်။ "
    "စိတ်ချစွာအသုံးပြုနိုင်ပါတယ်။"
)
SAMPLE_RATE = 24_000


class TTSError(RuntimeError):
    """Raised when Howard TTS or its output device cannot be used."""


def model_dir() -> Path:
    return Path(os.environ.get("HOWARD_MODEL", str(DEFAULT_MODEL_DIR)))


def ref_wav() -> Path:
    return Path(os.environ.get("HOWARD_REF_WAV", str(DEFAULT_REF_WAV)))


def find_output_device(name_part: str = "airpod") -> int | None:
    """Return an output device index whose name contains ``name_part``."""
    import sounddevice as sd

    for index, info in enumerate(sd.query_devices()):
        if int(info.get("max_output_channels", 0)) > 0 and name_part.lower() in str(
            info.get("name", "")
        ).lower():
            return index
    return None


def local_output_device() -> int | None:
    """Pick a real local speaker, never the BlackHole/Multi-Output route."""
    for name in ("macbook air speakers", "built-in output", "speakers"):
        found = find_output_device(name)
        if found is not None:
            return found
    import sounddevice as sd

    for index, info in enumerate(sd.query_devices()):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        name = str(info.get("name", "")).lower()
        if "blackhole" in name or "multi-output" in name:
            continue
        return index
    return None


def _trim(samples: np.ndarray, rate: int) -> np.ndarray:
    """Keep sustained speech, drop low-level trailing blips, add 8 ms fades."""
    if samples.size == 0:
        return samples
    values = samples.astype(np.float64) / 32768.0
    window = max(1, int(0.04 * rate))
    if values.size <= window:
        return samples
    squares = np.concatenate(([0.0], np.cumsum(values * values)))
    rms = np.sqrt((squares[window:] - squares[:-window]) / window)
    threshold = max(0.01, float(np.max(rms)) * 0.06)
    active = np.flatnonzero(rms > threshold)
    if active.size == 0:
        return samples
    first = max(0, int(active[0]) - int(0.02 * rate))
    last = min(
        samples.size,
        int(active[-1]) + window + int(0.03 * rate),
    )
    trimmed = samples[first:last].astype(np.float32)
    fade = max(1, int(0.008 * rate))
    if trimmed.size > fade * 2:
        trimmed[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        trimmed[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return trimmed.astype("<i2")


class HowardSpeaker:
    """Synthesizes Burmese speech locally and plays it on one output device."""

    def __init__(self, device: int | None = None, speed: float = 1.0) -> None:
        self.device = device
        self.speed = speed
        self._model: Any | None = None

    def load(self) -> Any:
        if self._model is None:
            if not model_dir().is_dir():
                raise TTSError(f"Howard weights not found: {model_dir()}")
            if not ref_wav().exists():
                raise TTSError(f"Reference voice not found: {ref_wav()}")
            from mlx_audio.tts.utils import load_model

            self._model = load_model(str(model_dir()))
        return self._model

    def synthesize(self, text: str) -> tuple[bytes, int]:
        if not text.strip():
            return b"", SAMPLE_RATE
        model = self.load()
        results = list(
            model.generate(
                text=text,
                ref_audio=str(ref_wav()),
                ref_text=REF_TEXT,
            )
        )
        if not results:
            raise TTSError("Howard produced no audio")
        audio = results[0].audio
        values = np.asarray(audio.tolist() if hasattr(audio, "tolist") else audio, dtype=np.float32)
        rate = int(getattr(results[0], "sample_rate", SAMPLE_RATE))
        if self.speed != 1.0:
            # Only speed up (never slow below natural rate); resample by decimation.
            target = int(values.size / self.speed)
            indices = np.linspace(0, values.size - 1, target).astype(np.int64)
            values = values[indices]
        pcm = (np.clip(values, -1.0, 1.0) * 32767).astype("<i2")
        pcm = _trim(pcm, rate)
        return pcm.tobytes(), rate

    def synthesize_stream(
        self, text: str, streaming_interval: float = 0.25
    ) -> Any:
        """Yield PCM chunks as soon as Howard decodes them (no full-sentence wait)."""
        if not text.strip():
            return
        model = self.load()
        results = model.generate(
            text=text,
            ref_audio=str(ref_wav()),
            ref_text=REF_TEXT,
            stream=True,
            streaming_interval=streaming_interval,
        )
        for result in results:
            values = np.asarray(
                result.audio.tolist() if hasattr(result.audio, "tolist") else result.audio,
                dtype=np.float32,
            )
            if values.size == 0:
                continue
            rate = int(getattr(result, "sample_rate", SAMPLE_RATE))
            if self.speed != 1.0:
                target = int(values.size / self.speed)
                indices = np.linspace(0, values.size - 1, target).astype(np.int64)
                values = values[indices]
            pcm = (np.clip(values, -1.0, 1.0) * 32767).astype("<i2")
            if getattr(result, "is_final_chunk", False):
                pcm = _trim(pcm, rate)
            yield pcm.tobytes(), rate

    def speak(self, text: str) -> float:
        import sounddevice as sd

        pcm, rate = self.synthesize(text)
        if not pcm:
            return 0.0
        with sd.OutputStream(
            device=self.device,
            samplerate=rate,
            channels=1,
            dtype="int16",
        ) as stream:
            stream.write(np.frombuffer(pcm, dtype="<i2"))
        return len(pcm) / 2 / rate


class TTSWorker:
    """Background queue so subtitles keep flowing while speech is generated."""

    def __init__(self, speaker: HowardSpeaker, max_queue: int = 3) -> None:
        self.speaker = speaker
        self.queue: queue.Queue[str] = queue.Queue(maxsize=max_queue)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="tts-worker")
        self._thread.start()

    def _run(self) -> None:
        try:
            self.speaker.load()
        except Exception as exc:
            print(f"TTS unavailable: {exc}", flush=True)
            return
        while True:
            if self._stop.is_set() and self.queue.empty():
                break
            try:
                text = self.queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self.speaker.speak(text)
            except Exception as exc:
                print(f"TTS error: {exc}", flush=True)
            finally:
                self.queue.task_done()

    def submit(self, text: str) -> None:
        if not text.strip():
            return
        self.start()
        try:
            self.queue.put_nowait(text)
        except queue.Full:
            try:
                self.queue.get_nowait()
                self.queue.task_done()
            except queue.Empty:
                pass
            try:
                self.queue.put_nowait(text)
            except queue.Full:
                pass

    def stop(self, wait: bool = False, timeout: float = 90.0) -> None:
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=timeout)
