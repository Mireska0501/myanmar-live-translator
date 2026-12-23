import pytest

from myanmar_live_translator import gui
from myanmar_live_translator.cli import build_parser
from myanmar_live_translator.gui import (
    Session,
    _web_markdown,
    build_ui,
    input_devices,
    merge_choices,
    output_devices,
    parse_mic_choice,
    parse_speaker_choice,
)
from myanmar_live_translator.platform_support import (
    default_en_asr_id,
    default_tts_for_target,
)

# Platform defaults (Windows/Linux port): macOS keeps the original MLX
# models; elsewhere the portable replacements are the defaults.
EN_ASR = default_en_asr_id()  # "qwen3" on macOS, "whisper" elsewhere
EN_TTS = default_tts_for_target("en")  # "kokoro" on macOS, "nara" elsewhere
MY_TTS = default_tts_for_target("my")  # "howard" on macOS, "nara" elsewhere


@pytest.fixture(autouse=True)
def _isolate_settings(tmp_path, monkeypatch):
    """Keep saved custom models / Audio output out of the real .cache dir."""
    monkeypatch.setattr(gui, "CUSTOM_MODELS_PATH", tmp_path / "custom_models.json")
    monkeypatch.setattr(gui, "OUTPUT_SETTINGS_PATH", tmp_path / "output_settings.json")
    monkeypatch.setattr(gui, "BOTH_MODELS_PATH", tmp_path / "both_models.json")
    monkeypatch.setattr(gui, "BOTH_ROUTING_PATH", tmp_path / "both_routing.json")
    monkeypatch.setattr(gui, "ROBOTS_MODELS_PATH", tmp_path / "robots_models.json")
    monkeypatch.setattr(gui, "ROBOTS_ROUTING_PATH", tmp_path / "robots_routing.json")
    monkeypatch.setattr(gui, "UI_SETTINGS_PATH", tmp_path / "ui_settings.json")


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
    groups = {
        str(component.get("props", {}).get("label", "")): component.get("props", {})
        for component in config.get("components", [])
        if component.get("type") == "checkboxgroup"
    }
    audio_group = next(
        (props for label, props in groups.items() if "Audio output" in label), None
    )
    assert audio_group is not None
    assert audio_group.get("value") == ["stream"]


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


def test_session_my2en_keeps_burmese_source_with_english_translation():
    session = Session()
    session.direction = "my2en"
    session.add_line("[10:00:01] MY: မင်္ဂလာပါ။")
    assert session.burmese == "မင်္ဂလာပါ။"
    assert session.english == ""
    session.add_line("[10:00:01] EN: Hello.")
    assert session.english == "Hello."
    assert session.burmese == "မင်္ဂလာပါ။"
    session.add_line("[10:00:02] MY: နောက်တစ်ကြောင်း")
    assert session.english == "Hello."  # English keeps growing while speaking
    assert session.burmese == "နောက်တစ်ကြောင်း"
    session.add_line("[10:00:02] EN: Next line.")
    assert session.english == "Hello. Next line."


def test_my2en_output_choices_lists_virtual_first_then_speakers(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
        {"name": "Multi-Output Device", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "USB Mic", "max_input_channels": 1, "max_output_channels": 0},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    choices = gui.my2en_output_choices()
    assert [value for _, value in choices] == ["1", "2", "0"]
    labels = [label for label, _ in choices]
    assert "BlackHole" in labels[0] and "BlackHole" in labels[1]
    assert "MacBook Air Speakers" in labels[2]
    assert all("Multi-Output" not in label for label in labels)


def test_parse_device_choice():
    assert gui.parse_device_choice("2") == 2
    assert gui.parse_device_choice(None) is None
    assert gui.parse_device_choice("bogus") is None


def test_merge_speaker_choices_are_direction_specific(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    # Speaker output is the same in every direction: real outputs + Auto.
    choices, value = gui._merge_speaker("en2my", "auto", refresh=False)
    assert value == "auto"
    assert [v for _, v in choices] == ["auto", "0"]
    choices, value = gui._merge_speaker("my2en", "auto", refresh=False)
    assert value == "auto"
    assert [v for _, v in choices] == ["auto", "0"]
    # BlackHole is never offered as a speaker output, even when excluded.
    choices, value = gui._merge_speaker("my2en", "1", refresh=False, exclude=1)
    assert value == "auto"
    assert [v for _, v in choices] == ["auto", "0"]
    # Virtual devices are a separate dropdown (virtual_only=True).
    choices, value = gui._merge_speaker("my2en", "auto", refresh=False, virtual_only=True)
    assert value == "1"
    assert [v for _, v in choices] == ["1", "2"]


def test_virtual_output_choices_lists_only_blackhole_devices(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
        {"name": "Multi-Output Device", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "USB Mic", "max_input_channels": 1, "max_output_channels": 0},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    choices = gui.virtual_output_choices()
    assert [value for _, value in choices] == ["1", "2"]
    labels = [label for label, _ in choices]
    assert all("BlackHole" in label and "virtual mic" in label for label in labels)
    assert all("Multi-Output" not in label and "Speakers" not in label for label in labels)
    # The device already used as the system-audio input is skipped.
    choices = gui.virtual_output_choices(exclude=1)
    assert [value for _, value in choices] == ["2"]
    assert "BlackHole 16ch" in choices[0][0]


def test_merge_speaker_virtual_only_keeps_or_falls_back(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    # Virtual mode never falls back to "auto" or a real speaker.
    choices, value = gui._merge_speaker("en2my", "auto", refresh=False, virtual_only=True)
    assert value == "1"
    assert [v for _, v in choices] == ["1", "2"]
    choices, value = gui._merge_speaker(
        "en2my", "auto", refresh=False, exclude=1, virtual_only=True
    )
    assert value == "2"
    assert [v for _, v in choices] == ["2"]
    # An explicit virtual device is kept.
    choices, value = gui._merge_speaker(
        "en2my", "2", refresh=False, exclude=1, virtual_only=True
    )
    assert value == "2"


def test_resolve_virtual_sink_uses_blackhole_and_rejects_input_device(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    # Mic source: BlackHole 2ch is the classic virtual mic.
    assert gui.resolve_virtual_sink(None, system_input=None) == 1
    # System-audio source: never the input device, pick BlackHole 16ch.
    assert gui.resolve_virtual_sink(None, system_input=1) == 2
    assert gui.resolve_virtual_sink(2, system_input=1) == 2
    # Explicitly choosing the system-audio input device is rejected.
    try:
        gui.resolve_virtual_sink(1, system_input=1)
    except RuntimeError as exc:
        assert "BlackHole 16ch" in str(exc)
    else:
        raise AssertionError("expected RuntimeError for input==output")


def test_resolve_virtual_sink_errors_when_no_virtual_device(monkeypatch):
    monkeypatch.setattr(
        gui,
        "list_devices",
        lambda: [{"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2}],
    )
    try:
        gui.resolve_virtual_sink(None, system_input=None)
    except RuntimeError as exc:
        assert "BlackHole" in str(exc)
    else:
        raise AssertionError("expected RuntimeError when no BlackHole is installed")


def test_audio_mode_change_shows_virtual_choices(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    demo = build_ui()
    fn = next(
        f.fn for f in demo.fns.values() if getattr(f.fn, "__name__", "") == "on_audio_mode_change"
    )
    # Virtual checked + system-audio source: virtual dropdown skips BlackHole 2ch (input).
    speaker_up, speaker_btn, virtual_up, virtual_btn = fn(
        ["virtual"], "en2my", "auto", "blackhole", "qwen3", "auto"
    )
    assert speaker_up["visible"] is False
    assert speaker_btn["visible"] is False
    assert virtual_up["visible"] is True
    assert virtual_btn["visible"] is True
    assert [value for _, value in virtual_up["choices"]] == ["2"]
    assert virtual_up["value"] == "2"
    # Virtual + microphone source may use BlackHole 2ch.
    _, _, virtual_up, _ = fn(["virtual"], "en2my", "auto", "mic", "qwen3", "auto")
    assert [value for _, value in virtual_up["choices"]] == ["1", "2"]
    assert virtual_up["value"] == "1"
    # Any combination: speakers + virtual both visible at once.
    speaker_up, speaker_btn, virtual_up, virtual_btn = fn(
        ["stream", "speakers", "virtual"], "my2en", "auto", "mic", "qwen3", "2"
    )
    assert speaker_up["visible"] is True
    assert [value for _, value in speaker_up["choices"]] == ["auto", "0"]
    assert speaker_up["value"] == "auto"
    assert virtual_up["visible"] is True
    assert virtual_up["value"] == "2"
    # Nothing checked hides both device dropdowns.
    speaker_up, speaker_btn, virtual_up, virtual_btn = fn(
        [], "en2my", "auto", "blackhole", "qwen3", "2"
    )
    assert speaker_up["visible"] is False
    assert speaker_btn["visible"] is False
    assert virtual_up["visible"] is False
    assert virtual_btn["visible"] is False


def test_audio_mode_change_saves_output_settings(tmp_path, monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: None)
    demo = build_ui()
    fn = next(
        f.fn for f in demo.fns.values() if getattr(f.fn, "__name__", "") == "on_audio_mode_change"
    )
    fn(["virtual", "speakers"], "en2my", "0", "mic", "qwen3", "2")
    assert gui.load_output_settings() == {
        "modes": ["speakers", "virtual"],
        "speaker_device": "0",
        "virtual_device": "2",
    }


def test_session_start_routes_virtual_mic_output(monkeypatch):
    session = Session()
    captured = {}

    def fake_run(*args):
        captured["args"] = args

    monkeypatch.setattr(session, "_run", fake_run)
    assert session.start(
        "blackhole",
        None,
        "virtual",
        None,
        False,
        True,
        1.25,
        direction="en2my",
        virtual_device=2,
    )
    session.thread.join(timeout=2)
    assert captured["args"][2:4] == (["virtual"], None)
    assert captured["args"][10] == 2
    # Legacy radio call (device passed in the speaker slot) still works.
    assert session.start("blackhole", None, "virtual", 2, False, True, 1.25, direction="en2my")
    session.thread.join(timeout=2)
    assert captured["args"][2:4] == (["virtual"], None)
    assert captured["args"][10] == 2


def test_session_start_routes_my2en_audio_options(monkeypatch):
    session = Session()
    captured = {}

    def fake_run(*args):
        captured["args"] = args

    monkeypatch.setattr(session, "_run", fake_run)
    assert session.start(
        "mic",
        3,
        ["stream", "speakers"],
        2,
        False,
        True,
        1.4,
        direction="my2en",
        translate=False,
    )
    session.thread.join(timeout=2)
    assert captured["args"] == (
        "mic",
        3,
        ["stream", "speakers"],
        2,
        False,
        True,
        1.4,
        "my2en",
        False,
        None,
        None,
        None,
        False,
        False,
    )
    # Legacy "both" string normalizes to stream + speakers.
    assert session.start(
        "mic", 3, "both", 2, False, True, 1.4, direction="my2en", translate=False
    )
    session.thread.join(timeout=2)
    assert captured["args"][2] == ["stream", "speakers"]
    # All three outputs at once.
    assert session.start(
        "mic",
        None,
        ["stream", "speakers", "virtual"],
        None,
        False,
        True,
        1.4,
        direction="my2en",
        translate=True,
        virtual_device=4,
    )
    session.thread.join(timeout=2)
    assert captured["args"][2] == ["stream", "speakers", "virtual"]
    assert captured["args"][10] == 4


def test_unified_ui_shows_same_audio_controls_for_both_directions():
    demo = build_ui()
    config = demo.get_config_file()
    components = config.get("components", [])
    radios = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "radio"
    }
    groups = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "checkboxgroup"
    }
    audio_group = next((p for label, p in groups.items() if "Audio output" in label), None)
    assert audio_group is not None
    assert [choice[1] for choice in audio_group.get("choices", [])] == [
        "stream",
        "speakers",
        "virtual",
    ]
    virtual_label = next(
        label for label, value in audio_group.get("choices", []) if value == "virtual"
    )
    assert "Virtual mic" in virtual_label and "BlackHole" in virtual_label
    assert audio_group.get("visible", True) is True
    source_radio = next((p for label, p in radios.items() if "Source" in label), None)
    assert source_radio is not None
    assert source_radio.get("visible", True) is True
    checkboxes = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "checkbox"
    }
    toggle = next(
        (p for label, p in checkboxes.items() if "English only" in label), None
    )
    assert toggle is not None
    assert toggle.get("visible", True) is True
    sliders = [
        c.get("props", {})
        for c in components
        if c.get("type") == "slider"
    ]
    assert any("TTS speed" in str(p.get("label", "")) and p.get("visible", True) for p in sliders)
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "dropdown"
    }
    speaker = next(
        (p for label, p in dropdowns.items() if "Speaker / Output device" in label), None
    )
    assert speaker is not None
    assert speaker.get("choices"), "speaker/output dropdown must have device choices"
    virtual = next(
        (p for label, p in dropdowns.items() if "Virtual mic device" in label), None
    )
    assert virtual is not None
    assert "BlackHole" in str(virtual.get("label", ""))


def test_session_set_partial_updates_live_burmese():
    session = Session()
    session.set_partial("မြန်မာ စကား")
    assert session.snapshot()["burmese"] == "မြန်မာ စကား"


def test_gui_has_direction_toggle_with_en2my_default():
    demo = build_ui()
    config = demo.get_config_file()
    radios = {
        str(component.get("props", {}).get("label", "")): component.get("props", {})
        for component in config.get("components", [])
        if component.get("type") == "radio"
    }
    direction_radio = next(
        (props for label, props in radios.items() if "Direction" in label), None
    )
    assert direction_radio is not None
    assert direction_radio.get("value") == "en2my"
    choices = direction_radio.get("choices", [])
    values = [choice[1] for choice in choices]
    assert "en2my" in values and "my2en" in values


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


def test_custom_direction_radio_option_and_hidden_model_group(tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "CUSTOM_MODELS_PATH", tmp_path / "custom_models.json")
    demo = build_ui()
    config = demo.get_config_file()
    components = config.get("components", [])
    direction_radio = next(
        (
            c.get("props", {})
            for c in components
            if c.get("type") == "radio"
            and "Direction" in str(c.get("props", {}).get("label", ""))
        ),
        None,
    )
    assert direction_radio is not None
    values = [choice[1] for choice in direction_radio.get("choices", [])]
    assert values == ["en2my", "my2en", "custom", "both", "robots"]
    accordions = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "accordion"
    }
    custom = next((p for label, p in accordions.items() if "Customize Models" in label), None)
    assert custom is not None
    assert custom.get("visible", True) is False
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "dropdown"
    }
    source = next((p for label, p in dropdowns.items() if label.startswith("Input language")), None)
    target = next((p for label, p in dropdowns.items() if label.startswith("Output language")), None)
    asr = next((p for label, p in dropdowns.items() if label.startswith("ASR")), None)
    translator = next((p for label, p in dropdowns.items() if label.startswith("Translator")), None)
    tts = next((p for label, p in dropdowns.items() if label.startswith("TTS")), None)
    assert source is not None and target is not None
    assert asr is not None and translator is not None and tts is not None
    # Input languages cover Qwen3's languages + မြန်မာ; output covers all 33.
    input_values = [value for _, value in source["choices"]]
    assert input_values[:2] == ["en", "my"]
    assert "ja" in input_values and "zh-hant" not in input_values
    output_values = [value for _, value in target["choices"]]
    assert "en" in output_values and "my" in output_values and "ja" in output_values
    # Default selection: English -> မြန်မာ with the models that support it.
    assert source["value"] == "en" and target["value"] == "my"
    assert [value for _, value in asr["choices"]] == ["qwen3", "whisper", "raj", "nara_sar"]
    assert asr["value"] == EN_ASR
    # Both translator models and both TTS models are offered for EN <-> MY.
    assert [value for _, value in translator["choices"]] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
        "off",
    ]
    assert [value for _, value in tts["choices"]] == ["howard", "kokoro", "nara", "off"]


def test_effective_direction_and_defaults():
    assert gui.effective_direction("custom", "qwen3") == "en2my"
    assert gui.effective_direction("custom", "frecoco") == "my2en"
    assert gui.effective_direction("custom", "raj") == "my2en"
    assert gui.effective_direction("custom", "nara_sar") == "my2en"
    assert gui.effective_direction("my2en", "qwen3") == "my2en"
    assert gui.effective_direction("en2my", "frecoco") == "en2my"
    assert gui.default_asr_for("en") == EN_ASR
    assert gui.default_asr_for("ja") == EN_ASR
    assert gui.default_asr_for("my") == "frecoco"
    assert gui.default_tts_for("en") == EN_TTS
    assert gui.default_tts_for("my") == MY_TTS
    assert gui.default_tts_for("ja") == "off"


def test_asr_choices_follow_input_language():
    assert [v for _, v in gui.asr_choices_for("en")] == ["qwen3", "whisper", "raj", "nara_sar"]
    assert [v for _, v in gui.asr_choices_for("my")] == ["frecoco", "raj", "nara_sar"]
    assert [v for _, v in gui.asr_choices_for("ja")] == ["qwen3", "whisper"]
    # Every offered input language has at least one ASR.
    for code in gui.INPUT_LANGUAGES:
        assert gui.asr_choices_for(code), code


def test_translator_choices_follow_language_pair():
    assert [v for _, v in gui.translator_choices_for("en", "my")] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
        "off",
    ]
    assert [v for _, v in gui.translator_choices_for("my", "en")] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
        "off",
    ]
    # Same language needs no translator at all.
    assert [v for _, v in gui.translator_choices_for("en", "en")] == ["none"]
    assert [v for _, v in gui.translator_choices_for("my", "my")] == ["none"]
    # MyanmarTranslator only handles English <-> Burmese.
    assert [v for _, v in gui.translator_choices_for("ja", "en")] == [
        "voxnexus",
        "off",
    ]
    assert [v for _, v in gui.translator_choices_for("my", "ja")] == [
        "voxnexus",
        "off",
    ]
    labels = [label for label, _ in gui.translator_choices_for("en", "ja")]
    assert "English → Japanese" in labels[0]


