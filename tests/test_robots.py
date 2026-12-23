"""Tests for the My Robots mode (Ollama client, RobotTranslator, GUI wiring)."""

import io
import json
import queue
import threading
import time
import urllib.error

import numpy as np
import pytest

from myanmar_live_translator import gui, ollama_client, robots
from myanmar_live_translator.gui import Session, build_ui
from myanmar_live_translator.my_pipeline import run_my_to_en
from myanmar_live_translator.ollama_client import (
    OllamaClient,
    OllamaError,
    normalize_url,
    strip_thinking,
)
from myanmar_live_translator.platform_support import default_tts_for_target
from myanmar_live_translator.robots import RobotTranslator

# Platform default MY TTS ("howard" on macOS, "nara" elsewhere).
MY_TTS = default_tts_for_target("my")


@pytest.fixture(autouse=True)
def _isolate_robot_settings(tmp_path, monkeypatch):
    """Keep saved selections out of the real .cache dir."""
    monkeypatch.setattr(gui, "CUSTOM_MODELS_PATH", tmp_path / "custom_models.json")
    monkeypatch.setattr(gui, "OUTPUT_SETTINGS_PATH", tmp_path / "output_settings.json")
    monkeypatch.setattr(gui, "BOTH_MODELS_PATH", tmp_path / "both_models.json")
    monkeypatch.setattr(gui, "BOTH_ROUTING_PATH", tmp_path / "both_routing.json")
    monkeypatch.setattr(gui, "ROBOTS_MODELS_PATH", tmp_path / "robots_models.json")
    monkeypatch.setattr(gui, "ROBOTS_ROUTING_PATH", tmp_path / "robots_routing.json")
    monkeypatch.setattr(gui, "UI_SETTINGS_PATH", tmp_path / "ui_settings.json")


_FAKE_DEVICES = [
    {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
    {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
    {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
    {"name": "MacBook Air Microphone", "max_input_channels": 1, "max_output_channels": 0},
]


def _patch_devices(monkeypatch):
    monkeypatch.setattr(gui, "list_devices", lambda: _FAKE_DEVICES)
    monkeypatch.setattr(gui, "reload_devices", lambda: _FAKE_DEVICES)
    monkeypatch.setattr(gui, "find_system_audio_input", lambda: 1)


def _ui_handlers():
    demo = build_ui()
    return {getattr(f.fn, "__name__", ""): f.fn for f in demo.fns.values()}, demo


# --- Ollama client ----------------------------------------------------------


def test_normalize_url_variants():
    assert normalize_url(None) == "http://127.0.0.1:11434"
    assert normalize_url("") == "http://127.0.0.1:11434"
    assert normalize_url("127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert normalize_url("http://localhost:11434/") == "http://localhost:11434"
    assert normalize_url("http://192.168.1.9:11434/api/chat") == "http://192.168.1.9:11434"
    assert normalize_url("https://box.example:11434/api") == "https://box.example:11434"


def test_strip_thinking():
    assert strip_thinking("<think>secret</think>Hello") == "Hello"
    assert strip_thinking("A<think>x</think> B") == "A B"
    assert strip_thinking("Answer only<think>unclosed") == "Answer only"
    assert strip_thinking("") == ""


class _FakeResponse:
    def __init__(self, payload):
        if isinstance(payload, (dict, list)):
            self._raw = json.dumps(payload).encode("utf-8")
        else:
            self._raw = payload

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _http_error(url: str, status: int, body: bytes):
    return urllib.error.HTTPError(url, status, "error", None, io.BytesIO(body))


def _capture_opener(responses):
    calls = []
    pending = list(responses)

    def opener(request, timeout):
        payload = None
        if request.data:
            payload = json.loads(request.data.decode("utf-8"))
        calls.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "payload": payload,
                "timeout": timeout,
            }
        )
        item = pending.pop(0)
        if isinstance(item, Exception):
            raise item
        return _FakeResponse(item)

    return opener, calls


def test_chat_sends_think_false_and_returns_content(monkeypatch):
    opener, calls = _capture_opener(
        [{"message": {"role": "assistant", "content": "<think>hmm</think>Hello there!"}}]
    )
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    client = OllamaClient("localhost:11434/", "bonsai-2:4b")
    text = client.chat(
        [{"role": "system", "content": "S"}, {"role": "user", "content": "Hi"}]
    )
    assert text == "Hello there!"
    assert calls[0]["url"] == "http://localhost:11434/api/chat"
    payload = calls[0]["payload"]
    assert payload["model"] == "bonsai-2:4b"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["messages"] == [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "Hi"},
    ]
    assert payload["options"]["temperature"] == 0.7


def test_chat_retries_without_think_when_server_rejects_field(monkeypatch):
    url = "http://127.0.0.1:11434/api/chat"
    opener, calls = _capture_opener(
        [
            _http_error(url, 400, b'{"error":"model does not support thinking"}'),
            {"message": {"content": "OK"}},
        ]
    )
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    client = OllamaClient("http://127.0.0.1:11434", "plain:1b")
    assert client.chat([{"role": "user", "content": "hi"}]) == "OK"
    assert len(calls) == 2
    assert "think" in calls[0]["payload"]
    assert "think" not in calls[1]["payload"]


def test_chat_model_not_found_message_is_burmese(monkeypatch):
    url = "http://127.0.0.1:11434/api/chat"
    opener, _ = _capture_opener(
        [_http_error(url, 404, b'{"error":"model \'bonsai-2:4b\' not found"}')]
    )
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    with pytest.raises(OllamaError) as info:
        OllamaClient("http://127.0.0.1:11434").chat(
            [{"role": "user", "content": "hi"}]
        )
    assert "မတွေ့ပါ" in str(info.value)
    assert "ollama pull" in str(info.value)


def test_chat_connection_error_message(monkeypatch):
    opener, _ = _capture_opener([urllib.error.URLError("Connection refused")])
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    with pytest.raises(OllamaError) as info:
        OllamaClient("http://127.0.0.1:11434").chat(
            [{"role": "user", "content": "hi"}]
        )
    assert "ချိတ်ဆက်မရပါ" in str(info.value)


def test_chat_empty_content_raises(monkeypatch):
    opener, _ = _capture_opener([{"message": {"content": "   "}}])
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    with pytest.raises(OllamaError):
        OllamaClient("http://127.0.0.1:11434").chat(
            [{"role": "user", "content": "hi"}]
        )


def test_list_models_parses_tags(monkeypatch):
    opener, calls = _capture_opener(
        [{"models": [{"name": "llama3:8b"}, {"model": "bonsai-2:4b"}, {"name": "Alpha:1b"}]}]
    )
    monkeypatch.setattr(ollama_client, "_urlopen", opener)
    names = OllamaClient("http://h:1").list_models()
    assert names == ["Alpha:1b", "bonsai-2:4b", "llama3:8b"]
    assert calls[0]["url"] == "http://h:1/api/tags"
    assert calls[0]["method"] == "GET"


# --- RobotTranslator --------------------------------------------------------


class _FakeChat:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages):
        self.calls.append([dict(message) for message in messages])
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeTranslator:
    def __init__(self, mapping=None):
        self.mapping = dict(mapping or {})
        self.calls = []
        self.loaded = False
        self.closed = False

    def load(self):
        self.loaded = True
        return self

    def translate(self, text):
        self.calls.append(text)
        return self.mapping.get(text, f"<{text}>")

    def close(self):
        self.closed = True


