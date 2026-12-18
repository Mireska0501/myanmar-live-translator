import numpy as np
import sounddevice

from live_subtitle.tts import TTSWorker, _trim, local_output_device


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