def test_resolve_custom_models_language_aware():
    # Supported combinations are kept as chosen.
    assert gui.resolve_custom_models(
        {
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "howard",
        }
    ) == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "voxnexus",
        "tts": "howard",
    }
    # Same language: no translator, voice still available.
    assert gui.resolve_custom_models(
        {
            "source": "en",
            "target": "en",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "kokoro",
        }
    ) == {
        "source": "en",
        "target": "en",
        "asr": "qwen3",
        "translator": "none",
        "tts": "kokoro",
    }
    assert gui.resolve_custom_models(
        {
            "source": "my",
            "target": "my",
            "asr": "raj",
            "translator": "off",
            "tts": "howard",
        }
    ) == {
        "source": "my",
        "target": "my",
        "asr": "raj",
        "translator": "none",
        "tts": "howard",
    }
    # An ASR that cannot handle the input language falls back to one that can.
    resolved = gui.resolve_custom_models(
        {
            "source": "en",
            "target": "my",
            "asr": "frecoco",
            "translator": "voxnexus",
            "tts": "howard",
        }
    )
    assert resolved["asr"] == EN_ASR
    resolved = gui.resolve_custom_models(
        {
            "source": "my",
            "target": "en",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "kokoro",
        }
    )
    assert resolved["asr"] == "frecoco"
    # MyanmarTranslator cannot do other language pairs -> VoxNexus instead.
    resolved = gui.resolve_custom_models(
        {
            "source": "ja",
            "target": "ko",
            "asr": "qwen3",
            "translator": "myanmar",
            "tts": "off",
        }
    )
    assert resolved["translator"] == "voxnexus"
    assert resolved["tts"] == "off"
    # Translator off forces TTS off.
    resolved = gui.resolve_custom_models(
        {
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "off",
            "tts": "howard",
        }
    )
    assert resolved["translator"] == "off" and resolved["tts"] == "off"
    # Unknown values fall back to sensible defaults.
    assert gui.resolve_custom_models(
        {"source": "bogus", "target": "bogus", "asr": "bogus", "translator": "bogus", "tts": "bogus"}
    ) == {
        "source": "en",
        "target": "my",
        "asr": EN_ASR,
        "translator": "voxnexus",
        "tts": MY_TTS,
    }
    assert gui.resolve_custom_models({}) == {
        "source": "en",
        "target": "my",
        "asr": EN_ASR,
        "translator": "voxnexus",
        "tts": MY_TTS,
    }
    # Old saved selections without source/target keep their old meaning.
    assert gui.resolve_custom_models(
        {"asr": "frecoco", "translator": "myanmar", "tts": "kokoro"}
    ) == {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro",
    }
    assert gui.resolve_custom_models(
        {"asr": "qwen3", "translator": "off", "tts": "howard"}
    ) == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "off",
        "tts": "off",
    }


def test_custom_selection_updates_dropdowns_by_language():
    state = gui.custom_selection("en", "my", "qwen3", "voxnexus", "howard")
    assert [v for _, v in state["asr_choices"]] == ["qwen3", "whisper", "raj", "nara_sar"]
    assert state["translator_value"] == "voxnexus"
    assert state["tts_value"] == "howard"
    assert state["tts_interactive"] is True
    # Same language -> translator "none", voice still selectable.
    state = gui.custom_selection("en", "en", "qwen3", "voxnexus", "kokoro")
    assert [v for _, v in state["translator_choices"]] == ["none"]
    assert state["translator_value"] == "none"
    assert state["tts_value"] == "kokoro"
    assert state["tts_interactive"] is True
    # Switching the input language offers only the ASRs for it.
    state = gui.custom_selection("my", "en", "qwen3", "voxnexus", "kokoro")
    assert [v for _, v in state["asr_choices"]] == ["frecoco", "raj", "nara_sar"]
    assert state["asr_value"] == "frecoco"
    # A pair outside EN<->MY drops MyanmarTranslator.
    state = gui.custom_selection("ja", "ko", "qwen3", "myanmar", "off")
    assert [v for _, v in state["translator_choices"]] == ["voxnexus", "off"]
    assert state["translator_value"] == "voxnexus"
    # Translator off disables TTS but keeps showing the chosen voice.
    state = gui.custom_selection("en", "my", "qwen3", "off", "howard")
    assert state["translator_value"] == "off"
    assert state["tts_value"] == "howard"
    assert state["tts_interactive"] is False
    state = gui.custom_selection("en", "my", "qwen3", "off", "off")
    assert state["tts_value"] == MY_TTS
    assert state["tts_interactive"] is False
    # TTS can still be turned off deliberately while translating.
    state = gui.custom_selection("en", "my", "qwen3", "voxnexus", "off")
    assert state["tts_value"] == "off"
    assert state["tts_interactive"] is True


def test_tts_after_target_change_follows_new_language_voice():
    assert gui.tts_after_target_change("howard", "en") == EN_TTS
    assert gui.tts_after_target_change("kokoro", "my") == MY_TTS
    assert gui.tts_after_target_change("kokoro", "ja") == "off"
    assert gui.tts_after_target_change("howard", "ja") == "off"
    assert gui.tts_after_target_change("howard", "my") == "howard"
    assert gui.tts_after_target_change("off", "en") == "off"


def test_custom_box_codes_places_english_top_burmese_bottom():
    assert gui.custom_box_codes("en", "my") == ("en", "my")
    assert gui.custom_box_codes("my", "en") == ("en", "my")
    assert gui.custom_box_codes("ja", "en") == ("en", "ja")
    assert gui.custom_box_codes("en", "ja") == ("en", "ja")
    assert gui.custom_box_codes("my", "ja") == ("ja", "my")
    assert gui.custom_box_codes("ja", "my") == ("ja", "my")
    assert gui.custom_box_codes("ja", "ko") == ("ja", "ko")
    assert gui.custom_box_codes("en", "en") == ("en", None)
    assert gui.custom_box_codes("my", "my") == ("my", None)


def test_custom_note_markdown_shows_resolved_pipeline():
    note = gui.custom_note_markdown("my", "en", "frecoco", "myanmar", "kokoro")
    assert "မြန်မာ → English" in note
    assert "freococo/myanmar_asr" in note
    assert "MyanmarTranslator-210M-Pro" in note
    assert "Kokoro am_liam" in note
    assert "⚠️" not in note and "ℹ️" not in note
    note = gui.custom_note_markdown("en", "my", "qwen3", "off", "howard")
    assert "English → မြန်မာ" in note
    assert "TTS `Off`" in note
    assert "Translator Off" in note
    note = gui.custom_note_markdown("en", "en", "qwen3", "voxnexus", "kokoro")
    assert "English → English" in note
    assert "မလိုပါ (ဘာသာတူ)" in note
    assert "ဘာသာမပြန်ဘဲ" in note


def test_custom_note_markdown_warns_on_voice_language_mismatch():
    note = gui.custom_note_markdown("en", "my", "qwen3", "voxnexus", "kokoro")
    assert "Kokoro am_liam" in note
    assert "⚠️" in note and "Howard" in note
    note = gui.custom_note_markdown("my", "en", "frecoco", "voxnexus", "howard")
    assert "Howard" in note
    assert "ℹ️" in note and "Kokoro am_liam" in note
    note = gui.custom_note_markdown("en", "ja", "qwen3", "voxnexus", "howard")
    assert "⚠️" in note and "Off" in note


