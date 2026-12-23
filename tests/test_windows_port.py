"""Windows/Linux port tests.

Covers the platform swaps: Whisper EN-ASR, the cross-platform VoxNexus
reader thread, MLX-only guards, platform defaults, the Windows audio
finder, and the Tkinter overlay (needs a display: run under ``xvfb-run``).
"""

import sys

import pytest

from myanmar_live_translator import platform_support
from myanmar_live_translator.asr import (
    WhisperTranscriber,
    make_transcriber,
    _whisper_language,
)
from myanmar_live_translator import ui


# ---------------------------------------------------------------------------
# Whisper (Windows/Linux EN ASR)
# ---------------------------------------------------------------------------


def test_whisper_language_mapping():
    assert _whisper_language("English") == "en"
    assert _whisper_language("Myanmar") == "my"
    assert _whisper_language("Burmese") == "my"
    assert _whisper_language("en") == "en"
    assert _whisper_language("French") == "en"  # unknown -> English default


def test_whisper_transcriber_uses_segments_and_language(monkeypatch):
    calls: dict = {}

    class FakeModel:
        def transcribe(self, audio, language=None, fp16=None, verbose=None):
            calls.update(audio_shape=getattr(audio, "shape", None), language=language, fp16=fp16)
            return {
                "segments": [{"text": " hello "}, {"text": "world"}],
                "text": "hello world",
            }

    class FakeWhisper:
        def load_model(self, name, device=None):
            calls.update(model=name, device=device)
            return FakeModel()

    monkeypatch.setitem(sys.modules, "whisper", FakeWhisper())
    transcriber = WhisperTranscriber(language="English")
    assert transcriber.transcribe(b"\x00\x00" * 16000) == "hello world"
    assert calls["model"] == "tiny"
    assert calls["device"] == "cpu"
    assert calls["language"] == "en"
    assert calls["fp16"] is False


def test_whisper_transcriber_empty_pcm_needs_no_model():
    assert WhisperTranscriber().transcribe(b"") == ""


