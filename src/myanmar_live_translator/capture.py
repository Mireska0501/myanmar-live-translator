"""Audio sources: loopback/system input via sounddevice, or a WAV file.

On macOS the system-audio input is BlackHole.  On Windows it is VB-Audio
Cable (``CABLE Output`` input) or Stereo Mix — PortAudio has no WASAPI
loopback flag exposed through sounddevice, so a virtual cable is the
reliable route.  See WINDOWS.md for the setup.
"""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
import wave
from pathlib import Path
from typing import Iterator

from . import metrics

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

        # Bounded (~5 s of audio): if the consumer stalls (slow ASR/TTS), drop
        # the oldest blocks instead of growing the queue in RAM forever.
        queue_: queue.Queue[bytes] = queue.Queue(maxsize=50)

        def callback(indata, frame_count, time_info, status) -> None:
            block = bytes(indata)
            try:
                queue_.put_nowait(block)
            except queue.Full:
                try:
                    queue_.get_nowait()
                except queue.Empty:
                    pass
                try:
                    queue_.put_nowait(block)
                    metrics.set_gauge("capture_queue", queue_.qsize())
                except queue.Full:
                    pass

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
                    block = queue_.get(timeout=0.5)
                    metrics.set_gauge("capture_queue", queue_.qsize())
                    yield block
                except queue.Empty:
                    continue


def list_devices() -> list[dict]:
    import sounddevice as sd

    return list(sd.query_devices())


_RELOAD_LOCK = threading.Lock()


def reload_devices() -> list[dict]:
    """Re-enumerate audio devices.

    PortAudio keeps the CoreAudio device list it saw at start-up, so AirPods /
    Bluetooth devices connected later only show up after PortAudio is
    re-initialized.  Only call this while no audio stream is open.  Both-mode
    starts two pipelines at once, so serialize the PortAudio reset.
    """
    import sounddevice as sd

    with _RELOAD_LOCK:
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


VIRTUAL_OUTPUT_KEYWORDS = ("blackhole", "virtual", "loopback", "soundflower", "vb-cable")


def virtual_output_devices() -> list[tuple[int, str]]:
    """(index, name) of output devices that behave as virtual microphones."""
    result: list[tuple[int, str]] = []
    for index, info in enumerate(list_devices()):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        name = str(info.get("name", "Unknown"))
        lowered = name.lower()
        if any(keyword in lowered for keyword in VIRTUAL_OUTPUT_KEYWORDS):
            result.append((index, name))
    return result


def find_system_audio_input() -> int | None:
    """Input device carrying system audio.

    macOS: prefer BlackHole 2ch (the loopback the Multi-Output Device
    feeds).  Windows: prefer VB-Cable's ``CABLE Output`` input, then
    Stereo Mix, then any other virtual/loopback input.  Returns None when
    no such device exists.
    """

    if sys.platform == "win32":
        candidates: list[tuple[int, str]] = []
        for index, info in enumerate(list_devices()):
            if int(info.get("max_input_channels", 0)) <= 0:
                continue
            name = str(info.get("name", ""))
            lowered = name.lower()
            if any(
                keyword in lowered
                for keyword in ("cable output", "vb-cable", "stereo mix", "loopback", "virtual")
            ):
                candidates.append((index, name))
        for index, name in candidates:
            if "cable output" in name.lower():
                return index
        for index, name in candidates:
            if "stereo mix" in name.lower():
                return index
        return candidates[0][0] if candidates else None

    candidates = []
    for index, info in enumerate(list_devices()):
        if int(info.get("max_input_channels", 0)) <= 0:
            continue
        name = str(info.get("name", ""))
        if "blackhole" in name.lower():
            candidates.append((index, name))
    for index, name in candidates:
        if "2ch" in name.lower().replace(" ", ""):
            return index
    return candidates[0][0] if candidates else None


def find_virtual_output(exclude: int | None = None) -> int | None:
    """Virtual output device index, optionally skipping ``exclude``.

    Prefers BlackHole 2ch when available (the classic virtual mic), otherwise
    any other virtual device (e.g. BlackHole 16ch).
    """
    devices = [
        (index, name)
        for index, name in virtual_output_devices()
        if exclude is None or index != exclude
    ]
    for index, name in devices:
        if "2ch" in name.lower().replace(" ", ""):
            return index
    return devices[0][0] if devices else None
