import json
import time
import urllib.error
import urllib.request

import pytest

from myanmar_live_translator.cli import build_parser
from myanmar_live_translator.web import PAGE, StreamHub, StreamTTSWorker, start_server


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


def test_stream_worker_forwards_chunks_to_local_sink_without_hub():
    class FakeLocal:
        def __init__(self) -> None:
            self.chunks: list[tuple[bytes, int]] = []
            self.closed = False

        def write(self, pcm: bytes, rate: int) -> None:
            self.chunks.append((pcm, rate))

        def close(self) -> None:
            self.closed = True

    local = FakeLocal()
    worker = StreamTTSWorker(None, FakeSpeaker(), local=local)
    worker.start()
    worker.submit("မင်္ဂလာပါ")
    deadline = time.time() + 5
    while len(local.chunks) < 2 and time.time() < deadline:
        time.sleep(0.05)
    worker.stop()
    assert local.chunks == [(b"\x00\x20" * 1200, 24_000)] * 2
    assert local.closed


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
    assert "fetch('/pcm" in PAGE
    assert "AudioContext" in PAGE
    assert "<audio" not in PAGE
    assert "EventSource" not in PAGE
    assert "SagaSynthesizer" not in PAGE


def test_page_shows_spoken_subtitle():
    assert 'id="subtitle"' in PAGE
    assert "fetch('/subtitle'" in PAGE


def test_subtitle_endpoint_returns_current_spoken_text():
    hub = StreamHub()
    server = start_server(hub, host="127.0.0.1", port=0)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/subtitle", timeout=10) as response:
            assert response.headers.get_content_type() == "application/json"
            data = json.loads(response.read().decode("utf-8"))
        assert data == {"text": "", "english": "", "seq": 0}
        hub.set_text("မင်္ဂလာပါ", "Hello")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/subtitle", timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        assert data == {"text": "မင်္ဂလာပါ", "english": "Hello", "seq": 1}
    finally:
        server.shutdown()


def test_worker_publishes_spoken_text_on_first_chunk():
    hub = StreamHub()
    worker = StreamTTSWorker(hub, FakeSpeaker())
    worker.start()
    worker.submit("မင်္ဂလာပါ")
    deadline = time.time() + 5
    while hub.snapshot_text()[0] != "မင်္ဂလာပါ" and time.time() < deadline:
        time.sleep(0.05)
    worker.stop()
    assert hub.snapshot_text() == ("မင်္ဂလာပါ", 1)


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


def test_pcm_stream_rate_1_skips_speed_stage():
    # The avatar viewer's lip-sync fetches /pcm?rate=1 so the mouth follows
    # the original-speed TTS (speakers / virtual mic) even when the browser
    # stream speed slider is not 1.0 (the LAN player keeps using /pcm).
    hub = StreamHub(speed=1.25)
    server = start_server(hub, host="127.0.0.1", port=0, speed=1.25)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/pcm?rate=1", timeout=10
        ) as response:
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


def test_page_autoplays_and_recovers_from_screen_off():
    assert "start(false);\n</script>" in PAGE
    assert "wakeLock" in PAGE
    assert "captureStream" in PAGE
    assert "visibilitychange" in PAGE
    assert "scheduleRetry" in PAGE
    assert "pointerdown" in PAGE


def test_page_subtitle_is_centered_on_screen():
    assert "#subtitle{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;" in PAGE
    assert "justify-content:center" in PAGE
    assert "bottom:5vh" not in PAGE


def test_page_shows_yellow_english_line_above_burmese():
    assert 'id="sub-english"' in PAGE
    assert 'id="sub-burmese"' in PAGE
    assert "#sub-english{font-family:system-ui,sans-serif;font-size:16px" in PAGE
    assert "color:#ffd54a" in PAGE
    assert "font-size:30px" in PAGE
    assert "data.english" in PAGE


def test_page_supports_reversed_my2en_layout():
    assert "body.mode-my2en #sub-english{font-size:30px" in PAGE
    assert "body.mode-my2en #sub-burmese{font-size:16px" in PAGE
    assert '<body class="mode-__MODE__">' in PAGE


def test_root_page_uses_hub_mode_body_class():
    hub = StreamHub(mode="my2en")
    server = start_server(hub, host="127.0.0.1", port=0, mode="my2en")
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as response:
            html = response.read().decode("utf-8")
        assert '<body class="mode-my2en">' in html
        assert "__MODE__" not in html
    finally:
        hub.close()
        server.shutdown()
        server.server_close()
    hub2 = StreamHub()
    server2 = start_server(hub2, host="127.0.0.1", port=0)
    try:
        port = server2.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as response:
            html = response.read().decode("utf-8")
        assert '<body class="mode-en2my">' in html
    finally:
        hub2.close()
        server2.shutdown()
        server2.server_close()


def test_page_has_no_play_button_and_tap_anywhere_starts_audio():
    assert '<button id="go"' not in PAGE
    assert "အသံဖွင့်ရန်</button>" not in PAGE
    assert 'id="reconnect"' in PAGE
    assert "pointerdown" in PAGE
    assert "touchstart" in PAGE


def test_page_has_restart_connection_control_and_reconnect_generation():
    assert "Restart connection" in PAGE
    assert "restartConnection" in PAGE
    assert "AbortController" in PAGE
    assert "myGen !== generation" in PAGE
    assert "scheduleRetry" in PAGE


def test_hub_close_ends_active_pcm_stream():
    hub = StreamHub()
    server = start_server(hub, host="127.0.0.1", port=0)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/pcm", timeout=10) as response:
            hub.publish(b"\x00\x20" * 9600)
            assert response.read(14400) == b"\x00\x00" * 7200
            assert response.read(19200) == b"\x00\x20" * 9600
            hub.close()
            assert response.read(1024) == b""
    finally:
        hub.close()
        server.shutdown()
        server.server_close()


def test_audio_server_can_rebind_same_port_after_close():
    hub = StreamHub()
    server = start_server(hub, host="127.0.0.1", port=0)
    port = server.server_address[1]
    hub.close()
    server.shutdown()
    server.server_close()
    hub2 = StreamHub()
    server2 = start_server(hub2, host="127.0.0.1", port=port)
    try:
        assert server2.server_address[1] == port
    finally:
        hub2.close()
        server2.shutdown()
        server2.server_close()


def test_page_caps_scheduled_audio_backlog():
    assert "MAX_BACKLOG_SEC" in PAGE
    assert "dropBacklog" in PAGE
    assert "source.onended" in PAGE


def test_page_caps_scheduled_audio_backlog():
    assert "MAX_BACKLOG_SEC" in PAGE
    assert "dropBacklog" in PAGE
    assert "source.onended" in PAGE