def test_session_start_routes_custom_models(monkeypatch):
    session = Session()
    captured = {}

    def fake_run(*args):
        captured["args"] = args

    monkeypatch.setattr(session, "_run", fake_run)
    assert session.start(
        "mic",
        3,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "my",
            "target": "en",
            "asr": "frecoco",
            "translator": "myanmar",
            "tts": "kokoro",
        },
    )
    session.thread.join(timeout=2)
    args = captured["args"]
    assert args[7] == "custom"
    assert args[8] is True  # translate
    assert args[9] == {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro",
    }
    assert session.direction == "my2en"
    assert session.custom is True
    assert session.source_lang == "my" and session.target_lang == "en"
    assert session.box_langs == ("en", "my")


def test_session_start_custom_translator_off_disables_translate(monkeypatch):
    session = Session()
    captured = {}
    monkeypatch.setattr(session, "_run", lambda *args: captured.setdefault("args", args))
    assert session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "off",
            "tts": "howard",
        },
    )
    session.thread.join(timeout=2)
    args = captured["args"]
    assert args[4] is True  # english_only (no translation)
    assert args[8] is False  # translate
    assert args[9]["tts"] == "off"
    assert session.direction == "en2my"


def test_session_start_custom_same_language_speaks_source(monkeypatch):
    session = Session()
    captured = {}
    monkeypatch.setattr(session, "_run", lambda *args: captured.setdefault("args", args))
    assert session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "en",
            "target": "en",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "kokoro",
        },
    )
    session.thread.join(timeout=2)
    args = captured["args"]
    assert args[8] is True  # translate/speak stage on
    assert args[9]["translator"] == "none"
    assert args[9]["tts"] == "kokoro"
    assert session.direction == "en2my"
    assert session.box_langs == ("en", None)
    snap = session.snapshot()
    assert snap["top_label"] == "English"
    assert snap["bottom_label"] == "—"


def test_session_custom_lines_follow_language_boxes(monkeypatch):
    session = Session()
    monkeypatch.setattr(session, "_run", lambda *args: None)

    # English -> Japanese: English (source) top, Japanese (target) bottom.
    session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "en",
            "target": "ja",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "off",
        },
    )
    session.thread.join(timeout=2)
    assert session.box_langs == ("en", "ja")
    session.add_line("[10:00:01] EN: Hello")
    session.add_line("[10:00:01] JA: こんにちは")
    snap = session.snapshot()
    assert snap["english"] == "Hello"
    assert snap["burmese"] == "こんにちは"
    assert snap["top_label"] == "English"
    assert snap["bottom_label"] == "Japanese"
    session.set_partial("How")
    assert session.snapshot()["english"] == "How"

    # Japanese -> English: English target top, Japanese source bottom.
    session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "ja",
            "target": "en",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "kokoro",
        },
    )
    session.thread.join(timeout=2)
    assert session.box_langs == ("en", "ja")
    session.add_line("[10:00:01] JA: こんにちは")
    session.add_line("[10:00:01] EN: Hello")
    snap = session.snapshot()
    assert snap["english"] == "Hello"
    assert snap["burmese"] == "こんにちは"
    session.set_partial("こん")
    assert session.snapshot()["burmese"] == "こん"

    # Same language (my -> my): only the top box is used.
    session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "my",
            "target": "my",
            "asr": "frecoco",
            "translator": "off",
            "tts": "howard",
        },
    )
    session.thread.join(timeout=2)
    assert session.box_langs == ("my", None)
    session.add_line("[10:00:01] MY: မင်္ဂလာပါ")
    snap = session.snapshot()
    assert snap["english"] == "မင်္ဂလာပါ"
    assert snap["burmese"] == ""
    assert snap["top_label"] == "မြန်မာ"
    session.set_partial("မင်")
    assert session.snapshot()["english"] == "မင်"


def test_save_and_load_custom_models_roundtrip(tmp_path):
    path = tmp_path / "custom_models.json"
    selection = {
        "source": "my",
        "target": "en",
        "asr": "raj",
        "translator": "myanmar",
        "tts": "kokoro",
    }
    saved = gui.save_custom_models(selection, path=path)
    assert saved == selection
    assert gui.load_custom_models(path=path) == saved
    # Unknown values are normalized before saving.
    saved = gui.save_custom_models(
        {
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "bogus",
            "tts": "bogus",
        },
        path=path,
    )
    assert saved == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "voxnexus",
        "tts": MY_TTS,
    }
    assert gui.load_custom_models(path=path) == saved
    # A selection saved before the language pickers existed still loads.
    path.write_text(
        '{"asr": "frecoco", "translator": "myanmar", "tts": "kokoro"}',
        encoding="utf-8",
    )
    assert gui.load_custom_models(path=path) == {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro",
    }


def test_load_custom_models_falls_back_on_missing_or_corrupt_file(tmp_path):
    path = tmp_path / "missing.json"
    defaults = {
        "source": "en",
        "target": "my",
        "asr": EN_ASR,
        "translator": "voxnexus",
        "tts": MY_TTS,
    }
    assert gui.load_custom_models(path=path) == defaults
    path.write_text("{not json", encoding="utf-8")
    assert gui.load_custom_models(path=path) == defaults
    path.write_text("[]", encoding="utf-8")
    assert gui.load_custom_models(path=path) == defaults


def test_build_ui_restores_saved_custom_models(tmp_path, monkeypatch):
    path = tmp_path / "custom_models.json"
    gui.save_custom_models(
        {
            "source": "my",
            "target": "en",
            "asr": "raj",
            "translator": "myanmar",
            "tts": "kokoro",
        },
        path=path,
    )
    monkeypatch.setattr(gui, "CUSTOM_MODELS_PATH", path)
    demo = build_ui()
    config = demo.get_config_file()
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in config.get("components", [])
        if c.get("type") == "dropdown"
    }
    source = next(p for label, p in dropdowns.items() if label.startswith("Input language"))
    target = next(p for label, p in dropdowns.items() if label.startswith("Output language"))
    asr = next(p for label, p in dropdowns.items() if label.startswith("ASR"))
    translator = next(p for label, p in dropdowns.items() if label.startswith("Translator"))
    tts = next(p for label, p in dropdowns.items() if label.startswith("TTS"))
    assert source["value"] == "my"
    assert target["value"] == "en"
    assert asr["value"] == "raj"
    assert [value for _, value in asr["choices"]] == ["frecoco", "raj", "nara_sar"]
    assert translator["value"] == "myanmar"
    assert [value for _, value in translator["choices"]] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
        "off",
    ]
    assert tts["value"] == "kokoro"
    assert [value for _, value in tts["choices"]] == ["howard", "kokoro", "nara", "off"]
    assert tts.get("interactive", True) is True


def test_build_ui_reloads_custom_models_on_page_load(tmp_path, monkeypatch):
    path = tmp_path / "custom_models.json"
    gui.save_custom_models(
        {
            "source": "my",
            "target": "en",
            "asr": "frecoco",
            "translator": "myanmar",
            "tts": "kokoro",
        },
        path=path,
    )
    monkeypatch.setattr(gui, "CUSTOM_MODELS_PATH", path)
    demo = build_ui()
    load_fn = next(f.fn for f in demo.fns.values() if getattr(f.fn, "__name__", "") == "on_load_custom")
    assert len(next(f for f in demo.fns.values() if f.fn is load_fn).outputs) == 6
    # The page was built with the old selection; the file changed meanwhile.
    gui.save_custom_models(
        {
            "source": "ja",
            "target": "ko",
            "asr": "qwen3",
            "translator": "voxnexus",
            "tts": "off",
        },
        path=path,
    )
    source, target, asr, translator, tts, note = load_fn()
    assert source["value"] == "ja"
    assert target["value"] == "ko"
    assert asr["value"] == "qwen3"
    assert [value for _, value in asr["choices"]] == ["qwen3", "whisper"]
    assert translator["value"] == "voxnexus"
    assert [value for _, value in translator["choices"]] == ["voxnexus", "off"]
    assert tts["value"] == "off"
    assert [value for _, value in tts["choices"]] == ["howard", "kokoro", "nara", "off"]
    assert "Japanese" in note["value"] and "Korean" in note["value"]


def test_normalize_audio_modes_handles_lists_and_legacy_strings():
    assert gui.normalize_audio_modes(None) == []
    assert gui.normalize_audio_modes("") == []
    assert gui.normalize_audio_modes("off") == []
    assert gui.normalize_audio_modes([]) == []
    # Legacy radio values still map onto the checkbox modes.
    assert gui.normalize_audio_modes("both") == ["stream", "speakers"]
    assert gui.normalize_audio_modes("virtual") == ["virtual"]
    assert gui.normalize_audio_modes("speakers") == ["speakers"]
    assert gui.normalize_audio_modes("stream") == ["stream"]
    # Any combination is kept in canonical order; duplicates / unknown dropped.
    assert gui.normalize_audio_modes(["virtual", "stream"]) == ["stream", "virtual"]
    assert gui.normalize_audio_modes(["virtual", "speakers", "stream", "virtual"]) == [
        "stream",
        "speakers",
        "virtual",
    ]
    assert gui.normalize_audio_modes(["bogus", "virtual"]) == ["virtual"]


def test_audio_output_choices_have_no_both_option():
    values = [value for _, value in gui.AUDIO_OUTPUT_CHOICES]
    assert values == ["stream", "speakers", "virtual"]
    assert "both" not in values
    assert gui.DEFAULT_AUDIO_MODES == ["stream"]


class _RecordingSink:
    def __init__(self, fail_write: bool = False, no_drain: bool = False):
        self.writes: list[tuple[bytes, int]] = []
        self.closed: list[bool] = []
        self.fail_write = fail_write
        self.no_drain = no_drain

    def write(self, pcm: bytes, rate: int) -> None:
        if self.fail_write:
            raise RuntimeError("boom")
        self.writes.append((pcm, rate))

    def close(self, drain: bool = True) -> None:
        if self.no_drain:
            raise TypeError("close() takes no keyword arguments")
        self.closed.append(drain)


class _NoDrainSink(_RecordingSink):
    def close(self) -> None:  # type: ignore[override]
        self.closed.append(False)


def test_multi_sink_fans_out_and_combine_sinks():
    a = _RecordingSink()
    b = _RecordingSink()
    assert gui.combine_sinks([]) is None
    assert gui.combine_sinks([a]) is a
    sink = gui.combine_sinks([a, b])
    assert isinstance(sink, gui.MultiSink)
    sink.write(b"\x01\x02", 24000)
    assert a.writes == [(b"\x01\x02", 24000)]
    assert b.writes == [(b"\x01\x02", 24000)]
    sink.close(drain=False)
    assert a.closed == [False]
    assert b.closed == [False]
    # One failing sink does not stop the others.
    bad = _RecordingSink(fail_write=True)
    c = _RecordingSink()
    gui.MultiSink([bad, c]).write(b"\x03", 16000)
    assert c.writes == [(b"\x03", 16000)]
    # A sink whose close() takes no keyword still gets closed.
    nd = _NoDrainSink()
    gui.MultiSink([nd]).close(drain=True)
    assert nd.closed == [False]


def test_save_and_load_output_settings_roundtrip(tmp_path):
    path = tmp_path / "output_settings.json"
    saved = gui.save_output_settings(
        {
            "modes": ["virtual", "speakers"],
            "speaker_device": "0",
            "virtual_device": "2",
        },
        path=path,
    )
    assert saved == {
        "modes": ["speakers", "virtual"],
        "speaker_device": "0",
        "virtual_device": "2",
    }
    assert gui.load_output_settings(path=path) == saved
    # Nothing checked is saved as an empty list (text only).
    saved = gui.save_output_settings({"modes": [], "speaker_device": "auto"}, path=path)
    assert saved == {"modes": [], "speaker_device": "auto", "virtual_device": None}
    assert gui.load_output_settings(path=path) == saved
    # Unknown mode values are filtered before saving.
    saved = gui.save_output_settings({"modes": ["virtual", "bogus"]}, path=path)
    assert saved == {
        "modes": ["virtual"],
        "speaker_device": "auto",
        "virtual_device": None,
    }


def test_load_output_settings_defaults_on_missing_or_corrupt_file(tmp_path):
    path = tmp_path / "missing.json"
    defaults = {"modes": ["stream"], "speaker_device": "auto", "virtual_device": None}
    assert gui.load_output_settings(path=path) == defaults
    path.write_text("{not json", encoding="utf-8")
    assert gui.load_output_settings(path=path) == defaults
    path.write_text("[]", encoding="utf-8")
    assert gui.load_output_settings(path=path) == defaults
    # A file without "modes" (older format) keeps the default stream mode.
    path.write_text('{"speaker_device": "0"}', encoding="utf-8")
    assert gui.load_output_settings(path=path) == {
        "modes": ["stream"],
        "speaker_device": "0",
        "virtual_device": None,
    }


