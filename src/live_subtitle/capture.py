"""Audio sources: BlackHole/system input via sounddevice, or a WAV file."""

from __future__ import annotations

import queue
import subprocess
import wave
from pathlib import Path
from typing import Iterator

SAMPLE_RATE = 16_000
BLOCK_SAMPLES = 1_600  # 100 ms
BYTES_PER_SAMPLE = 2


class AudioSource:
    """Yields 16-bit mono PCM at 16 kHz in small blocks."""

    def frames(self) -> Iterator[bytes]:
        raise NotImplementedError


class WavFileSource(AudioSource):
    """Reads any ffmpeg-readable audio into 16 kHz mono int16 PCM."""

    def __init__(
        self,
        path: str | Path,
        sample_rate: int = SAMPLE_RATE,
        block_samples: int = BLOCK_SAMPLES,
    ) -> None:
        self.path = Path(path)
        self.sample_rate = sample_rate
        self.block_bytes = block_samples * BYTES_PER_SAMPLE
        self._pcm = self._read()

    def _read(self) -> bytes:
        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-i", str(self.path),
                    "-f", "s16le", "-ac", "1", "-ar", str(self.sample_rate), "-",
                ],
                check=True,
                stdout=subprocess.PIPE,
            )
            return result.stdout
        except (FileNotFoundError, subprocess.CalledProcessError):
            with wave.open(str(self.path), "rb") as handle:
                if (
                    handle.getnchannels() != 1
                    or handle.getsampwidth() != BYTES_PER_SAMPLE
                    or handle.getframerate() != self.sample_rate
                ):
                    raise RuntimeError(
                        "WAV must be 16 kHz mono 16-bit, or install ffmpeg"
                    )
                return handle.readframes(handle.getnframes())

    def frames(self) -> Iterator[bytes]:
        for start in range(0, len(self._pcm), self.block_bytes):
            yield self._pcm[start : start + self.block_bytes]


class SoundDeviceSource(AudioSource):
    """Live capture from an input device (BlackHole loopback by default)."""

    def __init__(
        self,
        device: int | None = None,
        sample_rate: int = SAMPLE_RATE,
        block_samples: int = BLOCK_SAMPLES,
    ) -> None:
        self.device = device
        self.sample_rate = sample_rate
        self.block_samples = block_samples

    def frames(self) -> Iterator[bytes]:
        import sounddevice as sd

        queue_: queue.Queue[bytes] = queue.Queue()

        def callback(indata, frame_count, time_info, status) -> None:
            queue_.put(bytes(indata))

        with sd.InputStream(
            device=self.device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.block_samples,
            callback=callback,
        ):
            while True:
                try:
                    yield queue_.get(timeout=0.5)
                except queue.Empty:
                    continue


def list_devices() -> list[dict]:
    import sounddevice as sd

    return list(sd.query_devices())


def reload_devices() -> list[dict]:
    """Re-enumerate audio devices.

    PortAudio keeps the CoreAudio device list it saw at start-up, so AirPods /
    Bluetooth devices connected later only show up after PortAudio is
    re-initialized.  Only call this while no audio stream is open.
    """
    import sounddevice as sd

    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass
    return list_devices()


def find_device(name_part: str = "blackhole") -> int | None:
    """Return the first input device whose name contains ``name_part``."""
    for index, info in enumerate(list_devices()):
        if name_part.lower() in str(info.get("name", "")).lower():
            return index
    return None