def test_robot_translator_translate_full_chain_and_history():
    tin = _FakeTranslator({"မင်္ဂလာပါ": "Hello"})
    tout = _FakeTranslator({"Hi! How can I help?": "မင်္ဂလာပါ! ဘာကူညီရမလဲ။"})
    client = _FakeChat(["Hi! How can I help?", "Sure, here it is.", "Third reply."])
    emitted = []
    robot = RobotTranslator(
        translator_in="voxnexus",
        translator_out="myanmar",
        url="localhost:11434",
        model="bonsai-2:4b",
        prompt="SYS",
        memory_turns=2,
        emit=emitted.append,
        client=client,
        translator_in_obj=tin,
        translator_out_obj=tout,
    )
    robot.load()
    # Injected translators are used as-is (no real model loading).
    assert tin.loaded is False and tout.loaded is False

    reply = robot.translate("မင်္ဂလာပါ")
    assert reply == "မင်္ဂလာပါ! ဘာကူညီရမလဲ။"
    assert tin.calls == ["မင်္ဂလာပါ"]
    assert tout.calls == ["Hi! How can I help?"]
    assert any("ROBOT-EN: Hi! How can I help?" in line for line in emitted)
    assert client.calls[0][0]["role"] == "system"
    assert client.calls[0][0]["content"].startswith("SYS")
    assert robots.MOOD_INSTRUCTION in client.calls[0][0]["content"]
    assert client.calls[0][1] == {"role": "user", "content": "Hello"}
    assert robot.last_stages["en"] == "Hi! How can I help?"
    assert robot.last_stages["my"] == "မင်္ဂလာပါ! ဘာကူညီရမလဲ။"

    # Second turn carries the previous exchange as history.
    robot.translate("ထပ်ပြော")
    assert len(client.calls[1]) == 4
    assert client.calls[1][1] == {"role": "user", "content": "Hello"}
    assert client.calls[1][2] == {"role": "assistant", "content": "Hi! How can I help?"}
    assert len(robot._history) == 4

    # A third turn trims the history to memory_turns=2 (4 messages).
    robot.translate("တတိယ")
    assert len(robot._history) == 4


def test_robot_translator_warms_burmese_reply():
    tin = _FakeTranslator({"မင်္ဂလာပါ": "Hello"})
    tout = _FakeTranslator({"OK.": "ဟုတ်ကဲ့သည်။"})
    client = _FakeChat(["OK."])
    robot = RobotTranslator(
        client=client, translator_in_obj=tin, translator_out_obj=tout
    )
    assert robot.translate("မင်္ဂလာပါ") == "ဟုတ်ကဲ့ပါတယ်။"


def test_robot_translator_raw_skips_inbound_translator():
    tin = _FakeTranslator({})
    tout = _FakeTranslator({"Hello from LLM.": "LLM ဆီက မင်္ဂလာပါ။"})
    client = _FakeChat(["Hello from LLM."])
    robot = RobotTranslator(
        client=client, translator_in_obj=tin, translator_out_obj=tout
    )
    reply = robot.translate_raw("  Hello  LLM  ")
    assert reply == "LLM ဆီက မင်္ဂလာပါ။"
    assert tin.calls == []
    assert client.calls[0][-1] == {"role": "user", "content": "Hello LLM"}


def test_robot_translator_burmese_reply_skips_outbound_translator():
    tout = _FakeTranslator({})
    client = _FakeChat(["မင်္ဂလာပါ ခင်ဗျာ။"])
    robot = RobotTranslator(
        client=client,
        translator_in_obj=_FakeTranslator({}),
        translator_out_obj=tout,
    )
    assert robot.translate_raw("hi") == "မင်္ဂလာပါ ခင်ဗျာ။"
    assert tout.calls == []


