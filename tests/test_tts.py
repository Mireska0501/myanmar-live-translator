import time

import numpy as np
import sounddevice

from live_subtitle.tts import (
    LocalSpeakerSink,
    TTSWorker,
    _trim,
    local_output_device,
    resample_pcm,
)


class FakeSpeaker:
    def __init__(self) -> None:
        self.spoken: list[str] = []

    def load(self) -> None:
        return None

    def speak(self, text: str) -> None:
        self.spoken.append(text)


def test_worker_speaks_queued_text():
    speaker = FakeSpeaker()
    worker = TTSWorker(speaker)
    worker.start()
    worker.submit("ကောင်လေးက နာရီကို ယူသွားတယ်။")
    worker.stop(wait=True)
    assert speaker.spoken == ["ကောင်လေးက နာရီကို ယူသွားတယ်။"]


def test_trim_drops_low_level_tail_blip_and_fades_edges():
    rate = 24_000
    samples = np.zeros(rate, dtype="<i2")
    speech_end = int(0.5 * rate)
    samples[:speech_end] = (np.sin(np.arange(speech_end) / 20) * 16000).astype("<i2")
    blip_start = int(0.8 * rate)
    blip_end = int(0.85 * rate)
    samples[blip_start:blip_end] = (
        np.sin(np.arange(blip_end - blip_start) / 10) * 200
    ).astype("<i2")

    trimmed = _trim(samples, rate)
    assert len(trimmed) < rate * 0.7
    assert abs(int(trimmed[0])) < 200
    assert abs(int(trimmed[-1])) < 200


def test_local_output_device_skips_blackhole_and_multi_output(monkeypatch):
    devices = [
        {"name": "BlackHole 2ch", "max_output_channels": 2},
        {"name": "Multi-Output Device", "max_output_channels": 2},
        {"name": "MacBook Air Speakers", "max_output_channels": 2},
    ]
    monkeypatch.setattr(sounddevice, "query_devices", lambda: devices)
    assert local_output_device() == 2


def test_worker_drops_oldest_when_full():
    speaker = FakeSpeaker()
    worker = TTSWorker(speaker, max_queue=1)
    worker.start()
    worker.submit("one")
    worker.submit("two")
    worker.stop(wait=True)
    assert "two" in speaker.spoken


def test_resample_pcm_scales_sample_count():
    pcm = b"\x00\x20" * 1200  # 1200 samples
    up = resample_pcm(pcm, 24_000, 48_000)
    down = resample_pcm(pcm, 48_000, 24_000)
    assert len(up) == 2400 * 2
    assert len(down) == 600 * 2
    assert resample_pcm(pcm, 24_000, 24_000) == pcm


def test_local_speaker_sink_keeps_one_stream_and_resamples(monkeypatch):
    created = []

    class FakeStream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.writes = []
            self.started = False
            self.closed = False

        def start(self):
            self.started = True

        def write(self, data):
            # sounddevice int16 OutputStream rejects raw bytes; must be an int16 array.
            assert isinstance(data, np.ndarray) and data.dtype == np.int16
            self.writes.append(data.tobytes())

        def stop(self):
            pass

        def close(self):
            self.closed = True

    def fake_stream(**kwargs):
        stream = FakeStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 48_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=6)
    chunk = b"\x00\x20" * 1200  # 1200 samples @ 24 kHz
    sink.write(chunk, 24_000)
    sink.write(chunk, 24_000)
    deadline = time.time() + 2
    while time.time() < deadline:
        if created and sum(len(w) for w in created[0].writes) >= 9600:
            break
        time.sleep(0.02)
    sink.close()
    sink.write(chunk, 24_000)  # ignored after close

    assert len(created) == 1  # one persistent stream, no reopen per chunk
    stream = created[0]
    assert stream.kwargs["device"] == 6
    assert stream.kwargs["samplerate"] == 48_000
    assert stream.kwargs["latency"] == "high"
    assert stream.started and stream.closed
    assert sum(len(w) for w in stream.writes) == 9600  # 2 chunks * 2400 samples * 2 bytes
