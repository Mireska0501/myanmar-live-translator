import time
import urllib.error
import urllib.request

import pytest

from live_subtitle.cli import build_parser
from live_subtitle.web import PAGE, StreamHub, StreamTTSWorker, start_server


class FakeSpeaker:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def load(self) -> None:
        return None

    def synthesize(self, text: str) -> tuple[bytes, int]:
        self.texts.append(text)
        return b"\x00\x20" * 2400, 24_000

    def synthesize_stream(self, text: str, streaming_interval: float = 0.45):
        self.texts.append(text)
        yield b"\x00\x20" * 1200, 24_000
        yield b"\x00\x20" * 1200, 24_000


def test_stream_worker_publishes_pcm():
    hub = StreamHub()
    subscriber = hub.subscribe()
    subscriber.get_nowait()  # initial silence
    speaker = FakeSpeaker()
    worker = StreamTTSWorker(hub, speaker)
    worker.start()
    worker.submit("မင်္ဂလာပါ")
    worker.stop()
    deadline = time.time() + 5
    while subscriber.empty() and time.time() < deadline:
        time.sleep(0.05)
    assert speaker.texts == ["မင်္ဂလာပါ"]
    assert subscriber.get_nowait() == b"\x00\x20" * 1200
    assert subscriber.get_nowait() == b"\x00\x20" * 1200


def test_worker_publishes_chunks_before_generation_finishes():
    import threading

    release = threading.Event()

    class ChunkedSpeaker:
        def load(self) -> None:
            return None

        def synthesize_stream(self, text: str, streaming_interval: float = 0.45):
            yield b"\x01\x00" * 1200, 24_000
            release.wait(5)
            yield b"\x02\x00" * 1200, 24_000

    hub = StreamHub()
    subscriber = hub.subscribe()
    subscriber.get_nowait()  # initial silence
    worker = StreamTTSWorker(hub, ChunkedSpeaker())
    worker.start()
    worker.submit("မင်္ဂလာပါ")
    deadline = time.time() + 5
    while subscriber.empty() and time.time() < deadline:
        time.sleep(0.05)
    assert subscriber.get_nowait() == b"\x01\x00" * 1200
    release.set()
    worker.stop()


def test_web_has_only_server_audio_stream_options():
    args = build_parser().parse_args(["--web"])
    assert args.web is True
    assert not hasattr(args, "web_engine")
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--web", "--web-engine", "saga"])


def test_stream_speed_is_clamped():
    assert StreamHub(speed=1.25).speed == 1.25
    assert StreamHub(speed=5.0).speed == 2.0
    assert StreamHub(speed=0.1).speed == 0.5


def test_page_uses_low_latency_pcm_web_audio():
    assert "fetch('/pcm')" in PAGE
    assert "AudioContext" in PAGE
    assert "<audio" not in PAGE
    assert "EventSource" not in PAGE
    assert "SagaSynthesizer" not in PAGE


def test_pcm_stream_returns_raw_audio_bytes():
    hub = StreamHub(speed=1.0)
    server = start_server(hub, host="127.0.0.1", port=0)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/pcm", timeout=10) as response:
            assert response.headers.get_content_type() == "application/octet-stream"
            hub.publish(b"\x00\x20" * 9600)
            assert response.read(14400) == b"\x00\x00" * 7200
            assert response.read(1024) == b"\x00\x20" * 512
    finally:
        server.shutdown()


def test_browser_saga_routes_are_gone():
    server = start_server(StreamHub(), host="127.0.0.1", port=0)
    try:
        port = server.server_address[1]
        for path in ("/saga", "/saga/sagapyaw.mjs", "/saga/models/shoon/voice.json", "/text", "/classic"):
            with pytest.raises(urllib.error.HTTPError) as info:
                urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10)
            assert info.value.code == 404
    finally:
        server.shutdown()


def test_http_stream_returns_audio_bytes():
    hub = StreamHub()
    server = start_server(hub, host="127.0.0.1", port=0)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/stream", timeout=10) as response:
            assert response.headers.get_content_type() == "audio/mpeg"
            hub.publish(b"\x00\x20" * 9600)
            assert len(response.read(1024)) > 0
    finally:
        server.shutdown()
