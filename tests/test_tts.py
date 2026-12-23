import threading
import time

import numpy as np
import sounddevice

from myanmar_live_translator.tts import (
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


def test_local_speaker_sink_close_waits_for_queued_audio(monkeypatch):
    created = []

    class SlowStream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.writes = []
            self.closed_while_writing = False
            self.closed = False
            self._writing = False

        def start(self):
            pass

        def write(self, data):
            self._writing = True
            time.sleep(0.15)
            self.writes.append(data)
            self._writing = False

        def stop(self):
            pass

        def close(self):
            self.closed_while_writing = self._writing
            self.closed = True

    def fake_stream(**kwargs):
        stream = SlowStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 48_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=2, channels=2)
    chunk = b"\x00\x20" * 1200
    sink.write(chunk, 24_000)
    sink.write(chunk, 24_000)
    sink.close()  # must block until both chunks were written

    stream = created[0]
    assert not stream.closed_while_writing
    assert stream.closed
    assert len(stream.writes) == 2
    assert stream.writes[0].shape == (2400, 2)  # stereo frames, not raw bytes


def test_local_speaker_sink_close_without_drain_aborts_playback(monkeypatch):
    created = []

    class BlockingStream:
        def __init__(self, **kwargs):
            self.aborted = False
            self.closed = False
            self.release = threading.Event()
            self.writing = False

        def start(self):
            pass

        def write(self, data):
            self.writing = True
            self.release.wait(5)  # a long sentence is still playing

        def abort(self):
            self.aborted = True
            self.release.set()

        def stop(self):
            pass

        def close(self):
            self.closed = True

    def fake_stream(**kwargs):
        stream = BlockingStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 48_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=2, channels=2)
    chunk = b"\x00\x20" * 1200
    sink.write(chunk, 24_000)
    sink.write(chunk, 24_000)
    deadline = time.time() + 2
    while time.time() < deadline and not created[0].writing:
        time.sleep(0.01)
    started = time.time()
    sink.close(drain=False)
    assert time.time() - started < 0.5
    assert created[0].aborted
    assert created[0].closed


def test_howard_float_speaker_yields_float32_samples():
    from myanmar_live_translator.tts import HowardFloatSpeaker

    class FakeHoward:
        def __init__(self):
            self.loaded = False

        def load(self):
            self.loaded = True
            return self

        def synthesize_stream(self, text):
            yield np.array([16384, -16384], dtype="<i2").tobytes(), 24000

    fake = FakeHoward()
    speaker = HowardFloatSpeaker(fake)
    speaker.load()
    assert fake.loaded
    chunks = list(speaker.synthesize_stream("Hello."))
    assert len(chunks) == 1
    audio, rate = chunks[0]
    assert rate == 24000
    assert audio.dtype == np.float32
    assert audio.tolist() == [0.5, -0.5]


def test_local_speaker_sink_drops_oldest_when_backlog_exceeds_limit(monkeypatch):
    created = []
    release = threading.Event()

    class BlockingStream:
        def __init__(self, **kwargs):
            self.writes = 0
            self.writing = False

        def start(self):
            pass

        def write(self, data):
            self.writing = True
            release.wait(5)
            self.writes += 1

        def stop(self):
            pass

        def close(self):
            pass

    def fake_stream(**kwargs):
        stream = BlockingStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 24_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=2, channels=1)
    sink.MAX_BACKLOG_SEC = 0.1
    chunk = b"\x00\x20" * 1200  # 0.05 s at 24 kHz
    sink.write(chunk, 24_000)
    deadline = time.time() + 2
    while time.time() < deadline and not created[0].writing:
        time.sleep(0.01)
    assert created[0].writing
    for _ in range(10):
        sink.write(chunk, 24_000)
    release.set()
    sink.close()
    # 1 in-flight chunk + at most 2 queued (0.1 s backlog), not all 11.
    assert 1 <= created[0].writes <= 3


def test_local_speaker_sink_drops_oldest_when_backlog_exceeds_limit(monkeypatch):
    created = []
    release = threading.Event()

    class BlockingStream:
        def __init__(self, **kwargs):
            self.writes = 0
            self.writing = False

        def start(self):
            pass

        def write(self, data):
            self.writing = True
            release.wait(5)
            self.writes += 1

        def stop(self):
            pass

        def close(self):
            pass

    def fake_stream(**kwargs):
        stream = BlockingStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 24_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=2, channels=1)
    sink.MAX_BACKLOG_SEC = 0.1
    chunk = b"\x00\x20" * 1200  # 0.05 s at 24 kHz
    sink.write(chunk, 24_000)
    deadline = time.time() + 2
    while time.time() < deadline and not created[0].writing:
        time.sleep(0.01)
    assert created[0].writing
    for _ in range(10):
        sink.write(chunk, 24_000)
    release.set()
    sink.close()
    # 1 in-flight chunk + at most 2 queued (0.1 s backlog), not all 11.
    assert 1 <= created[0].writes <= 3


def test_local_speaker_sink_keeps_a_long_streaming_reply(monkeypatch):
    """Nara synthesizes a whole long reply faster than real time, so 20 s+
    of audio is queued in one burst.  The default backlog limit must keep
    every chunk: dropping queued clauses skips speech on the speaker while
    the hub stream (avatar lip-sync) still has them, which puts the lips
    seconds out of sync with the voice."""
    from myanmar_live_translator import metrics

    metrics.reset()
    created = []
    release = threading.Event()
    writing = threading.Event()

    class BlockingStream:
        def __init__(self, **kwargs):
            self.writes = 0

        def start(self):
            pass

        def write(self, data):
            writing.set()
            release.wait(5)
            self.writes += 1

        def stop(self):
            pass

        def close(self):
            pass

    def fake_stream(**kwargs):
        stream = BlockingStream(**kwargs)
        created.append(stream)
        return stream

    monkeypatch.setattr(
        sounddevice, "query_devices", lambda device, kind: {"default_samplerate": 24_000}
    )
    monkeypatch.setattr(sounddevice, "OutputStream", fake_stream)

    sink = LocalSpeakerSink(device=2, channels=1)
    chunk = b"\x00\x20" * (24_000 * 3)  # 3 s at 24 kHz
    sink.write(chunk, 24_000)
    assert writing.wait(2)
    for _ in range(9):
        sink.write(chunk, 24_000)
    release.set()
    sink.close()
    assert metrics.snapshot()["drops"].get("speaker_backlog", 0) == 0
    # 1 in-flight chunk + the other 9 queued: the whole 30 s reply plays.
    assert created[0].writes == 10