def test_robot_translator_ollama_error_emits_warning_and_returns_empty():
    emitted = []
    client = _FakeChat([OllamaError("Ollama server ချိတ်ဆက်မရပါ")])
    robot = RobotTranslator(
        client=client,
        translator_in_obj=_FakeTranslator({"မင်္ဂလာပါ": "Hello"}),
        translator_out_obj=_FakeTranslator({}),
        emit=emitted.append,
    )
    assert robot.translate("မင်္ဂလာပါ") == ""
    assert any("⚠️" in line and "ချိတ်ဆက်မရပါ" in line for line in emitted)
    assert robot._history == []


def test_robot_translator_reset_and_close():
    tin = _FakeTranslator({})
    tout = _FakeTranslator({})
    client = _FakeChat(["Hi."])
    robot = RobotTranslator(
        client=client, translator_in_obj=tin, translator_out_obj=tout
    )
    robot.translate_raw("hello")
    assert len(robot._history) == 2
    robot.reset()
    assert robot._history == []
    robot.close()
    assert tin.closed and tout.closed
    assert robot._translator_in is None and robot._translator_out is None


def test_active_translator_registry_and_shared_translate_out():
    tin = _FakeTranslator({})
    tout = _FakeTranslator({"Hello.": "မင်္ဂလာပါ။"})
    robot = RobotTranslator(
        client=_FakeChat([]), translator_in_obj=tin, translator_out_obj=tout
    )
    previous = robots.active_translator()
    try:
        robots.set_active_translator(None)
        assert robots.active_translator() is None
        # A session registers itself once its translators are loaded.
        robot.load()
        assert robots.active_translator() is robot
        # Other features (avatar LLM poke replies) translate through it.
        assert robot.translate_out_shared("Hello.") == "မင်္ဂလာပါ။"
        assert tout.calls == ["Hello."]
        robot.close()
        assert robots.active_translator() is None
        # Closed translator: shared call returns "" instead of reloading.
        assert robot.translate_out_shared("Hello.") == ""
    finally:
        robots.set_active_translator(previous)


# --- my_pipeline hooks (raw typed text + job callbacks) --------------------


def test_pipeline_robot_translate_raw_and_job_hooks():
    emitted = []
    done = threading.Event()
    starts = []
    ends = []

    def emit(line):
        emitted.append(line)
        if "ROBOT-MY: ရောဖြေ" in line:
            done.set()

    class FakeSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x20" * 1600
                time.sleep(0.01)

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return ""

        def finish_utterance(self):
            return ""

        def finish(self):
            return ""

    class FakeRobot:
        def __init__(self):
            self.raw = []
            self.full = []

        def translate(self, text):
            self.full.append(text)
            return "မြန်မာဖြေ"

        def translate_raw(self, text):
            self.raw.append(text)
            return "ရောဖြေ"

    class FakeTTS:
        def __init__(self):
            self.spoken = []

        def synthesize(self, text):
            self.spoken.append(text)
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append((pcm, rate))

        def close(self, drain=True):
            pass

    robot = FakeRobot()
    tts = FakeTTS()
    sink = FakeSink()
    typed: queue.Queue = queue.Queue()
    typed.put(("Hello LLM", False))  # translate OFF → straight to the LLM
    typed.put(("မင်္ဂလာပါ", True))  # translate ON → full robot chain
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        robot,
        tts,
        sink,
        emit=emit,
        target_code="ROBOT-MY",
        typed_queue=typed,
        on_job_start=lambda: starts.append(1),
        on_job_end=lambda: ends.append(1),
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    assert robot.raw == ["Hello LLM"]
    assert robot.full == ["မင်္ဂလာပါ"]
    assert tts.spoken == ["ရောဖြေ", "မြန်မာဖြေ"]
    assert len(starts) == 2 and len(ends) == 2
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "Hello LLM",
        "မင်္ဂလာပါ",
    ]
    assert [
        line.split("ROBOT-MY: ", 1)[1] for line in emitted if "] ROBOT-MY: " in line
    ] == ["ရောဖြေ", "မြန်မာဖြေ"]


# --- GUI: settings, handlers, wiring ---------------------------------------


def test_robots_settings_roundtrip_and_defaults(tmp_path):
    path = tmp_path / "robots_models.json"
    saved = gui.save_robots_models(
        {
            "asr": "raj",
            "translator_in": "myanmar",
            "translator_out": "mytranslation",
            "tts": "nara",
            "url": "192.168.1.50:11434/api/chat",
            "model": "llama3:8b",
            "prompt": "Be brief.",
            "roleplay": "You are a pirate captain.",
            "memory": "99",
        },
        path=path,
    )
    assert saved == {
        "asr": "raj",
        "translator_in": "myanmar",
        "translator_out": "mytranslation",
        "tts": "nara",
        "url": "http://192.168.1.50:11434",
        "model": "llama3:8b",
        "prompt": "Be brief.",
        "roleplay": "You are a pirate captain.",
        "memory": 20,
    }
    assert gui.load_robots_models(path) == saved
    bad = gui.resolve_robots_models(
        {
            "asr": "qwen3",
            "translator_in": "off",
            "translator_out": "nope",
            "tts": "kokoro",
            "url": "",
            "model": "",
            "prompt": "",
            "memory": "x",
        }
    )
    assert bad["asr"] == "frecoco"
    assert bad["translator_in"] == "voxnexus"
    assert bad["translator_out"] == "voxnexus"
    assert bad["tts"] == MY_TTS
    assert bad["url"] == "http://127.0.0.1:11434"
    assert bad["model"] == "bonsai-2:4b"
    assert bad["prompt"] == robots.DEFAULT_PROMPT
    assert bad["roleplay"] == ""
    assert bad["memory"] == 6
    missing = gui.load_robots_models(tmp_path / "missing.json")
    assert missing["asr"] == "frecoco" and missing["model"] == "bonsai-2:4b"

    rpath = tmp_path / "robots_routing.json"
    assert gui.save_robots_routing(
        {"mic": "3", "speaker": "0", "virtual": "2"}, path=rpath
    ) == {"mic": "3", "speaker": "0", "virtual": "2"}
    assert gui.load_robots_routing(rpath) == {"mic": "3", "speaker": "0", "virtual": "2"}
    assert gui.load_robots_routing(tmp_path / "none.json") == {
        "mic": "default",
        "speaker": "auto",
        "virtual": "2",
    }