def test_build_ui_restores_saved_output_settings(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    gui.save_output_settings(
        {
            "modes": ["stream", "speakers", "virtual"],
            "speaker_device": "0",
            "virtual_device": "2",
        }
    )
    demo = build_ui()
    config = demo.get_config_file()
    components = config.get("components", [])
    groups = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "checkboxgroup"
    }
    audio_group = next(p for label, p in groups.items() if "Audio output" in label)
    assert audio_group["value"] == ["stream", "speakers", "virtual"]
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in components
        if c.get("type") == "dropdown"
    }
    speaker = next(p for label, p in dropdowns.items() if "Speaker / Output device" in label)
    assert speaker["visible"] is True
    assert speaker["value"] == "0"
    assert [value for _, value in speaker["choices"]] == ["auto", "0"]
    virtual = next(p for label, p in dropdowns.items() if "Virtual mic device" in label)
    assert virtual["visible"] is True
    assert virtual["value"] == "2"
    assert [value for _, value in virtual["choices"]] == ["2"]


def test_page_load_reloads_saved_output_settings(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    demo = build_ui()
    load_fn = next(
        f.fn for f in demo.fns.values() if getattr(f.fn, "__name__", "") == "on_load_output"
    )
    assert len(next(f for f in demo.fns.values() if f.fn is load_fn).outputs) == 5
    # The page was built with the defaults; the saved selection changed meanwhile.
    gui.save_output_settings(
        {"modes": ["speakers", "virtual"], "speaker_device": "0", "virtual_device": "2"}
    )
    modes_up, speaker_up, speaker_btn, virtual_up, virtual_btn = load_fn(
        "blackhole", "en2my", "qwen3"
    )
    assert modes_up["value"] == ["speakers", "virtual"]
    assert speaker_up["visible"] is True
    assert speaker_up["value"] == "0"
    assert [value for _, value in speaker_up["choices"]] == ["auto", "0"]
    assert speaker_btn["visible"] is True
    assert virtual_up["visible"] is True
    assert virtual_up["value"] == "2"
    assert [value for _, value in virtual_up["choices"]] == ["2"]
    assert virtual_btn["visible"] is True
    # Saved text-only (nothing checked) hides both device rows.
    gui.save_output_settings({"modes": [], "speaker_device": "0", "virtual_device": "2"})
    modes_up, speaker_up, speaker_btn, virtual_up, virtual_btn = load_fn(
        "blackhole", "en2my", "qwen3"
    )
    assert modes_up["value"] == []
    assert speaker_up["visible"] is False
    assert speaker_btn["visible"] is False
    assert virtual_up["visible"] is False
    assert virtual_btn["visible"] is False


def test_on_toggle_saves_output_settings(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls = []

    def fake_start(self, *args, **kwargs):
        calls.append((args, kwargs))
        return True

    monkeypatch.setattr(Session, "start", fake_start)
    demo = build_ui()
    fn = next(
        f.fn for f in demo.fns.values() if getattr(f.fn, "__name__", "") == "on_toggle"
    )
    assert len(next(f for f in demo.fns.values() if f.fn is fn).inputs) == 31
    result = fn(
        "en2my",
        "blackhole",
        "default",
        ["stream", "speakers", "virtual"],
        "auto",
        "2",
        False,
        True,
        1.25,
        "qwen3",
        "voxnexus",
        "howard",
        "en",
        "my",
    )
    assert len(result) == 17
    assert "Latency" in result[-2]
    assert gui.load_output_settings() == {
        "modes": ["stream", "speakers", "virtual"],
        "speaker_device": "auto",
        "virtual_device": "2",
    }
    args, kwargs = calls[-1]
    assert args[2] == ["stream", "speakers", "virtual"]
    assert args[3] == 0  # auto → local_output_device()
    assert kwargs["virtual_device"] == 2
    # Nothing checked → text only; devices ignored and saved as empty modes.
    fn(
        "en2my",
        "blackhole",
        "default",
        [],
        "0",
        "2",
        False,
        True,
        1.25,
        "qwen3",
        "voxnexus",
        "howard",
        "en",
        "my",
    )
    assert gui.load_output_settings() == {
        "modes": [],
        "speaker_device": "0",
        "virtual_device": "2",
    }
    args, kwargs = calls[-1]
    assert args[2] == []
    assert args[3] is None
    assert kwargs["virtual_device"] is None


def test_device_change_handlers_save_output_settings(monkeypatch):
    fake = [
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    ]
    monkeypatch.setattr(gui, "list_devices", lambda: fake)
    monkeypatch.setattr(gui, "reload_devices", lambda: fake)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    demo = build_ui()
    by_name = {
        getattr(f.fn, "__name__", ""): f.fn for f in demo.fns.values()
    }
    by_name["on_speaker_device_change"](["speakers"], "0", "2")
    assert gui.load_output_settings() == {
        "modes": ["speakers"],
        "speaker_device": "0",
        "virtual_device": "2",
    }
    by_name["on_virtual_device_change"](["virtual"], "0", "1")
    assert gui.load_output_settings() == {
        "modes": ["virtual"],
        "speaker_device": "0",
        "virtual_device": "1",
    }
    # Direction / source changes keep the checked modes and devices.
    updates = by_name["on_direction_change"](
        "my2en", ["speakers", "virtual"], "0", "qwen3", "voxnexus", "howard", "en", "my", "blackhole", "1"
    )
    assert len(updates) == 23
    assert updates[2]["visible"] is True and updates[2]["value"] == "0"
    # BlackHole 2ch (index 1) is the system-audio input, so virtual falls back to 16ch.
    assert updates[4]["visible"] is True and updates[4]["value"] == "2"
    updates = by_name["on_source_change"](
        "mic", "default", "my2en", "0", ["speakers", "virtual"], "qwen3", "1"
    )
    assert len(updates) == 6
    assert updates[0]["visible"] is True
    assert updates[2]["visible"] is True
    assert updates[4]["visible"] is True
    assert [value for _, value in updates[4]["choices"]] == ["1", "2"]


def test_mytranslation_translator_and_nara_tts_choices():
    # MyTranslation-300M-Base supports English <-> Burmese only.
    assert gui.translator_supports("mytranslation", "en", "my") is True
    assert gui.translator_supports("mytranslation", "my", "en") is True
    assert gui.translator_supports("mytranslation", "en", "ja") is False
    assert gui.translator_supports("mytranslation", "ja", "my") is False
    choices = gui.translator_choices_for("en", "my")
    values = [value for _, value in choices]
    assert values == ["voxnexus", "myanmar", "mytranslation", "off"]
    label = next(label for label, value in choices if value == "mytranslation")
    assert "MyTranslation-300M-Base" in label and "English" in label and "မြန်မာ" in label
    # Outside EN<->MY the model is not offered.
    assert [v for _, v in gui.translator_choices_for("ja", "en")] == ["voxnexus", "off"]
    # Nara Mini v1 (shoon) is a TTS choice for Burmese + English output.
    tts_values = [value for _, value in gui.TTS_MODEL_CHOICES]
    assert tts_values == ["howard", "kokoro", "nara", "off"]
    nara_label = next(label for label, value in gui.TTS_MODEL_CHOICES if value == "nara")
    assert "Nara Mini v1" in nara_label and "shoon" in nara_label
    assert gui.tts_supports("nara", "my") is True
    assert gui.tts_supports("nara", "en") is True
    assert gui.tts_supports("nara", "ja") is False
    assert gui.tts_supports("howard", "my") is True
    assert gui.tts_supports("kokoro", "en") is True


def test_resolve_custom_models_keeps_mytranslation_and_nara():
    assert gui.resolve_custom_models(
        {
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "mytranslation",
            "tts": "nara",
        }
    ) == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "mytranslation",
        "tts": "nara",
    }
    assert gui.resolve_custom_models(
        {
            "source": "my",
            "target": "en",
            "asr": "frecoco",
            "translator": "mytranslation",
            "tts": "nara",
        }
    ) == {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "mytranslation",
        "tts": "nara",
    }
    state = gui.custom_selection("en", "my", "qwen3", "mytranslation", "nara")
    assert state["translator_value"] == "mytranslation"
    assert state["tts_value"] == "nara"
    assert state["tts_interactive"] is True


def test_tts_after_target_change_keeps_nara_for_en_and_my():
    assert gui.tts_after_target_change("nara", "my") == "nara"
    assert gui.tts_after_target_change("nara", "en") == "nara"
    assert gui.tts_after_target_change("nara", "ja") == "off"
    assert gui.tts_after_target_change("howard", "en") == EN_TTS
    assert gui.tts_after_target_change("kokoro", "my") == MY_TTS
    assert gui.tts_after_target_change("off", "en") == "off"


def test_custom_note_mentions_new_models_and_warns_on_mismatch():
    note = gui.custom_note_markdown("en", "my", "qwen3", "mytranslation", "nara")
    assert "MyTranslation-300M-Base" in note
    assert "Nara Mini v1" in note
    assert "⚠️" not in note and "ℹ️" not in note
    note = gui.custom_note_markdown("my", "en", "frecoco", "mytranslation", "nara")
    assert "MyTranslation-300M-Base" in note and "Nara Mini v1" in note
    assert "⚠️" not in note
    # Nara cannot speak other languages.
    note = gui.custom_note_markdown("ja", "ko", "qwen3", "voxnexus", "nara")
    assert "Nara Mini v1" in note and "⚠️" in note
    # The old mismatch hints now also point at Nara.
    note = gui.custom_note_markdown("en", "my", "qwen3", "voxnexus", "kokoro")
    assert "Nara Mini v1" in note and "⚠️" in note
    note = gui.custom_note_markdown("my", "en", "frecoco", "voxnexus", "howard")
    assert "Nara Mini v1" in note and "ℹ️" in note


def test_session_start_routes_custom_new_models(monkeypatch):
    session = Session()
    captured = {}
    monkeypatch.setattr(session, "_run", lambda *args: captured.setdefault("args", args))
    assert session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "en",
            "target": "my",
            "asr": "qwen3",
            "translator": "mytranslation",
            "tts": "nara",
        },
    )
    session.thread.join(timeout=2)
    args = captured["args"]
    assert args[9]["translator"] == "mytranslation"
    assert args[9]["tts"] == "nara"
    assert session.direction == "en2my"
    assert session.custom is True

    assert session.start(
        "mic",
        None,
        "stream",
        None,
        False,
        False,
        1.25,
        direction="custom",
        models={
            "source": "my",
            "target": "en",
            "asr": "frecoco",
            "translator": "mytranslation",
            "tts": "nara",
        },
    )
    session.thread.join(timeout=2)
    args = captured["args"]
    assert args[9]["translator"] == "mytranslation"
    assert args[9]["tts"] == "nara"
    assert session.direction == "my2en"
    assert session.box_langs == ("en", "my")


