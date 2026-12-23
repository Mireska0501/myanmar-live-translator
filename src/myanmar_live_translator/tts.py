"""Local Howard 0.6B Burmese TTS sent to a dedicated output device."""

from __future__ import annotations

import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from . import metrics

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
        # Never pick a virtual-cable / loopback sink as the "local speaker":
        # on Windows that is "CABLE Input (VB-Audio Virtual Cable)".
        if any(
            token in name
            for token in (
                "blackhole",
                "multi-output",
                "cable",
                "vb-cable",
                "virtual",
                "loopback",
            )
        ):
            continue
        return index
    return None


def resample_pcm(pcm: bytes, from_rate: int, to_rate: int) -> bytes:
    """Linearly resample 16-bit mono PCM to another sample rate."""
    if from_rate == to_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if samples.size == 0:
        return pcm
    count = max(1, int(round(samples.size * to_rate / from_rate)))
    indices = np.linspace(0, samples.size - 1, count)
    out = np.interp(indices, np.arange(samples.size), samples).astype(np.float32)
    return np.clip(out, -32768, 32767).astype("<i2").tobytes()


class LocalSpeakerSink:
    """Plays streaming PCM chunks on one local output device (AirPods, Bluetooth, speakers).

    A single OutputStream stays open across sentences (no open/close clicks or
    gaps), chunks are resampled to the device's native rate (Bluetooth outputs
    usually run at 48 kHz or 44.1 kHz), and a high-latency buffer keeps
    Bluetooth links from underrunning.
    """

    # Safety valve only: streaming TTS (Nara) synthesizes ~10x faster than
    # real time, so a long reply legitimately queues 20-60 s of audio at once.
    # The limit must sit well above a whole reply — dropping queued chunks
    # would skip sentences on the speaker while the hub/avatar stream keeps
    # every chunk, which puts the lips seconds out of sync with the voice.
    MAX_BACKLOG_SEC = 120.0

    def __init__(self, device: int | None = None, channels: int = 1) -> None:
        self.device = device
        self.channels = channels
        self.rate = SAMPLE_RATE
        self._stream: Any | None = None
        self._queue: queue.Queue[tuple[bytes, float] | None] = queue.Queue()
        self._backlog_sec = 0.0
        self._backlog_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._started = False
        self._closed = False
        self._lock = threading.Lock()

    def _start(self) -> None:
        with self._lock:
            if self._started or self._closed:
                return
            import sounddevice as sd

            info = sd.query_devices(self.device, "output")
            self.rate = int(info.get("default_samplerate", SAMPLE_RATE)) or SAMPLE_RATE
            self._stream = sd.OutputStream(
                device=self.device,
                samplerate=self.rate,
                channels=self.channels,
                dtype="int16",
                latency="high",
            )
            stream = self._stream
            stream.start()
            self._thread = threading.Thread(
                target=self._pump, args=(stream,), daemon=True, name="local-speaker"
            )
            self._thread.start()
            self._started = True

    def _pump(self, stream: Any) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            chunk, duration = item
            with self._backlog_lock:
                self._backlog_sec = max(0.0, self._backlog_sec - duration)
                metrics.set_gauge("speaker_backlog", self._backlog_sec)
            try:
                # OutputStream was opened with dtype="int16", so it needs an
                # int16 array, not raw bytes.
                samples = np.frombuffer(chunk, dtype="<i2")
                if self.channels > 1:
                    samples = np.repeat(samples[:, None], self.channels, axis=1)
                stream.write(samples)
            except Exception as exc:
                if not self._closed:
                    print(f"Speaker playback error: {exc}", flush=True)

    def write(self, pcm: bytes, rate: int) -> None:
        if not pcm or self._closed:
            return
        try:
            self._start()
        except Exception as exc:
            print(f"Speaker output unavailable: {exc}", flush=True)
            return
        if self._closed:
            return
        resampled = resample_pcm(pcm, rate, self.rate)
        duration = len(resampled) / 2.0 / max(1, self.rate)
        dropped_chunks = 0
        with self._backlog_lock:
            # TTS running faster than playback must not build a huge backlog
            # (memory + audio playing minutes behind): drop the oldest chunks.
            while (
                self._backlog_sec + duration > self.MAX_BACKLOG_SEC
                and not self._queue.empty()
            ):
                try:
                    dropped = self._queue.get_nowait()
                except queue.Empty:
                    break
                if dropped is not None:
                    self._backlog_sec = max(0.0, self._backlog_sec - dropped[1])
                    dropped_chunks += 1
            self._queue.put((resampled, duration))
            self._backlog_sec += duration
            metrics.set_gauge("speaker_backlog", self._backlog_sec)
        if dropped_chunks:
            metrics.count_drop("speaker_backlog", dropped_chunks)

    def close(self, drain: bool = True) -> None:
        """Close the output stream.

        ``drain=True`` (default) plays every queued chunk before closing.
        ``drain=False`` stops immediately: queued audio is discarded and the
        stream is aborted so a long sentence does not keep playing after the
        user pressed Stop.
        """
        with self._lock:
            if self._closed:
                return
            self._closed = True
            started = self._started
            self._started = False
            stream = self._stream
            self._stream = None
            thread = self._thread
            self._thread = None
        if not started:
            return
        if drain:
            self._queue.put(None)
            if thread is not None:
                # Wait until every queued chunk has been written (stream.write
                # blocks for the duration of the audio) before closing the stream.
                thread.join()
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
            return
        # Immediate stop: drop pending chunks and abort the blocking write.
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        with self._backlog_lock:
            self._backlog_sec = 0.0
        self._queue.put(None)
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass
        if thread is not None:
            thread.join(timeout=1.0)
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass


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
            try:
                from mlx_audio.tts.utils import load_model
            except ImportError:
                # No MLX here (and no test double injected): explain why
                # instead of surfacing a bare ImportError.  On macOS the
                # ImportError is re-raised unchanged.
                if sys.platform != "darwin":
                    raise TTSError(
                        "Howard 0.6B is an MLX model and runs on Apple Silicon "
                        "only. On Windows use Nara Mini v1 (TTS=nara, ONNX CPU) "
                        "instead."
                    ) from None
                raise
            if not model_dir().is_dir():
                raise TTSError(f"Howard weights not found: {model_dir()}")
            if not ref_wav().exists():
                raise TTSError(f"Reference voice not found: {ref_wav()}")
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
        target_rate = rate
        try:
            info = sd.query_devices(self.device, "output")
            target_rate = int(info.get("default_samplerate", rate)) or rate
        except Exception:
            target_rate = rate
        data = np.frombuffer(
            resample_pcm(pcm, rate, target_rate), dtype="<i2"
        )
        with sd.OutputStream(
            device=self.device,
            samplerate=target_rate,
            channels=1,
            dtype="int16",
        ) as stream:
            stream.write(data)
        return data.size / target_rate