def test_robots_note_and_choices():
    choices = gui.robots_model_choices()
    assert [value for _, value in choices["asr"]] == ["frecoco", "raj", "nara_sar"]
    assert [value for _, value in choices["translator"]] == [
        "voxnexus",
        "myanmar",
        "mytranslation",
    ]
    assert [value for _, value in choices["tts"]] == ["howard", "nara"]
    note = gui.robots_note_markdown(
        {
            "translator_in": "myanmar",
            "translator_out": "voxnexus",
            "url": "localhost:11434",
            "model": "bonsai-2:4b",
        }
    )
    assert "MyanmarTranslator-210M-Pro" in note
    assert "VoxNexus-MT-0.6B" in note
    assert "bonsai-2:4b" in note and "http://localhost:11434" in note
    assert "think=false" in note
    assert "Role-play" in note
    rp_note = gui.robots_note_markdown({"roleplay": "You are a pirate captain."})
    assert "You are a pirate captain." in rp_note


def test_on_toggle_robots_saves_models_routing_and_starts(monkeypatch):
    _patch_devices(monkeypatch)
    monkeypatch.setattr(gui, "local_output_device", lambda: 0)
    calls = []

    def fake_start(self, *args, **kwargs):
        calls.append((args, kwargs))
        return True

    monkeypatch.setattr(Session, "start", fake_start)
    by_name, _ = _ui_handlers()
    result = by_name["on_toggle"](
        "robots",
        "blackhole",
        "3",
        ["stream", "speakers"],
        "0",
        "2",
        False,
        True,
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
        False,
        False,
        "raj",
        "myanmar",
        "mytranslation",
        "nara",
        "192.168.1.9:11434",
        "llama3:8b",
        "Be brief.",
        "You are a pirate captain. Reply in pirate slang.",
        4,
    )
    assert len(result) == 17
    args, kwargs = calls[-1]
    assert args[0] == "mic"  # robots always uses the microphone
    assert kwargs["direction"] == "robots"
    assert kwargs["translate"] is True
    expected = {
        "asr": "raj",
        "translator_in": "myanmar",
        "translator_out": "mytranslation",
        "tts": "nara",
        "url": "http://192.168.1.9:11434",
        "model": "llama3:8b",
        "prompt": "Be brief.",
        "roleplay": "You are a pirate captain. Reply in pirate slang.",
        "memory": 4,
    }
    assert kwargs["models"] == expected
    assert kwargs["ptt"] is False and kwargs["write"] is False
    assert args[5] is False  # no floating subtitle window in robots mode
    assert gui.load_robots_models() == expected
    assert gui.load_robots_routing() == {"mic": "3", "speaker": "0", "virtual": "2"}


def test_session_start_robots_forces_ptt_unless_write(monkeypatch):
    calls = []

    def fake_run(self, *args, **kwargs):
        calls.append(args)

    monkeypatch.setattr(Session, "_run", fake_run)
    models = {
        "asr": "frecoco",
        "translator_in": "voxnexus",
        "translator_out": "voxnexus",
        "tts": "howard",
        "url": "http://127.0.0.1:11434",
        "model": "bonsai-2:4b",
        "prompt": "",
        "memory": 6,
    }
    session = Session()
    assert session.start(
        "blackhole",
        None,
        [],
        None,
        False,
        True,  # even when requested, robots never opens a floating window
        1.25,
        direction="robots",
        translate=True,
        models=models,
        ptt=False,
        write=False,
    )
    session.thread.join(timeout=5)
    args = calls[-1]
    assert args[0] == "mic"  # source forced to mic
    assert args[5] is False  # floating subtitle window forced off
    assert args[7] == "robots"
    assert args[8] is True
    assert args[12] is True and args[13] is False  # PTT forced on
    assert session._robots is True

    session2 = Session()
    assert session2.start(
        "mic",
        3,
        [],
        None,
        False,
        True,
        1.25,
        direction="robots",
        translate=True,
        models=models,
        ptt=False,
        write=True,
    )
    session2.thread.join(timeout=5)
    args2 = calls[-1]
    assert args2[5] is False
    assert args2[12] is False and args2[13] is True  # Write-to-talk only
    assert session2._robots is True