_FAKE_DEVICES = [
    {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
    {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
    {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
]


def _patch_devices(monkeypatch):
    monkeypatch.setattr(gui, "list_devices", lambda: _FAKE_DEVICES)
    monkeypatch.setattr(gui, "reload_devices", lambda: _FAKE_DEVICES)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)


def _ui_handlers():
    demo = build_ui()
    return {getattr(f.fn, "__name__", ""): f.fn for f in demo.fns.values()}, demo


def test_custom_selection_is_saved_on_every_change(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()

    # Picking a TTS voice is saved immediately (no Start press needed).
    by_name["on_tts_model_change"]("nara", "en", "my", "qwen3", "myanmar")
    assert gui.load_custom_models() == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "myanmar",
        "tts": "nara",
    }

    # Changing the language pair saves the resolved selection; Nara stays for
    # English / Burmese output.
    asr_u, tr_u, tts_u, _ = by_name["on_language_change"](
        "my", "en", "qwen3", "voxnexus", "nara"
    )
    assert asr_u["value"] == "frecoco"
    assert tts_u["value"] == "nara"
    assert gui.load_custom_models() == {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "voxnexus",
        "tts": "nara",
    }

    # Translator change saves too, and keeps Nara enabled.
    tts_update, _ = by_name["on_translator_model_change"](
        "mytranslation", "nara", "my", "en", "frecoco"
    )
    assert tts_update["value"] == "nara" and tts_update["interactive"] is True
    assert gui.load_custom_models()["translator"] == "mytranslation"
    assert gui.load_custom_models()["tts"] == "nara"

    # ASR change saves too.
    by_name["on_asr_model_change"]("raj", "my", "en", "mytranslation", "nara")
    assert gui.load_custom_models() == {
        "source": "my",
        "target": "en",
        "asr": "raj",
        "translator": "mytranslation",
        "tts": "nara",
    }

    # Switching the direction radio to Customize Models saves the current
    # selection as well.
    updates = by_name["on_direction_change"](
        "custom",
        ["stream"],
        "auto",
        "qwen3",
        "mytranslation",
        "nara",
        "en",
        "my",
        "blackhole",
        "2",
    )
    assert len(updates) == 23
    assert gui.load_custom_models() == {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "mytranslation",
        "tts": "nara",
    }

    # Same-language keeps Nara; a language Nara cannot speak falls back to off.
    by_name["on_language_change"]("en", "en", "qwen3", "voxnexus", "nara")
    assert gui.load_custom_models()["tts"] == "nara"
    by_name["on_language_change"]("en", "ja", "qwen3", "voxnexus", "nara")
    assert gui.load_custom_models()["tts"] == "off"


def test_saved_custom_selection_is_restored_on_next_visit(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()
    by_name["on_language_change"]("en", "my", "qwen3", "mytranslation", "nara")

    # Next visit: a fresh page build reads the file, and on_load_custom
    # returns the same selection (TTS nara mini v1 included).
    by_name2, demo2 = _ui_handlers()
    config = demo2.get_config_file()
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in config.get("components", [])
        if c.get("type") == "dropdown"
    }
    tts_props = next(p for label, p in dropdowns.items() if label.startswith("TTS"))
    assert tts_props["value"] == "nara"
    source, target, asr, translator, tts, note = by_name2["on_load_custom"]()
    assert source["value"] == "en" and target["value"] == "my"
    assert asr["value"] == "qwen3"
    assert translator["value"] == "mytranslation"
    assert tts["value"] == "nara"
    assert "Nara Mini v1" in note["value"]


def test_custom_model_dropdowns_accept_stale_values():
    # Stale browser state (e.g. an ASR from the previous language pair) must
    # not make Gradio reject the event with "not in the list of choices".
    demo = build_ui()
    config = demo.get_config_file()
    prefixes = ["Input language", "Output language", "ASR", "Translator", "TTS"]
    found = {}
    for component in config.get("components", []):
        if component.get("type") != "dropdown":
            continue
        props = component.get("props", {})
        label = str(props.get("label", ""))
        for prefix in prefixes:
            if label.startswith(prefix):
                found[prefix] = props.get("allow_custom_value")
    assert found == {prefix: True for prefix in prefixes}


def test_custom_model_dropdowns_accept_stale_values():
    # Stale browser state (e.g. an ASR from the previous language pair) must
    # not make Gradio reject the event with "not in the list of choices".
    demo = build_ui()
    config = demo.get_config_file()
    prefixes = ["Input language", "Output language", "ASR", "Translator", "TTS"]
    found = {}
    for component in config.get("components", []):
        if component.get("type") != "dropdown":
            continue
        props = component.get("props", {})
        label = str(props.get("label", ""))
        for prefix in prefixes:
            if label.startswith(prefix):
                found[prefix] = props.get("allow_custom_value")
    assert found == {prefix: True for prefix in prefixes}


# --- Both Customize mode (EN→MY + MY→EN in parallel) -----------------------


def test_both_models_defaults_choices_and_fallbacks():
    assert gui.resolve_both_models() == {
        "en2my": {"asr": EN_ASR, "translator": "mytranslation", "tts": "nara"},
        "my2en": {"asr": "frecoco", "translator": "myanmar", "tts": EN_TTS},
    }
    resolved = gui.resolve_both_models(
        {
            "en2my": {"translator": "myanmar", "tts": "howard"},
            "my2en": {"asr": "raj", "translator": "mytranslation", "tts": "nara"},
        }
    )
    assert resolved["en2my"] == {
        "asr": EN_ASR,
        "translator": "myanmar",
        "tts": "howard",
    }
    assert resolved["my2en"] == {
        "asr": "raj",
        "translator": "mytranslation",
        "tts": "nara",
    }
    # Unsupported models fall back to the lightweight defaults.
    bad = gui.resolve_both_models(
        {
            "en2my": {"translator": "off", "tts": "kokoro"},
            "my2en": {"asr": "qwen3", "translator": "off", "tts": "howard"},
        }
    )
    assert bad == gui.resolve_both_models()
    choices = gui.both_model_choices()
    assert [v for _, v in choices["en_asr"]] == ["qwen3", "whisper"]
    assert [v for _, v in choices["en_translator"]] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
    ]
    assert [v for _, v in choices["en_tts"]] == ["howard", "nara", "off"]
    assert [v for _, v in choices["my_asr"]] == ["frecoco", "raj", "nara_sar"]
    assert [v for _, v in choices["my_translator"]] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
    ]
    assert [v for _, v in choices["my_tts"]] == ["kokoro", "nara", "off"]
    note = gui.both_note_markdown()
    assert ("Qwen3-ASR" if EN_ASR == "qwen3" else "whisper") in note
    assert "MyTranslation-300M-Base" in note
    assert "MyanmarTranslator-210M-Pro" in note
    assert "AirPods" in note


def test_save_and_load_both_models_and_routing_roundtrip(tmp_path):
    models_path = tmp_path / "both_models.json"
    routing_path = tmp_path / "both_routing.json"
    saved = gui.save_both_models(
        {
            "en2my": {"translator": "myanmar", "tts": "nara"},
            "my2en": {"asr": "raj", "translator": "myanmar", "tts": "kokoro"},
        },
        path=models_path,
    )
    assert saved["en2my"]["translator"] == "myanmar"
    assert gui.load_both_models(path=models_path) == saved
    gui.save_both_routing(
        {"mic": "3", "speaker": "0", "virtual": "2"}, path=routing_path
    )
    assert gui.load_both_routing(path=routing_path) == {
        "mic": "3",
        "speaker": "0",
        "virtual": "2",
    }
    # Missing / corrupt files fall back to defaults without raising.
    missing = tmp_path / "nope.json"
    assert gui.load_both_models(path=missing) == gui.resolve_both_models()
    assert gui.load_both_routing(path=missing) == {
        "mic": "default",
        "speaker": "auto",
        "virtual": "2",
    }
    models_path.write_text("{not json", encoding="utf-8")
    routing_path.write_text("[]", encoding="utf-8")
    assert gui.load_both_models(path=models_path) == gui.resolve_both_models()
    assert gui.load_both_routing(path=routing_path) == {
        "mic": "default",
        "speaker": "auto",
        "virtual": "2",
    }


def test_session_both_status_and_lines_are_tagged_by_leg():
    session = Session()
    session._both = True
    session.direction = "both"
    session.box_langs = ("en", "my")
    session._tls.leg = "en2my"
    session.set_status("ASR loading")
    session.set_partial("Hel")
    session.add_line("[12:00:01] EN: Hello")
    session.add_line("[12:00:02] MY: မင်္ဂလာပါ။")
    session._tls.leg = "my2en"
    session.set_status("TTS loading")
    session.set_partial("မင်္ဂလာ")
    session.add_line("[12:00:03] MY: မင်္ဂလာပါ")
    session.add_line("[12:00:04] EN: Hello there")
    session._tls.leg = None
    snap = session.snapshot()
    assert snap["status"] == "EN→MY: ASR loading · MY→EN: TTS loading"
    assert snap["lines"].splitlines() == [
        "[en2my] [12:00:01] EN: Hello",
        "[en2my] [12:00:02] MY: မင်္ဂလာပါ။",
        "[my2en] [12:00:03] MY: မင်္ဂလာပါ",
        "[my2en] [12:00:04] EN: Hello there",
    ]
    # Partial text from each leg stays in its own box.
    assert snap["english"] == "Hello there"
    assert snap["burmese"] == "မင်္ဂလာပါ"
    # Two pairs: EN→MY (other person) and MY→EN (me).
    assert snap["both_en_src"] == "Hello"
    assert snap["both_my_out"] == "မင်္ဂလာပါ။"
    assert snap["both_my_src"] == "မင်္ဂလာပါ"
    assert snap["both_en_out"] == "Hello there"