def test_make_transcriber_picks_platform_backend(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert isinstance(make_transcriber(), WhisperTranscriber)
    monkeypatch.setattr(sys, "platform", "darwin")
    from myanmar_live_translator.asr import Transcriber

    assert isinstance(make_transcriber(), Transcriber)


# ---------------------------------------------------------------------------
# Platform defaults
# ---------------------------------------------------------------------------


def test_platform_defaults_off_mac(monkeypatch):
    monkeypatch.setattr(platform_support, "IS_MAC", False)
    assert platform_support.default_en_asr_id() == "whisper"
    assert platform_support.default_tts_for_target("my") == "nara"
    assert platform_support.default_tts_for_target("en") == "nara"
    assert platform_support.default_tts_for_target("fr") == "off"
    assert platform_support.default_tts_for_target(None) == "off"


def test_platform_defaults_on_mac(monkeypatch):
    monkeypatch.setattr(platform_support, "IS_MAC", True)
    assert platform_support.default_en_asr_id() == "qwen3"
    assert platform_support.default_tts_for_target("my") == "howard"
    assert platform_support.default_tts_for_target("en") == "kokoro"


def test_gui_defaults_follow_platform(monkeypatch):
    # gui reads the platform at import time for its choice tables; the
    # resolver functions read it per call, so patch the module constants.
    import myanmar_live_translator.gui as gui

    monkeypatch.setattr(gui, "IS_MAC", False)
    assert gui.default_asr_for("en") == "whisper"
    assert gui.default_asr_for("my") == "frecoco"
    assert gui.default_tts_for("my") == "nara"
    assert gui.default_tts_for("en") == "nara"
    assert gui.tts_after_target_change("kokoro", "my") == "nara"


# ---------------------------------------------------------------------------
# MLX-only guards
# ---------------------------------------------------------------------------


def test_raj_refused_off_mac(monkeypatch):
    # Creating the object is fine everywhere; loading it needs MLX, so on
    # Windows/Linux load() raises a clear error instead of an ImportError.
    from myanmar_live_translator.freococo_asr import FrecocoASR
    from myanmar_live_translator.my_asr import RajStreamingASR, make_my_asr

    monkeypatch.setattr(sys, "platform", "win32")
    assert isinstance(make_my_asr("raj"), RajStreamingASR)
    with pytest.raises(RuntimeError, match="Apple Silicon"):
        RajStreamingASR().load()
    # The portable default is unaffected.
    assert isinstance(make_my_asr(), FrecocoASR)


def test_howard_and_kokoro_refused_off_mac(monkeypatch):
    from myanmar_live_translator.kokoro import KokoroSpeaker
    from myanmar_live_translator.tts import HowardSpeaker, TTSError

    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(TTSError, match="Apple Silicon"):
        HowardSpeaker().load()
    with pytest.raises(RuntimeError, match="Apple Silicon"):
        KokoroSpeaker().load()


def test_make_my_asr_default_is_portable():
    from myanmar_live_translator.freococo_asr import FrecocoASR
    from myanmar_live_translator.my_asr import make_my_asr

    assert isinstance(make_my_asr(), FrecocoASR)


# ---------------------------------------------------------------------------
# VoxNexus reader thread (replaces select.select on pipes)
# ---------------------------------------------------------------------------


def test_translator_echoes_lines_through_reader_thread(tmp_path):
    import sys as _sys

    from myanmar_live_translator.translator import Translator

    script = tmp_path / "fake_cli.py"
    script.write_text(
        "import sys\n"
        "for line in sys.stdin:\n"
        "    sys.stdout.write('MY:' + line.strip() + '\\n')\n"
        "    sys.stdout.flush()\n",
        encoding="utf-8",
    )
    model = tmp_path / "model.gguf"
    model.write_bytes(b"fake")
    translator = Translator(
        cli=_sys.executable, model=model, first_timeout=10.0, timeout=10.0
    )
    # The fake CLI ignores argv (no --model parsing); start it directly.
    import subprocess

    translator._process = subprocess.Popen(
        [_sys.executable, str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    import threading

    translator._reader = threading.Thread(
        target=translator._pump_stdout, args=(translator._process,), daemon=True
    )
    translator._reader.start()
    try:
        assert translator.translate("hello") == "MY:hello"
        assert translator.translate("second line") == "MY:second line"
    finally:
        translator.close()


def test_translator_timeout_without_response(tmp_path):
    import subprocess
    import sys as _sys
    import time

    from myanmar_live_translator.translator import Translator, TranslatorError

    script = tmp_path / "silent_cli.py"
    script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    model = tmp_path / "model.gguf"
    model.write_bytes(b"fake")
    translator = Translator(
        cli=_sys.executable, model=model, first_timeout=0.2, timeout=0.2
    )
    translator._process = subprocess.Popen(
        [_sys.executable, str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    import threading

    translator._reader = threading.Thread(
        target=translator._pump_stdout, args=(translator._process,), daemon=True
    )
    translator._reader.start()
    started = time.monotonic()
    try:
        with pytest.raises(TranslatorError, match="timed out"):
            translator.translate("hello")
        assert time.monotonic() - started < 5
    finally:
        translator.close()


def test_translator_cli_path_prefers_windows_exe(tmp_path, monkeypatch):
    import myanmar_live_translator.translator as tr

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(tr, "PROJECT_ROOT", tmp_path)
    release = tmp_path / "third_party/voxnexus-mt.cpp/build/bin/Release"
    release.mkdir(parents=True)
    exe = release / "voxnexus-mt-cli.exe"
    exe.write_bytes(b"fake")
    assert tr.cli_path() == exe


# ---------------------------------------------------------------------------
# Windows audio finder
# ---------------------------------------------------------------------------


def test_find_system_audio_input_prefers_vb_cable_on_windows(monkeypatch):
    from myanmar_live_translator import capture

    devices = [
        {"name": "Speakers (Realtek)", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "Microphone Array", "max_input_channels": 2, "max_output_channels": 0},
        {"name": "Stereo Mix (Realtek)", "max_input_channels": 2, "max_output_channels": 0},
        {"name": "CABLE Output (VB-Audio Virtual Cable)", "max_input_channels": 2, "max_output_channels": 0},
    ]
    monkeypatch.setattr(capture, "list_devices", lambda: devices)
    monkeypatch.setattr(sys, "platform", "win32")
    assert capture.find_system_audio_input() == 3  # CABLE Output wins


def test_find_system_audio_input_falls_back_to_stereo_mix(monkeypatch):
    from myanmar_live_translator import capture

    devices = [
        {"name": "Stereo Mix (Realtek)", "max_input_channels": 2, "max_output_channels": 0},
    ]
    monkeypatch.setattr(capture, "list_devices", lambda: devices)
    monkeypatch.setattr(sys, "platform", "win32")
    assert capture.find_system_audio_input() == 0


# ---------------------------------------------------------------------------
# Tkinter overlay (public names dispatch to Tk off macOS)
# ---------------------------------------------------------------------------


def test_public_overlay_names_are_tk_off_mac():
    assert ui.SubtitleWindow is ui._TkSubtitleWindow
    assert ui.PTTOverlay is ui._TkPTTOverlay


@pytest.mark.skipif(
    sys.platform == "darwin", reason="Tk backend is used off macOS"
)
def test_tk_subtitle_window_show_and_close():
    window = ui.SubtitleWindow()
    try:
        window.start()
        window.show("hello", "မင်္ဂလာပါ")
        window.show("second", "ဒုတိယ")
    finally:
        window.close()


@pytest.mark.skipif(
    sys.platform == "darwin", reason="Tk backend is used off macOS"
)
def test_tk_ptt_overlay_press_release_and_text():
    events: list = []
    overlay = ui.PTTOverlay(
        on_press=lambda: events.append("press"),
        on_release=lambda: events.append("release"),
        on_text=lambda text, translate: events.append(("text", text, translate)) or True,
        mode="both",
    )
    try:
        overlay.start()
        overlay.set_state("busy")
        overlay.set_state("idle")
        overlay._press()
        overlay._release()
        assert events[:2] == ["press", "release"]
        assert overlay.mode == "both"
    finally:
        overlay.close()


@pytest.mark.skipif(
    sys.platform == "darwin", reason="Tk backend is used off macOS"
)
def test_tk_ptt_overlay_ignores_press_while_busy_when_locked():
    events: list = []
    overlay = ui.PTTOverlay(
        on_press=lambda: events.append("press"),
        on_release=lambda: events.append("release"),
        mode="ptt",
    )
    overlay.lock_busy = True
    try:
        overlay.start()
        overlay.set_state("busy")
        overlay._press()
        assert events == []
        overlay.set_state("idle")
        overlay._press()
        assert events == ["press"]
    finally:
        overlay.close()