class HowardFloatSpeaker:
    """Howard as a float32-array streaming speaker for the MY -> EN pipeline.

    ``run_my_to_en`` expects a TTS with ``synthesize_stream(text)`` yielding
    ``(float32 mono samples, rate)`` (Kokoro's interface).  This adapter wraps
    :class:`HowardSpeaker` so the custom-models mode can pick Howard for
    MY -> EN too (it will read the English text with a Burmese voice).
    """

    def __init__(self, speaker: HowardSpeaker | None = None) -> None:
        self.speaker = speaker or HowardSpeaker(device=None)

    def load(self) -> Any:
        return self.speaker.load()

    def synthesize_stream(self, text: str) -> Any:
        for pcm, rate in self.speaker.synthesize_stream(text):
            if not pcm:
                continue
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            if samples.size == 0:
                continue
            yield samples, int(rate)

    def close(self) -> None:
        self.speaker._model = None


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

    def warm(self) -> None:
        """Begin loading the voice model in the background (same as start)."""
        self.start()

    def _run(self) -> None:
        try:
            self.speaker.load()
        except Exception as exc:
            metrics.count_error("tts")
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
                started = time.perf_counter()
                self.speaker.speak(text)
                metrics.record_stage("tts", time.perf_counter() - started)
            except Exception as exc:
                metrics.count_error("tts")
                print(f"TTS error: {exc}", flush=True)
            finally:
                self.queue.task_done()

    def submit(self, text: str) -> None:
        if not text.strip():
            return
        self.start()
        try:
            self.queue.put_nowait(text)
            metrics.set_gauge("tts_queue", self.queue.qsize())
        except queue.Full:
            try:
                self.queue.get_nowait()
                self.queue.task_done()
                metrics.count_drop("tts_queue_full")
            except queue.Empty:
                pass
            try:
                self.queue.put_nowait(text)
            except queue.Full:
                metrics.count_drop("tts_queue_full")
            metrics.set_gauge("tts_queue", self.queue.qsize())

    def stop(self, wait: bool = False, timeout: float = 90.0) -> None:
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=timeout)