def test_robots_direction_change_shows_group_and_hides_source(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()
    updates = by_name["on_direction_change"](
        "robots",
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
    assert len(updates) == 23
    assert "My Robots" in updates[0]["value"]
    assert updates[1]["visible"] is False  # translate_off hidden
    assert updates[6]["visible"] is False  # custom_group hidden
    assert updates[11]["visible"] is False  # both_group hidden
    assert updates[13]["visible"] is False  # source_kind radio hidden (mic fixed)
    assert updates[14]["visible"] is True  # audio output checkboxes visible
    assert updates[15]["visible"] is True  # mic row visible
    assert updates[17]["visible"] is False  # single boxes hidden
    assert updates[18]["visible"] is False  # both boxes hidden
    assert updates[19]["visible"] is True  # robots_group shown
    assert "Ollama" in updates[20]["value"] and "think=false" in updates[20]["value"]
    assert updates[21]["visible"] is True  # robot boxes shown
    assert updates[22]["visible"] is False  # floating subtitle window checkbox hidden

    back = by_name["on_direction_change"](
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
    assert back[1]["visible"] is True
    assert back[13]["visible"] is True
    assert back[17]["visible"] is True
    assert back[19]["visible"] is False
    assert back[21]["visible"] is False
    assert back[22]["visible"] is True  # floating subtitle window checkbox back


def test_session_robot_busy_ignores_ptt_and_typed_text():
    session = Session()
    session._robots = True
    session._robot_busy = True
    session._ptt_press(None, "Robot")
    assert not session._ptt_gate.is_set()
    session._typed_queue = queue.Queue(maxsize=4)
    assert session.submit_text("မင်္ဂလာပါ", True) is False
    assert session._typed_queue.empty()

    session._robot_busy = False
    session._ptt_press(None, "Robot")
    assert session._ptt_gate.is_set()
    assert session.submit_text("မင်္ဂလာပါ", True) is True
    assert session._typed_queue.get_nowait() == ("မင်္ဂလာပါ", True)


def test_session_robot_boxes_and_clear_history():
    session = Session()
    session._robots = True
    session.set_partial("မင်္ဂလာ")
    assert session.snapshot()["robot_user"] == "မင်္ဂလာ"
    session.add_line("[01:02:03] MY: မင်္ဂလာပါ")
    session.add_line("[01:02:04] ROBOT-EN: Hello!")
    session.add_line("[01:02:05] ROBOT-MY: မင်္ဂလာပါခင်ဗျာ။")
    snap = session.snapshot()
    assert snap["robot_user"] == "မင်္ဂလာပါ"
    assert snap["robot_en"] == "Hello!"
    assert snap["robot_my"] == "မင်္ဂလာပါခင်ဗျာ။"
    assert "ROBOT-EN: Hello!" in snap["lines"]

    class FakeRobot:
        def __init__(self):
            self.resets = 0

        def reset(self):
            self.resets += 1

    fake = FakeRobot()
    session._robot_translator = fake
    session.clear_robot_history()
    snap = session.snapshot()
    assert snap["robot_user"] == "" and snap["robot_en"] == "" and snap["robot_my"] == ""
    assert snap["lines"] == ""
    assert fake.resets == 1


def test_robots_handlers_save_and_check_ollama(monkeypatch):
    _patch_devices(monkeypatch)
    by_name, _ = _ui_handlers()
    update = by_name["on_robots_change"](
        "raj",
        "myanmar",
        "mytranslation",
        "nara",
        "192.168.1.9:11434",
        "llama3:8b",
        "Be brief.",
        "You are a pirate captain.",
        3,
    )
    assert "Raj-0.6B" in update["value"] and "llama3:8b" in update["value"]
    assert "You are a pirate captain." in update["value"]
    assert gui.load_robots_models() == {
        "asr": "raj",
        "translator_in": "myanmar",
        "translator_out": "mytranslation",
        "tts": "nara",
        "url": "http://192.168.1.9:11434",
        "model": "llama3:8b",
        "prompt": "Be brief.",
        "roleplay": "You are a pirate captain.",
        "memory": 3,
    }

    seen = {}

    def fake_fetch(url=None, timeout=5.0):
        seen["url"] = url
        return ["bonsai-2:4b", "llama3:8b"]

    monkeypatch.setattr(gui, "fetch_ollama_models", fake_fetch)
    model_update, note_update = by_name["on_robots_check"](
        "localhost:11434", "llama3:8b"
    )
    assert seen["url"] == "http://localhost:11434"
    assert [value for _, value in model_update["choices"]] == [
        "bonsai-2:4b",
        "llama3:8b",
    ]
    assert model_update["value"] == "llama3:8b"
    assert "✅" in note_update["value"] and "bonsai-2:4b" in note_update["value"]

    # Unknown current model falls back to the first installed one.
    model_update, _ = by_name["on_robots_check"]("localhost:11434", "missing:1b")
    assert model_update["value"] == "bonsai-2:4b"

    def fail_fetch(url=None, timeout=5.0):
        raise gui.OllamaError("Ollama server ချိတ်ဆက်မရပါ")

    monkeypatch.setattr(gui, "fetch_ollama_models", fail_fetch)
    model_update, note_update = by_name["on_robots_check"](
        "localhost:11434", "llama3:8b"
    )
    assert "choices" not in model_update
    assert "⚠️" in note_update["value"]


def test_avatar_model_delete_handler_requires_confirm(monkeypatch):
    _patch_devices(monkeypatch)
    names = ["a.vrm", "b.vrm"]
    removed = []

    def fake_delete(name):
        if name == "boom.vrm":
            raise gui.AvatarUploadError("write_failed", "ဖျက်မရပါ")
        removed.append(name)
        names.remove(name)
        return name

    monkeypatch.setattr(gui, "avatar_model_names", lambda: list(names))
    monkeypatch.setattr(
        gui,
        "avatar_config",
        lambda: {"model": "/avatar-assets/a.vrm", "name": "a.vrm", "models": []},
    )
    monkeypatch.setattr(gui, "delete_avatar_model", fake_delete)
    by_name, _ = _ui_handlers()

    # Not confirmed -> nothing deleted, warning note.
    dropdown, confirm, note = by_name["on_delete_avatar_model"]("b.vrm", False)
    assert removed == []
    assert dropdown["value"] == "b.vrm"
    assert "checkbox" in note["value"]

    # Confirmed -> deleted, checkbox reset, list refreshed.
    dropdown, confirm, note = by_name["on_delete_avatar_model"]("b.vrm", True)
    assert removed == ["b.vrm"]
    assert dropdown["choices"] == ["a.vrm"] and dropdown["value"] == "a.vrm"
    assert confirm["value"] is False
    assert "ဖျက်ပြီး" in note["value"]

    # Failure -> warning, checkbox reset.
    dropdown, confirm, note = by_name["on_delete_avatar_model"]("boom.vrm", True)
    assert confirm["value"] is False
    assert "⚠️" in note["value"] and "ဖျက်မရပါ" in note["value"]


def test_load_robots_restores_saved_selection(monkeypatch):
    _patch_devices(monkeypatch)
    gui.save_robots_models(
        {
            "asr": "raj",
            "translator_in": "myanmar",
            "translator_out": "mytranslation",
            "tts": "nara",
            "url": "localhost:11434",
            "model": "llama3:8b",
            "prompt": "P",
            "roleplay": "You are a doctor.",
            "memory": 2,
        }
    )
    monkeypatch.setattr(gui, "avatar_model_names", lambda: ["a.vrm", "b.vrm"])
    monkeypatch.setattr(
        gui,
        "avatar_config",
        lambda: {"model": "/avatar-assets/b.vrm", "name": "b.vrm", "models": []},
    )
    by_name, _ = _ui_handlers()
    updates = by_name["on_load_robots"]()
    assert len(updates) == 11
    assert updates[0]["value"] == "raj"
    assert updates[1]["value"] == "myanmar"
    assert updates[2]["value"] == "mytranslation"
    assert updates[3]["value"] == "nara"
    assert updates[4]["value"] == "http://localhost:11434"
    assert updates[5]["value"] == "llama3:8b"
    assert updates[6]["value"] == "P"
    assert updates[7]["value"] == "You are a doctor."
    assert updates[8]["value"] == 2
    assert "Ollama" in updates[9]["value"]
    assert updates[10]["choices"] == ["a.vrm", "b.vrm"]
    assert updates[10]["value"] == "b.vrm"


def test_avatar_model_handlers_save_and_refresh(monkeypatch):
    _patch_devices(monkeypatch)
    names = ["a.vrm", "b.vrm"]
    saved = []
    monkeypatch.setattr(gui, "avatar_model_names", lambda: list(names))
    monkeypatch.setattr(
        gui,
        "avatar_config",
        lambda: {"model": "/avatar-assets/a.vrm", "name": "a.vrm", "models": []},
    )
    monkeypatch.setattr(
        gui, "save_avatar_model_choice", lambda name: saved.append(name) or name
    )
    by_name, _ = _ui_handlers()
    assert by_name["on_avatar_model_change"]("b.vrm") is None
    assert saved == ["b.vrm"]

    # Refresh keeps a still-valid selection, otherwise falls back to the default.
    update = by_name["on_refresh_avatar_models"]("b.vrm")
    assert update["choices"] == names and update["value"] == "b.vrm"
    update = by_name["on_refresh_avatar_models"]("gone.vrm")
    assert update["choices"] == names and update["value"] == "a.vrm"
    names.append("c.vrm")
    update = by_name["on_refresh_avatar_models"]("b.vrm")
    assert update["choices"] == ["a.vrm", "b.vrm", "c.vrm"]


# --- GUI: _run_my2en robots branch (busy gating, overlay, statuses) --------


def _patch_robot_session(monkeypatch, overlay_fails=False):
    import myanmar_live_translator.kokoro as kokoro_mod
    import myanmar_live_translator.my_asr as my_asr_mod
    import myanmar_live_translator.robots as robots_mod
    import myanmar_live_translator.tts as tts_mod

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

    class FakeTTS:
        def load(self):
            return self

        def close(self):
            pass

    created = {}

    class FakeRobot:
        def __init__(self, **kwargs):
            created.update(kwargs)
            self.closed = False

        def load(self):
            return self

        def close(self):
            self.closed = True

    overlays = []
    servers = []

    class FakeServer:
        def __init__(self, hub=None, **kwargs):
            self.hub = hub
            self.kwargs = kwargs
            self.shutdown_called = False
            self.closed = False
            servers.append(self)

        def shutdown(self):
            self.shutdown_called = True

        def server_close(self):
            self.closed = True

    class FakeOverlay:
        def __init__(
            self,
            on_press=None,
            on_release=None,
            on_text=None,
            mode="ptt",
            font="Myanmar Sans Pro",
        ):
            if overlay_fails:
                raise gui.PTTOverlayError("helper unavailable")
            self.on_press = on_press
            self.on_release = on_release
            self.on_text = on_text
            self.mode = mode
            self.started = False
            self.closed = False
            self.states = []
            self.lock_busy = False
            overlays.append(self)

        def start(self):
            self.started = True

        def set_state(self, state):
            self.states.append(state)

        def close(self):
            self.closed = True

    monkeypatch.setattr(gui, "SoundDeviceSource", FakeSource)
    monkeypatch.setattr(my_asr_mod, "make_my_asr", lambda choice: FakeASR())
    monkeypatch.setattr(robots_mod, "RobotTranslator", FakeRobot)
    monkeypatch.setattr(tts_mod, "HowardFloatSpeaker", FakeTTS)
    monkeypatch.setattr(gui, "PTTOverlay", FakeOverlay)
    # My Robots always starts the avatar/stream HTTP server on :8765 — never
    # bind a real port during tests.
    monkeypatch.setattr(gui, "start_server", lambda hub, **kwargs: FakeServer(hub, **kwargs))
    return created, overlays, servers


_ROBOT_MODELS = {
    "asr": "raj",
    "translator_in": "myanmar",
    "translator_out": "mytranslation",
    "tts": "howard",
    "url": "192.168.1.9:11434",
    "model": "llama3:8b",
    "prompt": "Be brief.",
    "roleplay": "Speak like a pirate captain.",
    "memory": 4,
}


def test_run_my2en_robots_busy_gating_and_overlay(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    created, overlays, servers = _patch_robot_session(monkeypatch)
    session = Session()
    session._robots = True
    captured = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)
        captured["translator"] = translator
        captured["hub_mode"] = kwargs["hub"].mode
        emit = kwargs["emit"]
        kwargs["on_job_start"]()
        captured["busy_after_start"] = session.robot_busy()
        captured["status_busy"] = session.snapshot()["status"]
        overlays[-1].on_press()
        captured["gate_on_busy_press"] = session._ptt_gate.is_set()
        captured["typed_on_busy"] = overlays[-1].on_text("စာသား", True)
        emit("[01:00:00] MY: မင်္ဂလာပါ")
        emit("[01:00:01] ROBOT-EN: Hello!")
        emit("[01:00:02] ROBOT-MY: မင်္ဂလာပါခင်ဗျာ။")
        kwargs["on_job_end"]()
        captured["busy_after_end"] = session.robot_busy()
        captured["status_after_end"] = session.snapshot()["status"]
        overlays[-1].on_press()
        captured["gate_after_end"] = session._ptt_gate.is_set()
        overlays[-1].on_release()

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)
    session._run_my2en(
        "mic",
        3,
        [],
        None,
        False,
        1.25,
        True,
        models=dict(_ROBOT_MODELS),
        ptt=True,
        write=True,
        robots=True,
    )

    assert len(overlays) == 1
    overlay = overlays[0]
    assert overlay.started and overlay.closed
    assert overlay.mode == "both"
    assert overlay.lock_busy is True
    assert created["translator_in"] == "myanmar"
    assert created["translator_out"] == "mytranslation"
    assert created["url"] == "http://192.168.1.9:11434"
    assert created["model"] == "llama3:8b"
    assert created["prompt"] == "Be brief."
    assert created["roleplay"] == "Speak like a pirate captain."
    assert created["memory_turns"] == 4
    assert created["on_mood"] == session._robot_mood
    assert captured["target_code"] == "ROBOT-MY"
    assert captured["source_code"] == "MY"
    assert captured["on_job_start"] is not None and captured["on_job_end"] is not None
    assert captured["typed_queue"] is not None
    assert captured["busy_after_start"] is True
    assert "ဖြေနေတယ်" in captured["status_busy"]
    assert "robot" in overlay.states
    assert captured["gate_on_busy_press"] is False
    assert captured["typed_on_busy"] is False
    assert captured["busy_after_end"] is False
    assert overlay.states[-1] == "idle"
    assert "Robot" in captured["status_after_end"]
    assert captured["gate_after_end"] is True
    assert session._robot_busy is False
    assert session._robot_translator is None
    assert session._ptt_overlay is None
    snap = session.snapshot()
    assert snap["robot_user"] == "မင်္ဂလာပါ"
    assert snap["robot_en"] == "Hello!"
    assert snap["robot_my"] == "မင်္ဂလာပါခင်ဗျာ။"
    # The avatar hub/server runs on :8765 even with no audio outputs checked.
    assert captured["hub_mode"] == "my2en"
    assert len(servers) == 1 and servers[0].shutdown_called and servers[0].closed
    assert servers[0].kwargs["port"] == gui.STREAM_PORT
    assert snap["web_url"] == f"http://127.0.0.1:{gui.STREAM_PORT}/avatar/"


def test_run_my2en_robots_forces_ptt_when_no_overlay_flag(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    _, overlays, servers = _patch_robot_session(monkeypatch)
    session = Session()
    session._robots = True
    captured = {}

    def fake_pipeline(source, asr, translator, tts, sink, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(my_pipeline_mod, "run_my_to_en", fake_pipeline)
    session._run_my2en(
        "mic",
        3,
        [],
        None,
        False,
        1.25,
        True,
        models=dict(_ROBOT_MODELS),
        robots=True,
    )
    assert len(overlays) == 1
    assert overlays[0].mode == "ptt"
    assert overlays[0].lock_busy is True
    assert captured["gate"] is session._ptt_gate
    assert captured["typed_queue"] is None


def test_run_my2en_robots_overlay_failure_is_an_error(monkeypatch):
    import myanmar_live_translator.my_pipeline as my_pipeline_mod

    _patch_robot_session(monkeypatch, overlay_fails=True)
    called = []
    monkeypatch.setattr(
        my_pipeline_mod, "run_my_to_en", lambda *a, **k: called.append(1)
    )
    session = Session()
    session._robots = True
    session._run_my2en(
        "mic",
        3,
        [],
        None,
        False,
        1.25,
        True,
        models=dict(_ROBOT_MODELS),
        ptt=True,
        robots=True,
    )
    assert called == []
    assert "overlay" in session.error
    assert "overlay" in session.snapshot()["status"]


# --- Role-play system prompt field -----------------------------------------


def test_compose_system_prompt_appends_roleplay():
    base = "Be brief and answer in English."
    plain = robots.compose_system_prompt(base, "")
    assert plain.startswith(base)
    assert robots.MOOD_INSTRUCTION in plain
    assert robots.compose_system_prompt(base, None) == plain
    assert robots.compose_system_prompt("", "").startswith(robots.DEFAULT_PROMPT)
    combined = robots.compose_system_prompt(base, "  You are a pirate.  ")
    assert combined.startswith(base)
    assert "You are a pirate." in combined
    assert "Role-play" in combined
    assert robots.MOOD_INSTRUCTION in combined
    # Default base keeps its TTS-friendly rules when only role-play is set.
    default_combined = robots.compose_system_prompt("", "You are a doctor.")
    assert robots.DEFAULT_PROMPT in default_combined
    assert "You are a doctor." in default_combined


def test_compose_system_prompt_mood_instruction_lists_emotions():
    prompt = robots.compose_system_prompt("SYS", "")
    assert "Mood tag" in prompt
    assert "[mood:happy]" in prompt
    for emotion in ("neutral", "happy", "sad", "angry", "surprised", "relaxed"):
        assert emotion in robots.MOOD_INSTRUCTION


def test_extract_mood_parses_and_strips_tags():
    assert robots.extract_mood("Hello! [mood:happy]") == ("Hello!", "happy")
    assert robots.extract_mood("Hello! [[mood: Happy]]") == ("Hello!", "happy")
    assert robots.extract_mood("[mood=surprised] Wow!") == ("Wow!", "surprised")
    assert robots.extract_mood("OK (mood: relaxed)") == ("OK", "relaxed")
    assert robots.extract_mood("No tag here.") == ("No tag here.", "neutral")
    # Unknown mood is stripped but ignored -> neutral.
    assert robots.extract_mood("Hmm [mood:sleepy]") == ("Hmm", "neutral")
    # Multiple tags: the last valid one wins, all are removed.
    assert (
        robots.extract_mood("A [mood:happy] B [mood:sad] C") == ("A B C", "sad")
    )
    assert robots.extract_mood("") == ("", "neutral")


def test_robot_translator_mood_tag_sets_emotion_and_is_stripped():
    tin = _FakeTranslator({"မင်္ဂလာပါ": "Hello"})
    tout = _FakeTranslator({"Hi there!": "မင်္ဂလာပါခင်ဗျာ။"})
    client = _FakeChat(["Hi there! [mood:happy]", "Fine."])
    moods = []
    emitted = []
    robot = RobotTranslator(
        memory_turns=2,
        emit=emitted.append,
        on_mood=moods.append,
        client=client,
        translator_in_obj=tin,
        translator_out_obj=tout,
    )
    assert robot.translate("မင်္ဂလာပါ") == "မင်္ဂလာပါခင်ဗျာ။"
    assert moods == ["happy"]
    assert robot.last_mood == "happy"
    # Tag is not shown, translated, remembered or spoken.
    assert tout.calls == ["Hi there!"]
    assert any("ROBOT-EN: Hi there!" in line for line in emitted)
    assert not any("mood" in line.lower() for line in emitted)
    assert robot._history[-1] == {"role": "assistant", "content": "Hi there!"}

    # A reply without a tag resets the mood to neutral.
    robot.translate("ထပ်ပြော")
    assert moods == ["happy", "neutral"]
    assert robot.last_mood == "neutral"


def test_robot_translator_tag_only_reply_is_rejected():
    client = _FakeChat(["[mood:happy]"])
    moods = []
    emitted = []
    robot = RobotTranslator(
        memory_turns=2,
        emit=emitted.append,
        on_mood=moods.append,
        client=client,
        translator_in_obj=_FakeTranslator({}),
        translator_out_obj=_FakeTranslator({}),
    )
    assert robot.translate_raw("hi") == ""
    assert moods == []
    assert robot._history == []
    assert any("ဗလာဖြစ်နေပါ" in line for line in emitted)


def test_robot_translator_roleplay_in_system_message_and_live_update():
    tin = _FakeTranslator({"မင်္ဂလာပါ": "Hello"})
    tout = _FakeTranslator({"Ahoy!": "ဟေး!"})
    client = _FakeChat(["Ahoy!", "Hi there!"])
    robot = RobotTranslator(
        prompt="Be brief.",
        roleplay="You are a pirate captain.",
        memory_turns=0,
        client=client,
        translator_in_obj=tin,
        translator_out_obj=tout,
    )
    assert robot.translate("မင်္ဂလာပါ") == "ဟေး!"
    system = client.calls[0][0]["content"]
    assert "Be brief." in system and "You are a pirate captain." in system
    assert robot.prompt == system

    # set_prompt() applies to the next turn (running session, no restart).
    robot.set_prompt("Answer in one word.", "You are a doctor.")
    robot.translate("မင်္ဂလာပါ")
    system2 = client.calls[1][0]["content"]
    assert "Answer in one word." in system2 and "You are a doctor." in system2
    assert "pirate" not in system2
    # Empty role-play clears it; empty base falls back to DEFAULT_PROMPT.
    robot.set_prompt("", "")
    assert robot.prompt.startswith(robots.DEFAULT_PROMPT)
    assert "pirate" not in robot.prompt
    assert robots.MOOD_INSTRUCTION in robot.prompt
    assert robot.roleplay == ""


def test_session_update_robot_prompt_applies_to_running_robot():
    session = Session()
    calls = []

    class FakeRobot:
        def set_prompt(self, prompt, roleplay=""):
            calls.append((prompt, roleplay))

    session._robot_translator = FakeRobot()
    session.update_robot_prompt("Base", "Role")
    assert calls == [("Base", "Role")]

    # No running robot -> silently ignored.
    session._robot_translator = None
    session.update_robot_prompt("Base", "Role")
    assert len(calls) == 1


def test_on_robots_change_saves_roleplay_and_updates_running_robot(monkeypatch):
    _patch_devices(monkeypatch)
    calls = []

    def fake_update(self, prompt, roleplay=""):
        calls.append((prompt, roleplay))

    monkeypatch.setattr(Session, "update_robot_prompt", fake_update)
    by_name, _ = _ui_handlers()
    update = by_name["on_robots_change"](
        "frecoco",
        "voxnexus",
        "myanmar",
        "howard",
        "127.0.0.1:11434",
        "bonsai-2:4b",
        "Base prompt",
        "You are a friendly English teacher.",
        6,
    )
    assert "friendly English teacher" in update["value"]
    saved = gui.load_robots_models()
    assert saved["prompt"] == "Base prompt"
    assert saved["roleplay"] == "You are a friendly English teacher."
    assert calls == [("Base prompt", "You are a friendly English teacher.")]

