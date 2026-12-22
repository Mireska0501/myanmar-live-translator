import math

from myanmar_live_translator import metrics
from myanmar_live_translator.gui import build_ui
from myanmar_live_translator.tts import LocalSpeakerSink
from myanmar_live_translator.web import PAGE, StreamTTSWorker


def test_record_stage_tracks_last_average_and_count():
    metrics.reset()
    metrics.record_stage("asr", 0.1)
    metrics.record_stage("asr", 0.3)
    stage = metrics.snapshot()["stages"]["asr"]
    assert stage["count"] == 2
    assert stage["last"] == 0.3
    assert math.isclose(stage["avg"], 0.2)
    assert stage["max"] == 0.3


def test_record_stage_keeps_a_bounded_window():
    metrics.reset()
    for _ in range(100):
        metrics.record_stage("translate", 0.02)
    stage = metrics.snapshot()["stages"]["translate"]
    assert stage["count"] == 100
    assert math.isclose(stage["avg"], 0.02)


def test_record_stage_ignores_invalid_values():
    metrics.reset()
    metrics.record_stage("asr", -1.0)
    metrics.record_stage("asr", math.nan)
    metrics.record_stage("asr", math.inf)
    assert metrics.snapshot()["stages"] == {}


def test_drops_are_labelled_in_diagnostics():
    metrics.reset()
    metrics.count_drop("tts_queue_full", 3)
    metrics.count_drop("speaker_backlog")
    text = metrics.format_text()
    assert "TTS queue 3" in text
    assert "speaker backlog 1" in text
    assert "Latency" in text


def test_audio_level_is_smoothed_and_noise_floor_recorded():
    metrics.reset()
    metrics.set_audio_level(0.0, 0.001)
    metrics.set_audio_level(0.5, 0.001)
    data = metrics.snapshot()
    assert 0.0 < data["level"] < 0.5
    assert data["noise"] > 0.0


def test_gauges_errors_and_p95_in_advanced_text():
    metrics.reset()
    for value in (0.01, 0.02, 0.03, 0.04, 0.05):
        metrics.record_stage("asr", value)
    metrics.set_gauge("tts_queue", 2)
    metrics.count_error("translate")
    data = metrics.snapshot()
    assert data["stages"]["asr"]["p95"] >= data["stages"]["asr"]["avg"]
    assert data["gauges"]["tts_queue"] == 2.0
    assert data["errors"]["translate"] == 1
    assert data["uptime_sec"] >= 0.0
    text = metrics.format_advanced_text()
    assert "ASR p95" in text
    assert "TTS queue 2.0" in text
    assert "translate 1" in text


def test_browser_backlog_drop_is_labelled():
    metrics.reset()
    metrics.count_drop("browser_backlog")
    assert "browser backlog 1" in metrics.format_text()
    assert "/drop" in PAGE


def test_memory_probe_is_nonnegative_and_safe():
    data = metrics.snapshot()
    assert data["rss_mb"] >= 0.0
    assert data["peak_mb"] >= data["rss_mb"]


def test_reset_clears_everything():
    metrics.record_stage("tts", 0.5)
    metrics.count_drop("loop_guard")
    metrics.set_audio_level(0.9)
    metrics.reset()
    data = metrics.snapshot()
    assert data["stages"] == {}
    assert data["drops"] == {}
    assert data["level"] == 0.0


def test_stream_worker_counts_dropped_sentence(monkeypatch):
    metrics.reset()

    class FakeSpeaker:
        def load(self):
            pass

    worker = StreamTTSWorker(None, FakeSpeaker())
    monkeypatch.setattr(worker, "start", lambda: None)
    for _ in range(3):
        worker.queue.put_nowait(("old", ""))
    worker.submit("new")
    assert metrics.snapshot()["drops"]["tts_queue_full"] == 1
    assert metrics.snapshot()["gauges"]["tts_queue"] == 3


def test_local_sink_counts_backlog_drops(monkeypatch):
    metrics.reset()
    sink = LocalSpeakerSink()
    monkeypatch.setattr(sink, "_start", lambda: None)
    sink._queue.put((b"\x00\x00" * 24000, 1.0))
    sink._backlog_sec = sink.MAX_BACKLOG_SEC
    sink.write(b"\x01\x00" * 24000, 24000)
    assert metrics.snapshot()["drops"]["speaker_backlog"] == 1
    assert metrics.snapshot()["gauges"]["speaker_backlog"] > 0


def test_gui_exposes_diagnostics_panel():
    demo = build_ui()
    labels = [
        str(component.get("props", {}).get("label", ""))
        for component in demo.get_config_file()["components"]
    ]
    assert any("Diagnostics" in label for label in labels)
    assert any("Advanced diagnostics" in label for label in labels)
    timer = next(f for f in demo.fns.values() if f.fn.__name__ == "refresh")
    assert len(timer.outputs) == 17


def test_advanced_panel_is_hidden_until_switch_is_on():
    demo = build_ui()
    components = demo.get_config_file()["components"]
    advanced = [
        component
        for component in components
        if "Advanced diagnostics" in str(component.get("props", {}).get("label", ""))
    ]
    box = next(item for item in advanced if item.get("type") == "textbox")
    switch = next(item for item in advanced if item.get("type") == "checkbox")
    assert box["props"].get("visible") is False
    assert switch["props"].get("value") is False
    handler = next(
        f.fn for f in demo.fns.values() if f.fn.__name__ == "on_advanced_toggle"
    )
    assert handler(True)["visible"] is True
    assert handler(False)["visible"] is False