def test_session_start_both_runs_two_independent_legs(monkeypatch):
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "find_virtual_output", lambda exclude=None: 2 if exclude == 1 else 1)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[tuple[str, tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append(("en2my", args, kwargs))
        self.set_status("EN leg")
        self.add_line("[12:00:01] EN: Hello")
        self.add_line("[12:00:02] MY: မင်္ဂလာပါ")

    def fake_my(self, *args, **kwargs):
        calls.append(("my2en", args, kwargs))
        self.set_status("MY leg")
        self.add_line("[12:00:03] MY: မင်္ဂလာပါ")
        self.add_line("[12:00:04] EN: Hello there")

    monkeypatch.setattr(Session, "_run", fake_run)
    monkeypatch.setattr(Session, "_run_my2en", fake_my)
    session = Session()
    started = session.start_both(
        models={
            "en2my": {"translator": "mytranslation", "tts": "nara"},
            "my2en": {"asr": "frecoco", "translator": "myanmar", "tts": "kokoro"},
        },
        mic_device=None,
        speaker_device=0,
        virtual_device=2,
        show_window=False,
        speed=1.5,
    )
    assert started is True
    session.thread.join(timeout=5)
    assert not session.running()
    assert session._both is False
    assert session.snapshot()["status"] == "ပြီးသွားပြီ"
    by_leg = {leg: (args, kwargs) for leg, args, kwargs in calls}
    assert set(by_leg) == {"en2my", "my2en"}
    en_args, en_kwargs = by_leg["en2my"]
    assert en_args[0] == "blackhole"
    assert en_args[2] == ["speakers"]
    assert en_args[3] == 0
    assert en_kwargs["direction"] == "en2my"
    assert en_kwargs["models"] == {
        "asr": EN_ASR,
        "translator": "mytranslation",
        "tts": "nara",
    }
    assert en_kwargs["virtual_device"] is None
    my_args, my_kwargs = by_leg["my2en"]
    assert my_args[0] == "mic"
    assert my_args[1] is None
    assert my_args[2] == ["virtual"]
    assert my_kwargs["models"] == {
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro",
    }
    assert my_kwargs["virtual_device"] == 2
    # show_window=False in this call → both legs told not to open a window.
    assert en_args[5] is False
    assert my_args[4] is False
    assert my_kwargs["window_offset"] == gui.BOTH_MY2EN_WINDOW_OFFSET
    lines = session.snapshot()["lines"].splitlines()
    assert "[en2my] [12:00:01] EN: Hello" in lines
    assert "[my2en] [12:00:04] EN: Hello there" in lines


def test_session_start_both_rejects_shared_system_audio_device(monkeypatch):
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "find_virtual_output", lambda exclude=None: None)
    session = Session()
    assert session.start_both(virtual_device=None)
    session.thread.join(timeout=5)
    snap = session.snapshot()
    assert "BlackHole 16ch" in snap["error"]
    assert "error" in snap["status"]
    assert session._both is False
    # Same device for system input and virtual mic is rejected too.
    session = Session()
    assert session.start_both(virtual_device=1)
    session.thread.join(timeout=5)
    assert "BlackHole 16ch" in session.snapshot()["error"]


def test_on_toggle_both_saves_models_routing_and_starts_both(monkeypatch):
    _patch_devices(monkeypatch)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[dict] = []

    def fake_start_both(self, **kwargs):
        calls.append(kwargs)
        return True

    monkeypatch.setattr(Session, "start_both", fake_start_both)
    by_name, _ = _ui_handlers()
    result = by_name["on_toggle"](
        "both",
        "blackhole",
        "3",
        ["stream"],
        "0",
        "2",
        False,
        False,
        1.5,
        "qwen3",
        "voxnexus",
        "howard",
        "en",
        "my",
        "myanmar",
        "nara",
        "frecoco",
        "myanmar",
        "kokoro",
        "qwen3",
    )
    assert len(result) == 17
    assert len(calls) == 1
    kwargs = calls[0]
    assert kwargs["models"] == {
        "en2my": {"asr": "qwen3", "translator": "myanmar", "tts": "nara"},
        "my2en": {"asr": "frecoco", "translator": "myanmar", "tts": "kokoro"},
    }
    assert kwargs["mic_device"] == 3
    assert kwargs["speaker_device"] == 0
    assert kwargs["virtual_device"] == 2
    assert kwargs["show_window"] is False
    assert kwargs["speed"] == 1.5
    assert gui.load_both_models() == kwargs["models"]
    assert gui.load_both_routing() == {
        "mic": "3",
        "speaker": "0",
        "virtual": "2",
    }


def test_both_model_and_routing_changes_are_saved(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()
    update = by_name["on_both_model_change"](
        "qwen3", "myanmar", "nara", "raj", "myanmar", "kokoro"
    )
    assert "MyanmarTranslator-210M-Pro" in update["value"]
    assert "Raj-0.6B" in update["value"]
    assert gui.load_both_models() == {
        "en2my": {"asr": "qwen3", "translator": "myanmar", "tts": "nara"},
        "my2en": {"asr": "raj", "translator": "myanmar", "tts": "kokoro"},
    }
    by_name["on_both_routing_change"]("en2my", "3", "0", "2")
    assert gui.load_both_routing() == {
        "mic": "default",
        "speaker": "auto",
        "virtual": "2",
    }
    by_name["on_both_routing_change"]("both", "3", "0", "2")
    assert gui.load_both_routing() == {
        "mic": "3",
        "speaker": "0",
        "virtual": "2",
    }


def test_both_direction_change_shows_both_group_and_device_pickers(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()
    updates = by_name["on_direction_change"](
        "both",
        ["stream"],
        "auto",
        "qwen3",
        "voxnexus",
        "howard",
        "en",
        "my",
        "blackhole",
        "1",
    )
    assert len(updates) == 23
    assert "Both Customize" in updates[0]["value"]
    assert updates[1]["visible"] is False  # translate_off hidden in both mode
    assert updates[2]["visible"] is True and updates[2]["value"] == "auto"
    assert updates[4]["visible"] is True
    # BlackHole 2ch (index 1) is the system input: virtual mic falls back to 16ch.
    assert updates[4]["value"] == "2"
    assert updates[6]["visible"] is False  # custom_group hidden
    assert updates[11]["visible"] is True  # both_group shown
    assert "MyTranslation-300M-Base" in updates[12]["value"]
    assert updates[13]["visible"] is False  # source_kind row hidden
    assert updates[14]["visible"] is False  # audio output checkboxes hidden
    assert updates[15]["visible"] is True  # mic always selectable in both mode
    assert updates[16]["visible"] is True  # mic refresh button
    assert updates[17]["visible"] is False  # single English/မြန်မာ pair hidden
    assert updates[18]["visible"] is True  # two-pair Both boxes shown
    # Leaving Both mode restores the normal controls.
    updates = by_name["on_direction_change"](
        "en2my",
        ["stream"],
        "auto",
        "qwen3",
        "voxnexus",
        "howard",
        "en",
        "my",
        "blackhole",
        "2",
    )
    assert updates[11]["visible"] is False
    assert updates[13]["visible"] is True
    assert updates[14]["visible"] is True
    assert updates[15]["visible"] is False
    assert updates[17]["visible"] is True
    assert updates[18]["visible"] is False


def test_build_ui_restores_saved_both_models_and_page_load(tmp_path, monkeypatch):
    _patch_devices(monkeypatch)
    path = tmp_path / "both_models.json"
    gui.save_both_models(
        {
            "en2my": {"translator": "myanmar", "tts": "nara"},
            "my2en": {"asr": "raj", "translator": "myanmar", "tts": "kokoro"},
        },
        path=path,
    )
    monkeypatch.setattr(gui, "BOTH_MODELS_PATH", path)
    demo = build_ui()
    config = demo.get_config_file()
    dropdowns = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in config.get("components", [])
        if c.get("type") == "dropdown"
    }
    en_asr = dropdowns["Both · EN→MY ASR"]
    en_translator = dropdowns["Both · EN→MY Translator"]
    en_tts = dropdowns["Both · EN→MY TTS"]
    my_asr = dropdowns["Both · MY→EN ASR"]
    my_translator = dropdowns["Both · MY→EN Translator"]
    my_tts = dropdowns["Both · MY→EN TTS"]
    assert en_asr["value"] == EN_ASR
    assert [v for _, v in en_asr["choices"]] == ["qwen3", "whisper"]
    assert en_translator["value"] == "myanmar"
    assert en_tts["value"] == "nara"
    assert my_asr["value"] == "raj"
    assert my_translator["value"] == "myanmar"
    assert my_tts["value"] == "kokoro"
    assert [v for _, v in my_asr["choices"]] == ["frecoco", "raj", "nara_sar"]
    assert [v for _, v in en_tts["choices"]] == ["howard", "nara", "off"]
    accordions = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in config.get("components", [])
        if c.get("type") == "accordion"
    }
    both_group = next(
        (p for label, p in accordions.items() if "Both Customize Models" in label), None
    )
    assert both_group is not None
    assert both_group.get("visible", True) is False
    load_fn = next(
        f.fn
        for f in demo.fns.values()
        if getattr(f.fn, "__name__", "") == "on_load_both"
    )
    assert len(next(f for f in demo.fns.values() if f.fn is load_fn).outputs) == 7
    updates = load_fn()
    assert [u["value"] for u in updates[:6]] == [
        EN_ASR,
        "myanmar",
        "nara",
        "raj",
        "myanmar",
        "kokoro",
    ]
    assert "MyanmarTranslator-210M-Pro" in updates[6]["value"]


def test_both_leg_emit_tags_lines_from_worker_threads():
    import threading

    session = Session()
    session._both = True
    session.direction = "both"
    emit = session._leg_emit("my2en")

    def worker():
        emit("[12:00:05] EN: Hello from worker")

    t = threading.Thread(target=worker)
    t.start()
    t.join(timeout=5)
    assert session.snapshot()["lines"] == "[my2en] [12:00:05] EN: Hello from worker"
    # Outside Both mode the wrapper is a no-op passthrough.
    session2 = Session()
    emit2 = session2._leg_emit(None)
    emit2("[12:00:06] EN: plain")
    assert session2.snapshot()["lines"] == "[12:00:06] EN: plain"


def test_both_leg_emit_tags_lines_from_worker_threads():
    import threading

    session = Session()
    session._both = True
    session.direction = "both"
    emit = session._leg_emit("my2en")

    def worker():
        emit("[12:00:05] EN: Hello from worker")

    t = threading.Thread(target=worker)
    t.start()
    t.join(timeout=5)
    assert session.snapshot()["lines"] == "[my2en] [12:00:05] EN: Hello from worker"
    # Outside Both mode the wrapper is a no-op passthrough.
    session2 = Session()
    emit2 = session2._leg_emit(None)
    emit2("[12:00:06] EN: plain")
    assert session2.snapshot()["lines"] == "[12:00:06] EN: plain"


def test_session_start_both_opens_two_floating_windows_when_enabled(monkeypatch):
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "find_virtual_output", lambda exclude=None: 2)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[tuple[str, tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append(("en2my", args, kwargs))

    def fake_my(self, *args, **kwargs):
        calls.append(("my2en", args, kwargs))

    monkeypatch.setattr(Session, "_run", fake_run)
    monkeypatch.setattr(Session, "_run_my2en", fake_my)
    session = Session()
    assert session.start_both(
        speaker_device=0, virtual_device=2, show_window=True
    )
    session.thread.join(timeout=5)
    by_leg = {leg: (args, kwargs) for leg, args, kwargs in calls}
    en_args, en_kwargs = by_leg["en2my"]
    my_args, my_kwargs = by_leg["my2en"]
    # EN→MY keeps the default window position; MY→EN is shifted so the two
    # floating subtitle windows do not overlap.
    assert en_args[5] is True
    assert en_kwargs.get("window_offset") is None
    assert my_args[4] is True
    assert my_kwargs["window_offset"] == gui.BOTH_MY2EN_WINDOW_OFFSET == (0, 300)




def test_usage_text_is_hidden_behind_help_toggle(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, demo = _ui_handlers()
    config = demo.get_config_file()
    components = config.get("components", [])
    # Dropdowns / checkbox groups no longer carry long inline help (info) text.
    for comp in components:
        props = comp.get("props", {})
        if comp.get("type") in ("dropdown", "checkboxgroup", "radio"):
            info = props.get("info")
            assert not info, (comp.get("type"), props.get("label"), info)
    # Direction labels are short.
    direction_radio = next(
        c["props"]
        for c in components
        if c.get("type") == "radio"
        and "Direction" in str(c.get("props", {}).get("label", ""))
    )
    labels = [choice[0] for choice in direction_radio["choices"]]
    assert labels == [
        "English → မြန်မာ",
        "မြန်မာ → English",
        "🧩 Customize Models",
        "🔀 Both Customize (EN→MY + MY→EN)",
        "🤖 My Robots (မြန်မာပြော → AI ဖြေ)",
    ]
    # Help toggle handler: first click shows help + mode note, second hides it.
    state, group, button = by_name["on_help_toggle"](False)
    assert state is True
    assert group["visible"] is True
    assert "ပိတ်ရန်" in button["value"]
    state, group, button = by_name["on_help_toggle"](True)
    assert state is False
    assert group["visible"] is False
    assert "Help" in button["value"]
    # Help column exists, starts hidden, and holds mode_note + setup guide.
    cols = [c["props"] for c in components if c.get("type") == "column"]
    assert any(c.get("visible") is False for c in cols)
    assert "Setup guide / ပြင်ဆင်နည်း" in {
        str(c.get("props", {}).get("label", ""))
        for c in components
        if c.get("type") == "accordion"
    }
    assert any(
        "Myanmar Live Translator" in str(c.get("props", {}).get("value", ""))
        for c in components
        if c.get("type") == "markdown"
    )
    # Help button is wired to the toggle handler.
    help_fn = next(
        f.fn
        for f in demo.fns.values()
        if getattr(f.fn, "__name__", "") == "on_help_toggle"
    )
    assert len(next(f for f in demo.fns.values() if f.fn is help_fn).outputs) == 3


# --- Push-to-talk overlay (MY→EN hold-to-talk window) ----------------------


def test_ui_settings_roundtrip_and_defaults(tmp_path):
    path = tmp_path / "ui_settings.json"
    assert gui.load_ui_settings(path=path) == {"ptt": False, "write": False}
    saved = gui.save_ui_settings({"ptt": True, "write": True}, path=path)
    assert saved == {"ptt": True, "write": True}
    assert gui.load_ui_settings(path=path) == {"ptt": True, "write": True}
    # Older files with only "ptt" keep working (write defaults to False).
    path.write_text('{"ptt": true}', encoding="utf-8")
    assert gui.load_ui_settings(path=path) == {"ptt": True, "write": False}
    path.write_text("{broken", encoding="utf-8")
    assert gui.load_ui_settings(path=path) == {"ptt": False, "write": False}
    path.write_text("[]", encoding="utf-8")
    assert gui.load_ui_settings(path=path) == {"ptt": False, "write": False}


def test_build_ui_restores_ptt_checkbox(tmp_path, monkeypatch):
    _patch_devices(monkeypatch)
    gui.save_ui_settings({"ptt": True, "write": True})
    demo = build_ui()
    boxes = {
        str(c.get("props", {}).get("label", "")): c.get("props", {})
        for c in demo.get_config_file().get("components", [])
        if c.get("type") == "checkbox"
    }
    ptt = next(p for label, p in boxes.items() if "Push-to-talk overlay" in label)
    assert ptt["value"] is True
    write = next(p for label, p in boxes.items() if "Write-to-talk window" in label)
    assert write["value"] is True


def test_on_toggle_saves_ptt_and_passes_it_to_both(monkeypatch):
    _patch_devices(monkeypatch)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[dict] = []

    def fake_start_both(self, **kwargs):
        calls.append(kwargs)
        return True

    monkeypatch.setattr(Session, "start_both", fake_start_both)
    by_name, _ = _ui_handlers()
    by_name["on_toggle"](
        "both", "blackhole", "3", ["stream"], "0", "2",
        False, True, 1.25,
        "qwen3", "voxnexus", "howard", "en", "my",
        "myanmar", "nara", "frecoco", "myanmar", "kokoro", "qwen3",
        True,
    )
    assert calls[-1]["ptt"] is True
    assert calls[-1]["write"] is False
    assert gui.load_ui_settings() == {"ptt": True, "write": False}
    # Turning it off is saved too, and my2en mode forwards the flag.
    started: list[dict] = []

    def fake_start(self, *args, **kwargs):
        started.append(kwargs)
        return True

    monkeypatch.setattr(Session, "start", fake_start)
    by_name["on_toggle"](
        "my2en", "mic", "3", ["stream"], "0", "2",
        False, True, 1.25,
        "frecoco", "myanmar", "kokoro", "en", "my",
        "myanmar", "nara", "frecoco", "myanmar", "kokoro", "qwen3",
        False,
    )
    assert gui.load_ui_settings() == {"ptt": False, "write": False}
    assert started[-1]["ptt"] is False
    assert started[-1]["write"] is False


def test_session_start_both_forwards_ptt_to_my2en_leg(monkeypatch):
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "find_virtual_output", lambda exclude=None: 2)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[tuple[str, tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append(("en2my", args, kwargs))

    def fake_my(self, *args, **kwargs):
        calls.append(("my2en", args, kwargs))

    monkeypatch.setattr(Session, "_run", fake_run)
    monkeypatch.setattr(Session, "_run_my2en", fake_my)
    session = Session()
    assert session.start_both(
        speaker_device=0, virtual_device=2, show_window=False, ptt=True
    )
    session.thread.join(timeout=5)
    by_leg = {leg: (args, kwargs) for leg, args, kwargs in calls}
    assert by_leg["my2en"][1]["ptt"] is True
    assert "ptt" not in by_leg["en2my"][1]
    assert session._ptt_enabled is True


def test_ptt_press_and_release_gate_and_status():
    session = Session()
    session._ptt_gate.clear()
    session._ptt_press("my2en", "Mic")
    assert session._ptt_gate.is_set()
    assert "ဖမ်းနေတယ်" in session.snapshot()["status"]
    # While the session thread is not running, release still closes the gate.
    session._ptt_release("my2en", "Mic")
    assert not session._ptt_gate.is_set()


def test_run_my2en_ptt_starts_overlay_and_passes_gate(monkeypatch):
    import myanmar_live_translator.kokoro as kokoro_mod
    import myanmar_live_translator.my_asr as my_asr_mod
    import myanmar_live_translator.my_pipeline as my_pipeline_mod
    import myanmar_live_translator.my_translator as my_translator_mod

    monkeypatch.setattr(gui, "reload_devices", lambda: [])
    monkeypatch.setattr(gui, "list_devices", lambda: [{"name": "Mic"}])
    monkeypatch.setattr(gui, "start_keep_awake", lambda: None)
    monkeypatch.setattr(gui, "stop_keep_awake", lambda process: None)

    class FakeSource:
        def __init__(self, device=None):
            self.device = device

    class FakeASR:
        def load(self):
            return self

        def close(self):
            pass

    class FakeTranslator:
        def load(self):
            return self

        def close(self):
            pass

    class FakeTTS:
        def load(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(gui, "SoundDeviceSource", FakeSource)
    monkeypatch.setattr(my_asr_mod, "make_my_asr", lambda choice: FakeASR())
    monkeypatch.setattr(my_translator_mod, "make_my_translator", lambda *a, **k: FakeTranslator())
    monkeypatch.setattr(kokoro_mod, "KokoroSpeaker", FakeTTS)

    overlays: list = []

    class FakeOverlay:
        def __init__(
            self,
            on_press=None,
            on_release=None,
            on_text=None,
            mode="ptt",
            font="Myanmar Sans Pro",
        ):
            self.on_press = on_press
            self.on_release = on_release
            self.on_text = on_text
            self.mode = mode
            self.started = False
            self.closed = False
            self.states = []
            overlays.append(self)

        def start(self):
            self.started = True

        def set_state(self, state):
            self.states.append(state)

        def close(self):
            self.closed = True

    monkeypatch.setattr(gui, "PTTOverlay", FakeOverlay)

    session = Session()
    captured: dict = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        overlay = overlays[-1]
        overlay.on_press()
        captured["gate_set_on_press"] = session._ptt_gate.is_set()
        captured["status_pressed"] = session.snapshot()["status"]
        overlay.on_release()
        captured["gate_set_after_release"] = session._ptt_gate.is_set()

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)

    session._run_my2en(
        "mic",
        3,
        [],
        None,
        False,
        1.25,
        False,
        models={},
        ptt=True,
    )
    assert len(overlays) == 1
    assert overlays[0].started and overlays[0].closed
    assert overlays[0].mode == "ptt"
    assert overlays[0].on_text is None
    assert captured["typed_queue"] is None
    assert captured["gate"] is session._ptt_gate
    assert captured["gate_set_on_press"] is True
    assert "ဖမ်းနေတယ်" in captured["status_pressed"]
    assert captured["gate_set_after_release"] is False
    assert session._ptt_overlay is None


def test_run_my2en_without_ptt_passes_no_gate(monkeypatch):
    import myanmar_live_translator.my_asr as my_asr_mod
    import myanmar_live_translator.my_pipeline as my_pipeline_mod
    import myanmar_live_translator.my_translator as my_translator_mod

    monkeypatch.setattr(gui, "reload_devices", lambda: [])
    monkeypatch.setattr(gui, "list_devices", lambda: [{"name": "Mic"}])
    monkeypatch.setattr(gui, "start_keep_awake", lambda: None)
    monkeypatch.setattr(gui, "stop_keep_awake", lambda process: None)

    class FakeSource:
        def __init__(self, device=None):
            self.device = device

    class FakeASR:
        def load(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(gui, "SoundDeviceSource", FakeSource)
    monkeypatch.setattr(my_asr_mod, "make_my_asr", lambda choice: FakeASR())
    monkeypatch.setattr(my_translator_mod, "make_my_translator", lambda *a, **k: None)

    started_overlays = []
    monkeypatch.setattr(
        gui, "PTTOverlay", lambda *a, **k: started_overlays.append(1)
    )
    captured: dict = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)
    session = Session()
    session._run_my2en("mic", 3, [], None, False, 1.25, False, models={})
    assert captured["gate"] is None
    assert started_overlays == []
    assert "နားထောင်နေတယ်" in captured["status"]


def test_session_start_custom_mic_ptt_forwards_flag(monkeypatch):
    calls: list[tuple[tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(Session, "_run", fake_run)
    models = {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "voxnexus",
        "tts": "howard",
    }
    session = Session()
    assert session.start(
        "mic",
        3,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        ptt=True,
    )
    session.thread.join(timeout=5)
    args, _ = calls[-1]
    assert args[7] == "custom"
    # Last two positional args are the PTT and Write-to-talk flags.
    assert args[-2] is True
    assert args[-1] is False
    assert session._ptt_enabled is True
    assert session._write_enabled is False
    # Same custom selection without the checkbox: no overlay flag.
    session2 = Session()
    session2.start(
        "mic",
        3,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        ptt=False,
    )
    session2.thread.join(timeout=5)
    assert calls[-1][0][-2] is False
    assert calls[-1][0][-1] is False
    assert session2._ptt_enabled is False
    # Custom with system audio (not mic): PTT never applies.
    session3 = Session()
    session3.start(
        "blackhole",
        None,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        ptt=True,
    )
    session3.thread.join(timeout=5)
    assert calls[-1][0][-2] is False
    assert calls[-1][0][-1] is False


def _patch_en2my_devices(monkeypatch):
    monkeypatch.setattr(gui, "reload_devices", lambda: [])
    monkeypatch.setattr(gui, "list_devices", lambda: [{"name": "Mic"}])
    monkeypatch.setattr(gui, "start_keep_awake", lambda: None)
    monkeypatch.setattr(gui, "stop_keep_awake", lambda process: None)

    class FakeSource:
        def __init__(self, device=None):
            self.device = device

    class FakeTranscriber:
        def __init__(self, language="English"):
            self.language = language

        def load(self):
            return self

    monkeypatch.setattr(gui, "SoundDeviceSource", FakeSource)
    monkeypatch.setattr(gui, "make_transcriber", FakeTranscriber)


def test_run_custom_en2my_ptt_starts_overlay_and_passes_gate(monkeypatch):
    _patch_en2my_devices(monkeypatch)
    overlays: list = []

    class FakeOverlay:
        def __init__(
            self,
            on_press=None,
            on_release=None,
            on_text=None,
            mode="ptt",
            font="Myanmar Sans Pro",
        ):
            self.on_press = on_press
            self.on_release = on_release
            self.on_text = on_text
            self.mode = mode
            self.started = False
            self.closed = False
            overlays.append(self)

        def start(self):
            self.started = True

        def close(self):
            self.closed = True

    monkeypatch.setattr(gui, "PTTOverlay", FakeOverlay)

    session = Session()
    captured: dict = {}

    def fake_pipeline(source, chunker, transcriber, **kwargs):
        captured.update(kwargs)
        overlay = overlays[-1]
        overlay.on_press()
        captured["gate_set_on_press"] = session._ptt_gate.is_set()
        captured["status_pressed"] = session.snapshot()["status"]
        overlay.on_release()
        captured["gate_set_after_release"] = session._ptt_gate.is_set()
        captured["min_bytes"] = chunker.min_bytes

    monkeypatch.setattr(gui, "run_pipeline", fake_pipeline)

    models = {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "off",
        "tts": "off",
    }
    session._run(
        "mic",
        3,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        ptt=True,
    )
    assert len(overlays) == 1
    assert overlays[0].started and overlays[0].closed
    assert overlays[0].mode == "ptt"
    assert overlays[0].on_text is None
    assert captured["typed_queue"] is None
    assert captured["gate"] is session._ptt_gate
    assert captured["gate_set_on_press"] is True
    assert "ဖမ်းနေတယ်" in captured["status_pressed"]
    assert captured["gate_set_after_release"] is False
    assert captured["source_code"] == "EN"
    assert captured["target_code"] == "MY"
    # Short push-to-talk words (<0.5 s) still produce a chunk on release.
    assert captured["min_bytes"] == int(0.2 * 16_000) * 2
    assert session._ptt_overlay is None
    assert session._ptt_gate.is_set() is False


def test_run_en2my_without_custom_ignores_ptt(monkeypatch):
    _patch_en2my_devices(monkeypatch)
    started: list = []
    monkeypatch.setattr(gui, "PTTOverlay", lambda *a, **k: started.append(1))
    session = Session()
    captured: dict = {}

    def fake_pipeline(source, chunker, transcriber, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]
        captured["min_bytes"] = chunker.min_bytes

    monkeypatch.setattr(gui, "run_pipeline", fake_pipeline)
    session._run(
        "mic",
        3,
        [],
        None,
        True,
        False,
        1.25,
        direction="en2my",
        translate=False,
        models={},
        ptt=True,
    )
    # The fixed EN→MY mode stays always-listening even with the checkbox on.
    assert started == []
    assert captured["gate"] is None
    assert captured["min_bytes"] == int(0.5 * 16_000) * 2
    assert "နားထောင်နေတယ်" in captured["status"]


def test_nara_sar_asr_is_offered_in_custom_and_both():
    state = gui.custom_selection("my", "en", "nara_sar", "myanmar", "kokoro")
    assert "nara_sar" in [value for _, value in state["asr_choices"]]
    assert state["asr_value"] == "nara_sar"
    note = gui.custom_note_markdown("my", "en", "nara_sar", "myanmar", "kokoro")
    assert "Nara SAR" in note
    # English input can also use Nara SAR (bilingual model).
    assert "nara_sar" in [v for _, v in gui.asr_choices_for("en")]
    resolved = gui.resolve_both_models({"my2en": {"asr": "nara_sar"}})
    assert resolved["my2en"]["asr"] == "nara_sar"
    assert "Nara SAR" in gui.both_note_markdown({"my2en": {"asr": "nara_sar"}})


def test_nara_sar_asr_is_offered_in_custom_and_both():
    state = gui.custom_selection("my", "en", "nara_sar", "myanmar", "kokoro")
    assert "nara_sar" in [value for _, value in state["asr_choices"]]
    assert state["asr_value"] == "nara_sar"
    note = gui.custom_note_markdown("my", "en", "nara_sar", "myanmar", "kokoro")
    assert "Nara SAR" in note
    # English input can also use Nara SAR (bilingual model).
    assert "nara_sar" in [v for _, v in gui.asr_choices_for("en")]
    resolved = gui.resolve_both_models({"my2en": {"asr": "nara_sar"}})
    assert resolved["my2en"]["asr"] == "nara_sar"
    assert "Nara SAR" in gui.both_note_markdown({"my2en": {"asr": "nara_sar"}})


def test_direction_change_wiring_matches_handler_outputs(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, demo = _ui_handlers()
    fn = by_name["on_direction_change"]
    block = next(f for f in demo.fns.values() if f.fn is fn)
    # The handler returns 23 updates (incl. single_boxes_row / both_boxes_row /
    # robots_group / robots_note / robots_boxes_row / show_window);
    # every one must be wired to a component or Gradio silently drops the tail.
    assert len(block.outputs) == 23


def test_direction_change_wiring_matches_handler_outputs(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, demo = _ui_handlers()
    fn = by_name["on_direction_change"]
    block = next(f for f in demo.fns.values() if f.fn is fn)
    # The handler returns 23 updates (incl. single_boxes_row / both_boxes_row /
    # robots_group / robots_note / robots_boxes_row / show_window);
    # every one must be wired to a component or Gradio silently drops the tail.
    assert len(block.outputs) == 23


# --- Write-to-talk window (typed text popup) -------------------------------


def _fake_overlay_class(overlays: list, fail: bool = False):
    class FakeOverlay:
        def __init__(
            self,
            on_press=None,
            on_release=None,
            on_text=None,
            mode="ptt",
            font="Myanmar Sans Pro",
        ):
            self.on_press = on_press
            self.on_release = on_release
            self.on_text = on_text
            self.mode = mode
            self.started = False
            self.closed = False
            self.states = []
            overlays.append(self)

        def start(self):
            if fail:
                raise gui.PTTOverlayError("helper unavailable")
            self.started = True

        def set_state(self, state):
            self.states.append(state)

        def close(self):
            self.closed = True

    return FakeOverlay


def _patch_my2en_session(monkeypatch):
    import myanmar_live_translator.kokoro as kokoro_mod
    import myanmar_live_translator.my_asr as my_asr_mod
    import myanmar_live_translator.my_translator as my_translator_mod

    monkeypatch.setattr(gui, "reload_devices", lambda: [])
    monkeypatch.setattr(gui, "list_devices", lambda: [{"name": "Mic"}])
    monkeypatch.setattr(gui, "start_keep_awake", lambda: None)
    monkeypatch.setattr(gui, "stop_keep_awake", lambda process: None)

    class FakeSource:
        def __init__(self, device=None):
            self.device = device

    class FakeASR:
        def load(self):
            return self

        def close(self):
            pass

    class FakeTranslator:
        def load(self):
            return self

        def close(self):
            pass

    class FakeTTS:
        def load(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(gui, "SoundDeviceSource", FakeSource)
    monkeypatch.setattr(my_asr_mod, "make_my_asr", lambda choice: FakeASR())
    monkeypatch.setattr(
        my_translator_mod, "make_my_translator", lambda *a, **k: FakeTranslator()
    )
    monkeypatch.setattr(kokoro_mod, "KokoroSpeaker", FakeTTS)


def test_session_start_write_flag_routing(monkeypatch):
    calls: list[tuple[tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(Session, "_run", fake_run)
    models = {
        "source": "my",
        "target": "en",
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro",
    }

    def start(**kwargs):
        session = Session()
        assert session.start(
            kwargs.pop("source_kind", "mic"),
            kwargs.pop("mic_device", 3),
            kwargs.pop("audio_modes", []),
            kwargs.pop("speaker_device", None),
            kwargs.pop("english_only", False),
            kwargs.pop("show_window", False),
            kwargs.pop("speed", 1.25),
            **kwargs,
        )
        session.thread.join(timeout=5)
        return calls[-1][0], session

    # Customize + mic + Write-to-talk only: write flag on, PTT off.
    args, session = start(
        direction="custom", translate=True, models=models, write=True
    )
    assert args[-2] is False and args[-1] is True
    assert session._ptt_enabled is False and session._write_enabled is True
    # Customize + mic + both overlays.
    args, session = start(
        direction="custom", translate=True, models=models, ptt=True, write=True
    )
    assert args[-2] is True and args[-1] is True
    assert session._ptt_enabled is True and session._write_enabled is True
    # Customize + system audio: neither overlay applies.
    args, session = start(
        source_kind="blackhole",
        mic_device=None,
        direction="custom",
        translate=True,
        models=models,
        write=True,
    )
    assert args[-2] is False and args[-1] is False
    assert session._write_enabled is False
    # Fixed EN→MY: Write-to-talk never applies.
    args, session = start(direction="en2my", translate=False, models={}, write=True)
    assert args[-2] is False and args[-1] is False
    assert session._write_enabled is False
    # Fixed MY→EN + mic: write applies.
    args, session = start(direction="my2en", translate=True, models={}, write=True)
    assert args[-2] is False and args[-1] is True
    assert session._write_enabled is True
    # Fixed MY→EN + system audio: no overlay.
    args, session = start(
        source_kind="blackhole",
        mic_device=None,
        direction="my2en",
        translate=True,
        models={},
        write=True,
    )
    assert args[-2] is False and args[-1] is False
    assert session._write_enabled is False


def test_session_start_both_forwards_write_to_my2en_leg_only(monkeypatch):
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)
    monkeypatch.setattr(gui, "find_virtual_output", lambda exclude=None: 2)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls: list[tuple[str, tuple, dict]] = []

    def fake_run(self, *args, **kwargs):
        calls.append(("en2my", args, kwargs))

    def fake_my(self, *args, **kwargs):
        calls.append(("my2en", args, kwargs))

    monkeypatch.setattr(Session, "_run", fake_run)
    monkeypatch.setattr(Session, "_run_my2en", fake_my)
    session = Session()
    assert session.start_both(
        speaker_device=0, virtual_device=2, show_window=False, write=True
    )
    session.thread.join(timeout=5)
    by_leg = {leg: (args, kwargs) for leg, args, kwargs in calls}
    assert by_leg["my2en"][1]["write"] is True
    assert by_leg["my2en"][1]["ptt"] is False
    assert "write" not in by_leg["en2my"][1]
    assert "ptt" not in by_leg["en2my"][1]
    assert session._write_enabled is True
    assert session._ptt_enabled is False


def test_run_my2en_write_only_starts_overlay_and_passes_typed_queue(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    _patch_my2en_session(monkeypatch)
    overlays: list = []
    monkeypatch.setattr(gui, "PTTOverlay", _fake_overlay_class(overlays))
    captured: dict = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]
        overlay = overlays[-1]
        captured["submitted"] = overlay.on_text("  Hello   world ", True)
        captured["queued"] = session._typed_queue.get_nowait()
        captured["submitted_off"] = overlay.on_text("မင်္ဂလာပါ", False)
        captured["queued_off"] = session._typed_queue.get_nowait()
        captured["status_after_submit"] = session.snapshot()["status"]

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)

    session = Session()
    session._run_my2en("mic", 3, [], None, False, 1.25, False, models={}, write=True)
    assert len(overlays) == 1
    overlay = overlays[0]
    assert overlay.started and overlay.closed
    assert overlay.mode == "write"
    assert overlay.on_press is None and overlay.on_release is None
    assert callable(overlay.on_text)
    assert captured["status"].startswith("⌨️ Write —")
    # The mic gate is still closed while typing (no ASR capture).
    assert captured["gate"] is session._ptt_gate
    assert not session._ptt_gate.is_set()
    assert captured["typed_queue"] is not None
    assert captured["submitted"] is True
    assert captured["queued"] == ("Hello world", True)
    assert captured["submitted_off"] is True
    assert captured["queued_off"] == ("မင်္ဂလာပါ", False)
    assert "⏳" in captured["status_after_submit"]
    # After the run finishes the queue is detached and text is rejected.
    assert session._typed_queue is None
    assert session.submit_text("late") is False
    assert session._ptt_overlay is None


def test_run_my2en_ptt_and_write_uses_both_overlay_mode(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    _patch_my2en_session(monkeypatch)
    overlays: list = []
    monkeypatch.setattr(gui, "PTTOverlay", _fake_overlay_class(overlays))
    captured: dict = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)

    session = Session()
    session._run_my2en(
        "mic", 3, [], None, False, 1.25, False, models={}, ptt=True, write=True
    )
    overlay = overlays[0]
    assert overlay.mode == "both"
    assert callable(overlay.on_press)
    assert callable(overlay.on_release)
    assert callable(overlay.on_text)
    assert captured["status"].startswith("🎤 PTT —")
    assert captured["gate"] is session._ptt_gate
    assert captured["typed_queue"] is not None


def test_run_my2en_write_overlay_failure_falls_back_to_always_listening(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    _patch_my2en_session(monkeypatch)
    overlays: list = []
    monkeypatch.setattr(gui, "PTTOverlay", _fake_overlay_class(overlays, fail=True))
    captured: dict = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)

    session = Session()
    session._run_my2en("mic", 3, [], None, False, 1.25, False, models={}, write=True)
    assert captured["gate"] is None
    assert captured["typed_queue"] is None
    assert "နားထောင်နေတယ်" in captured["status"]
    assert session._typed_queue is None


def test_run_custom_en2my_write_only_starts_overlay_and_passes_typed_queue(monkeypatch):
    _patch_en2my_devices(monkeypatch)
    overlays: list = []
    monkeypatch.setattr(gui, "PTTOverlay", _fake_overlay_class(overlays))
    captured: dict = {}

    def fake_pipeline(source, chunker, transcriber, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]
        overlay = overlays[-1]
        captured["submitted"] = overlay.on_text("Hello there", True)
        captured["queued"] = session._typed_queue.get_nowait()

    monkeypatch.setattr(gui, "run_pipeline", fake_pipeline)

    models = {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "off",
        "tts": "off",
    }
    session = Session()
    session._run(
        "mic",
        3,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        write=True,
    )
    assert len(overlays) == 1
    overlay = overlays[0]
    assert overlay.started and overlay.closed
    assert overlay.mode == "write"
    assert overlay.on_press is None and overlay.on_release is None
    assert callable(overlay.on_text)
    assert captured["status"].startswith("⌨️ Write —")
    assert captured["gate"] is session._ptt_gate
    assert not session._ptt_gate.is_set()
    assert captured["typed_queue"] is not None
    assert captured["submitted"] is True
    assert captured["queued"] == ("Hello there", True)
    assert session._typed_queue is None


def test_run_custom_en2my_ptt_and_write_uses_both_overlay_mode(monkeypatch):
    _patch_en2my_devices(monkeypatch)
    overlays: list = []
    monkeypatch.setattr(gui, "PTTOverlay", _fake_overlay_class(overlays))
    captured: dict = {}

    def fake_pipeline(source, chunker, transcriber, **kwargs):
        captured.update(kwargs)
        captured["status"] = session.snapshot()["status"]
        captured["min_bytes"] = chunker.min_bytes

    monkeypatch.setattr(gui, "run_pipeline", fake_pipeline)

    models = {
        "source": "en",
        "target": "my",
        "asr": "qwen3",
        "translator": "off",
        "tts": "off",
    }
    session = Session()
    session._run(
        "mic",
        3,
        [],
        None,
        False,
        False,
        1.25,
        direction="custom",
        translate=True,
        models=models,
        ptt=True,
        write=True,
    )
    overlay = overlays[0]
    assert overlay.mode == "both"
    assert callable(overlay.on_press)
    assert callable(overlay.on_release)
    assert callable(overlay.on_text)
    assert captured["status"].startswith("🎤 PTT —")
    assert captured["gate"] is session._ptt_gate
    assert captured["typed_queue"] is not None
    assert captured["min_bytes"] == int(0.2 * 16_000) * 2


def test_submit_text_validates_and_drops_oldest_when_full():
    import queue as queue_mod

    session = Session()
    assert session.submit_text("hello") is False  # no active typed queue
    session._typed_queue = queue_mod.Queue(maxsize=1)
    assert session.submit_text("   ") is False
    assert session.submit_text("  Hello \t world ") is True
    assert session._typed_queue.get_nowait() == ("Hello world", True)
    session._typed_queue.put_nowait(("old", True))
    assert session.submit_text("new", False) is True
    assert session._typed_queue.get_nowait() == ("new", False)
    assert session._typed_queue.empty()


def test_write_submit_sets_status_and_returns_result():
    import queue as queue_mod

    session = Session()
    assert session._write_submit("my2en", "Mic", "hi", True) is False
    session._typed_queue = queue_mod.Queue(maxsize=8)
    assert session._write_submit("my2en", "Mic", "   ", True) is False
    assert session._typed_queue.empty()
    assert session._write_submit("my2en", "Mic", "Hello", False) is True
    assert session._typed_queue.get_nowait() == ("Hello", False)
    assert "⏳" in session.snapshot()["status"]


def test_on_toggle_saves_write_and_passes_it_to_custom_and_my2en(monkeypatch):
    _patch_devices(monkeypatch)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    started: list[dict] = []

    def fake_start(self, *args, **kwargs):
        started.append(kwargs)
        return True

    monkeypatch.setattr(Session, "start", fake_start)
    by_name, _ = _ui_handlers()
    by_name["on_toggle"](
        "custom", "mic", "3", ["stream"], "0", "2",
        False, True, 1.25,
        "qwen3", "voxnexus", "howard", "en", "my",
        "myanmar", "nara", "frecoco", "myanmar", "kokoro", "qwen3",
        False, True,
    )
    assert gui.load_ui_settings() == {"ptt": False, "write": True}
    assert started[-1]["direction"] == "custom"
    assert started[-1]["ptt"] is False
    assert started[-1]["write"] is True
    # Fixed MY→EN forwards write; fixed EN→MY never gets the overlay flags.
    by_name["on_toggle"](
        "my2en", "mic", "3", ["stream"], "0", "2",
        False, True, 1.25,
        "frecoco", "myanmar", "kokoro", "en", "my",
        "myanmar", "nara", "frecoco", "myanmar", "kokoro", "qwen3",
        True, False,
    )
    assert gui.load_ui_settings() == {"ptt": True, "write": False}
    assert started[-1]["ptt"] is True
    assert started[-1]["write"] is False
    started.clear()
    by_name["on_toggle"](
        "en2my", "mic", "3", ["stream"], "0", "2",
        False, True, 1.25,
        "qwen3", "voxnexus", "howard", "en", "my",
        "myanmar", "nara", "frecoco", "myanmar", "kokoro", "qwen3",
        False, True,
    )
    assert "write" not in started[-1]
    assert "ptt" not in started[-1]
