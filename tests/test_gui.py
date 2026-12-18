from live_subtitle import gui
from live_subtitle.cli import build_parser
from live_subtitle.gui import (
    Session,
    _web_markdown,
    build_ui,
    input_devices,
    merge_choices,
    output_devices,
    parse_mic_choice,
    parse_speaker_choice,
)


def test_session_parses_subtitle_lines():
    session = Session()
    session.add_line("[10:00:01] EN: Hello world")
    assert session.english == "Hello world"
    session.add_line("[10:00:01] MY: မင်္ဂလာပါ")
    snapshot = session.snapshot()
    assert snapshot["burmese"] == "မင်္ဂလာပါ"
    assert "EN: Hello world" in snapshot["lines"]


def test_session_new_english_clears_burmese():
    session = Session()
    session.add_line("[10:00:01] EN: one")
    session.add_line("[10:00:01] MY: တစ်")
    session.add_line("[10:00:02] EN: two")
    assert session.english == "two"
    assert session.burmese == ""


def test_web_markdown_empty_and_url():
    assert _web_markdown("") == ""
    text = _web_markdown("http://192.168.1.5:8765/")
    assert "http://192.168.1.5:8765/" in text


def test_parser_has_gui_flag():
    assert build_parser().parse_args(["--gui"]).gui is True
    assert build_parser().parse_args([]).gui is False


def test_audio_output_defaults_to_browser_stream():
    demo = build_ui()
    config = demo.get_config_file()
    radios = {
        str(component.get("props", {}).get("label", "")): component.get("props", {})
        for component in config.get("components", [])
        if component.get("type") == "radio"
    }
    audio_radio = next(
        (props for label, props in radios.items() if "Audio output" in label), None
    )
    assert audio_radio is not None
    assert audio_radio.get("value") == "stream"


def test_build_ui_constructs():
    demo = build_ui()
    assert demo is not None


def test_single_toggle_button_instead_of_start_and_stop():
    demo = build_ui()
    config = demo.get_config_file()
    buttons = [
        str(component.get("props", {}).get("value", ""))
        for component in config.get("components", [])
        if component.get("type") == "button"
    ]
    assert any("Start" in label for label in buttons)
    assert not any("■ Stop" in label for label in buttons)
    assert len([label for label in buttons if "Start" in label or "Stop" in label]) == 1


def test_gui_has_no_file_upload():
    demo = build_ui()
    config = demo.get_config_file()
    labels = [str(component.get("props", {}).get("label", "")) for component in config.get("components", [])]
    assert not any("Audio file" in label for label in labels)
    assert not any("wav / mp3" in label for label in labels)


def test_parse_mic_choice():
    assert parse_mic_choice("default") is None
    assert parse_mic_choice(None) is None
    assert parse_mic_choice("") is None
    assert parse_mic_choice("3") == 3
    assert parse_mic_choice("bogus") is None


def test_input_devices_lists_only_inputs(monkeypatch):
    fake = [
        {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "iPhone Microphone", "max_input_channels": 1},
        {"name": "BlackHole 2ch", "max_input_channels": 2},
        {"name": "MacBook Air Microphone", "max_input_channels": 1},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    choices = input_devices()
    assert choices[0][1] == "default"
    assert [value for _, value in choices[1:]] == ["1", "2", "3"]
    assert "MacBook Air Microphone" in choices[3][0]
    assert all("Speakers" not in label for label, _ in choices)


def test_output_devices_skips_loopback_and_lists_airpods(monkeypatch):
    fake = [
        {"name": "AirPods Pro", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "Multi-Output Device", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "USB Mic", "max_input_channels": 1, "max_output_channels": 0},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    choices = output_devices()
    labels = [label for label, _ in choices]
    values = [value for _, value in choices]
    assert choices[0][1] == "auto"
    assert values == ["auto", "0", "1"]
    assert any("AirPods Pro" in label for label in labels)
    assert all("BlackHole" not in label and "Multi-Output" not in label for label in labels)
    assert all("USB Mic" not in label for label in labels)


def test_parse_speaker_choice():
    assert parse_speaker_choice("auto") == (True, None)
    assert parse_speaker_choice(None) == (True, None)
    assert parse_speaker_choice("4") == (False, 4)
    assert parse_speaker_choice("bogus") == (True, None)


def test_merge_choices_keeps_existing_value_or_falls_back():
    choices = [("Auto", "auto"), ("AirPods", "6")]
    assert merge_choices(choices, "6", "auto") == (choices, "6")
    assert merge_choices(choices, "gone", "auto") == (choices, "auto")
    assert merge_choices(choices, None, "auto") == (choices, "auto")


def test_keep_awake_uses_caffeinate(monkeypatch):
    spawned = []

    class FakeProc:
        terminated = False

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            return 0

    def fake_popen(command, **kwargs):
        spawned.append(command)
        return FakeProc()

    monkeypatch.setattr(gui.subprocess, "Popen", fake_popen)
    proc = gui.start_keep_awake()
    assert spawned == [["caffeinate", "-ims"]]
    gui.stop_keep_awake(proc)
    assert proc.terminated


def test_keep_awake_handles_missing_caffeinate(monkeypatch):
    def boom(*args, **kwargs):
        raise FileNotFoundError("caffeinate")

    monkeypatch.setattr(gui.subprocess, "Popen", boom)
    assert gui.start_keep_awake() is None
    gui.stop_keep_awake(None)


def test_refresh_reloads_devices_to_pick_up_new_airpods(monkeypatch):
    old = [{"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2}]
    new = old + [
        {"name": "Win's AirPods", "max_input_channels": 1, "max_output_channels": 0},
        {"name": "Win's AirPods", "max_input_channels": 0, "max_output_channels": 2},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: old)
    monkeypatch.setattr(gui, "reload_devices", lambda: new)
    assert all("AirPods" not in label for label, _ in output_devices())
    assert any("AirPods" in label for label, _ in output_devices(refresh=True))
    assert any("AirPods" in label for label, _ in input_devices(refresh=True))
