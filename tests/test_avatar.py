import http.client
import json
import os
import queue
import urllib.error
import urllib.request
import wave
from contextlib import contextmanager
from pathlib import Path

import pytest

from myanmar_live_translator import (
    avatar,
    avatar_poke,
    avatar_voice,
    ollama_client,
    robots,
    web,
)
from myanmar_live_translator.avatar import avatar_state
from myanmar_live_translator.gui import Session, _web_markdown


@pytest.fixture(autouse=True)
def _clean_avatar_state():
    avatar_state.reset(enabled=False)
    yield
    avatar_state.reset(enabled=False)


@contextmanager
def _server(hub=None):
    hub = hub or web.StreamHub()
    server = web.start_server(hub, host="127.0.0.1", port=0)
    try:
        yield hub, server.server_address[1]
    finally:
        hub.close()
        server.shutdown()
        server.server_close()


def _get(port, path, timeout=10):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as response:
        return response.status, response.headers, response.read()


# --- AvatarState ------------------------------------------------------------


def test_avatar_state_update_notifies_only_on_change():
    subscriber = avatar_state.subscribe()
    try:
        first = avatar_state.update(mode="listening")
        assert first["mode"] == "listening"
        assert subscriber.get_nowait()["mode"] == "listening"
        # Same value again: no notification, seq unchanged.
        same = avatar_state.update(mode="listening")
        assert same["seq"] == first["seq"]
        assert subscriber.empty()
        # Invalid mode/emotion are ignored.
        bad = avatar_state.update(mode="dancing", emotion="grumpy")
        assert bad["mode"] == "listening" and bad["emotion"] == "neutral"
        assert subscriber.empty()
        updated = avatar_state.update(text="မင်္ဂလာပါ", heard="ဟယ်လို", enabled=True)
        assert updated["seq"] == first["seq"] + 1
        payload = subscriber.get_nowait()
        assert payload["text"] == "မင်္ဂလာပါ"
        assert payload["heard"] == "ဟယ်လို"
        assert payload["enabled"] is True
    finally:
        avatar_state.unsubscribe(subscriber)
    assert avatar_state.subscriber_count() == 0


def test_avatar_state_reset_and_slow_subscriber_keeps_newest():
    subscriber = avatar_state.subscribe()
    try:
        avatar_state.update(mode="thinking", emotion="happy", text="a", heard="b", enabled=True)
        for index in range(12):
            avatar_state.update(text=f"line {index}")
        # Queue is bounded: the oldest updates were dropped, newest kept.
        items = []
        while not subscriber.empty():
            items.append(subscriber.get_nowait())
        assert items[-1]["text"] == "line 11"
        assert len(items) <= 8

        avatar_state.reset(enabled=False)
        snap = avatar_state.snapshot()
        assert snap["mode"] == "idle"
        assert snap["emotion"] == "neutral"
        assert snap["text"] == "" and snap["heard"] == ""
        assert snap["enabled"] is False
    finally:
        avatar_state.unsubscribe(subscriber)


# --- VRM model discovery ----------------------------------------------------


def test_avatar_config_picks_default_and_env(tmp_path, monkeypatch):
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", tmp_path)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)
    config = avatar.avatar_config()
    assert config["model"] is None and config["name"] is None and config["models"] == []
    assert config["voice"]["available"] == 0
    assert set(config["voice"]["kinds"]) == {"head", "face", "body"}

    (tmp_path / "b.vrm").write_bytes(b"b")
    (tmp_path / "a.vrm").write_bytes(b"a")
    (tmp_path / "notes.txt").write_text("not a model")
    config = avatar.avatar_config()
    assert [item["name"] for item in config["models"]] == ["a.vrm", "b.vrm"]
    assert config["name"] == "a.vrm"
    assert config["model"] == "/avatar-assets/a.vrm"

    (tmp_path / "default.vrm").write_bytes(b"d")
    config = avatar.avatar_config()
    assert config["name"] == "default.vrm"
    assert config["model"] == "/avatar-assets/default.vrm"

    monkeypatch.setenv("AVATAR_MODEL", "b.vrm")
    config = avatar.avatar_config()
    assert config["name"] == "b.vrm"
    assert config["model"] == "/avatar-assets/b.vrm"


def test_avatar_config_saved_choice_beats_env_and_default(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    assets.mkdir()
    (assets / "a.vrm").write_bytes(b"glTF-a")
    (assets / "b.vrm").write_bytes(b"glTF-b")
    (assets / "default.vrm").write_bytes(b"glTF-d")
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.setenv("AVATAR_MODEL", "a.vrm")

    assert avatar.load_avatar_model_choice() == ""
    assert avatar.save_avatar_model_choice("b.vrm") == "b.vrm"
    assert avatar.load_avatar_model_choice() == "b.vrm"
    config = avatar.avatar_config()
    assert config["name"] == "b.vrm"
    assert config["model"] == "/avatar-assets/b.vrm"
    assert avatar_model_file_json(tmp_path) == {"model": "b.vrm"}

    # Unknown names are ignored (falls back to AVATAR_MODEL / default.vrm).
    assert avatar.save_avatar_model_choice("missing.vrm") == ""
    assert avatar.avatar_config()["name"] == "a.vrm"
    monkeypatch.delenv("AVATAR_MODEL")
    assert avatar.avatar_config()["name"] == "default.vrm"


def avatar_model_file_json(tmp_path):
    return json.loads((tmp_path / "avatar_model.json").read_text(encoding="utf-8"))


def test_add_avatar_model_validates_and_stores(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)

    model = avatar.add_avatar_model("Hero.vrm", b"glTF-hero")
    assert model == {"name": "Hero.vrm", "url": "/avatar-assets/Hero.vrm"}
    assert (assets / "Hero.vrm").read_bytes() == b"glTF-hero"
    assert avatar.avatar_model_names() == ["Hero.vrm"]

    with pytest.raises(avatar.AvatarUploadError) as info:
        avatar.add_avatar_model("Hero.vrm", b"glTF-new")
    assert info.value.code == "exists"
    assert (assets / "Hero.vrm").read_bytes() == b"glTF-hero"

    assert avatar.add_avatar_model("Hero.vrm", b"glTF-new", overwrite=True) == model
    assert (assets / "Hero.vrm").read_bytes() == b"glTF-new"

    for bad_name, code in (
        ("../evil.vrm", "bad_name"),
        ("sub/evil.vrm", "bad_name"),
        ("C:\\downloads\\Hero.vrm", "bad_name"),
        (".hidden.vrm", "bad_name"),
        ("", "bad_name"),
        ("hero.txt", "bad_type"),
        ("hero", "bad_type"),
    ):
        with pytest.raises(avatar.AvatarUploadError) as info:
            avatar.add_avatar_model(bad_name, b"glTF-x")
        assert info.value.code == code

    with pytest.raises(avatar.AvatarUploadError) as info:
        avatar.add_avatar_model("fake.vrm", b"not a vrm")
    assert info.value.code == "bad_data"
    with pytest.raises(avatar.AvatarUploadError) as info:
        avatar.add_avatar_model("empty.vrm", b"")
    assert info.value.code == "empty"

    monkeypatch.setattr(avatar, "AVATAR_UPLOAD_MAX_BYTES", 4)
    with pytest.raises(avatar.AvatarUploadError) as info:
        avatar.add_avatar_model("big.vrm", b"glTF-too-big")
    assert info.value.code == "too_large"
    assert not (assets / "big.vrm").exists()


def test_delete_avatar_model_removes_file_and_clears_saved_choice(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    assets.mkdir()
    (assets / "a.vrm").write_bytes(b"glTF-a")
    (assets / "b.vrm").write_bytes(b"glTF-b")
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    assert avatar.save_avatar_model_choice("b.vrm") == "b.vrm"

    assert avatar.delete_avatar_model("b.vrm") == "b.vrm"
    assert not (assets / "b.vrm").exists()
    assert avatar.load_avatar_model_choice() == ""
    assert avatar.avatar_config()["name"] == "a.vrm"

    with pytest.raises(avatar.AvatarUploadError) as info:
        avatar.delete_avatar_model("b.vrm")
    assert info.value.code == "missing"
    for bad_name, code in (
        ("../a.vrm", "bad_name"),
        ("sub/a.vrm", "bad_name"),
        (".hidden.vrm", "bad_name"),
        ("a.txt", "bad_type"),
    ):
        with pytest.raises(avatar.AvatarUploadError) as info:
            avatar.delete_avatar_model(bad_name)
        assert info.value.code == code
    assert (assets / "a.vrm").exists()


def test_avatar_delete_http_route(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)

    def post(port, query, body=b""):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("POST", f"/avatar-delete?{query}", body=body)
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            return response.status, payload
        finally:
            connection.close()

    with _server() as (_, port):
        avatar.add_avatar_model("hero.vrm", b"glTF-hero")
        avatar.add_avatar_model("second.vrm", b"glTF-second")
        status, payload = post(port, "name=hero.vrm")
        assert status == 200 and payload["ok"] is True
        assert payload["name"] == "hero.vrm"
        assert [item["name"] for item in payload["config"]["models"]] == ["second.vrm"]
        assert not (assets / "hero.vrm").exists()

        status, payload = post(port, "name=hero.vrm")
        assert status == 404 and payload["code"] == "missing"
        status, payload = post(port, "name=..%2Fsecond.vrm")
        assert status == 400 and payload["code"] == "bad_name"
        status, payload = post(port, "name=notes.txt")
        assert status == 400 and payload["code"] == "bad_type"
        assert (assets / "second.vrm").exists()


def test_avatar_upload_http_route(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)

    def post(port, query, body):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request(
                "POST",
                f"/avatar-upload?{query}",
                body=body,
                headers={"Content-Type": "application/octet-stream"},
            )
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            return response.status, payload
        finally:
            connection.close()

    with _server() as (_, port):
        status, payload = post(port, "name=hero.vrm", b"glTF-hero-bytes")
        assert status == 200 and payload["ok"] is True
        assert payload["name"] == "hero.vrm"
        assert payload["config"]["name"] == "hero.vrm"
        assert (assets / "hero.vrm").read_bytes() == b"glTF-hero-bytes"

        status, headers, body = _get(port, "/avatar-assets/hero.vrm")
        assert status == 200 and body == b"glTF-hero-bytes"
        status, _, body = _get(port, "/avatar-config")
        assert [item["name"] for item in json.loads(body)["models"]] == ["hero.vrm"]

        # Duplicate -> 409; overwrite=1 replaces; bad requests -> 400.
        status, payload = post(port, "name=hero.vrm", b"glTF-2")
        assert status == 409 and payload["code"] == "exists"
        status, payload = post(port, "name=hero.vrm&overwrite=1", b"glTF-2")
        assert status == 200 and payload["ok"] is True
        assert (assets / "hero.vrm").read_bytes() == b"glTF-2"

        status, payload = post(port, "name=..%2Fevil.vrm", b"glTF-x")
        assert status == 400 and payload["code"] == "bad_name"
        status, payload = post(port, "name=notes.txt", b"glTF-x")
        assert status == 400 and payload["code"] == "bad_type"
        status, payload = post(port, "name=fake.vrm", b"nope")
        assert status == 400 and payload["code"] == "bad_data"
        status, payload = post(port, "name=empty.vrm", b"")
        assert status == 400 and payload["code"] == "empty"
        assert not (tmp_path / "evil.vrm").exists()


# --- Reaction voice clips ---------------------------------------------------


def test_voice_manifest_lists_generated_clips(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)
    voice = assets / "voice"
    voice.mkdir(parents=True)
    (voice / "head_01.wav").write_bytes(b"RIFF-head")
    (voice / "face_02.mp3").write_bytes(b"ID3-face")

    manifest = avatar.voice_manifest()
    assert manifest["available"] == 2
    head = manifest["kinds"]["head"]
    assert [item["id"] for item in head] == ["head_01", "head_02"]
    assert head[0]["url"] == "/avatar-voice/head_01.wav"
    assert head[0]["text"] == avatar.AVATAR_REACTION_LINES["head"][0]["text"]
    assert head[1]["url"] is None
    face = manifest["kinds"]["face"]
    assert [item["url"] for item in face] == [None, "/avatar-voice/face_02.mp3"]
    assert all(item["url"] is None for item in manifest["kinds"]["body"])
    assert avatar.avatar_config()["voice"] == manifest
    assert avatar.avatar_voice_dir() == voice


def test_avatar_voice_http_route(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    voice = assets / "voice"
    voice.mkdir(parents=True)
    (voice / "head_01.wav").write_bytes(b"RIFF-wav-bytes")
    (voice / "face_01.mp3").write_bytes(b"ID3-mp3")
    (voice / "notes.txt").write_text("nope")
    (voice / ".hidden.wav").write_bytes(b"hidden")
    (voice / "sub").mkdir()
    (voice / "sub" / "x.wav").write_bytes(b"nested")
    (assets / "avatar_model.json").write_text('{"model": "a.vrm"}')
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)

    with _server() as (_, port):
        status, headers, body = _get(port, "/avatar-voice/head_01.wav")
        assert status == 200
        assert headers.get_content_type() == "audio/wav"
        assert body == b"RIFF-wav-bytes"
        assert headers["Cache-Control"] == "no-cache"

        status, headers, body = _get(port, "/avatar-voice/face_01.mp3")
        assert status == 200
        assert headers.get_content_type() == "audio/mpeg"
        assert body == b"ID3-mp3"

        status, _, body = _get(port, "/avatar-config")
        manifest = json.loads(body)["voice"]
        assert manifest["available"] == 2
        assert manifest["kinds"]["head"][0]["url"] == "/avatar-voice/head_01.wav"
        assert manifest["kinds"]["face"][0]["url"] == "/avatar-voice/face_01.mp3"

        for path in (
            "/avatar-voice/",
            "/avatar-voice/missing.wav",
            "/avatar-voice/notes.txt",
            "/avatar-voice/.hidden.wav",
            "/avatar-voice/sub%2Fx.wav",
            "/avatar-voice/..%2Favatar_model.json",
        ):
            with pytest.raises(urllib.error.HTTPError) as info:
                _get(port, path)
            assert info.value.code == 404


def test_generate_voice_pack_writes_wavs_with_fake_tts(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    calls = []

    def fake_synth(text):
        calls.append(text)
        return b"\x01\x00\x02\x00" * 50, 24000

    monkeypatch.setattr(avatar_voice, "_synth_nara", fake_synth)
    monkeypatch.setattr(avatar_voice, "_synth_howard", fake_synth)
    logs = []
    expected = [
        line["id"] for lines in avatar.AVATAR_REACTION_LINES.values() for line in lines
    ]
    written = avatar_voice.generate_voice_pack("nara", log=logs.append)
    assert [path.name for path in written] == [f"{clip_id}.wav" for clip_id in expected]
    assert calls == [
        line["text"] for lines in avatar.AVATAR_REACTION_LINES.values() for line in lines
    ]
    for path in written:
        assert path.parent == assets / "voice"
        with wave.open(str(path), "rb") as clip:
            assert (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) == (
                1,
                2,
                24000,
            )
            assert clip.getnframes() == 100
    assert any("skip" not in line for line in logs)

    # Existing clips are skipped unless force=True.
    calls.clear()
    assert avatar_voice.generate_voice_pack("nara", log=logs.append) == []
    assert calls == []
    (assets / "voice" / "head_01.wav").write_bytes(b"old")
    again = avatar_voice.generate_voice_pack("nara", force=True, log=logs.append)
    assert len(again) == len(expected) and len(calls) == len(expected)
    with wave.open(str(assets / "voice" / "head_01.wav"), "rb") as clip:
        assert clip.getnframes() == 100

    with pytest.raises(ValueError):
        avatar_voice.generate_voice_pack("bogus", log=logs.append)

    # CLI entry point: --tts / --force are forwarded.
    seen = {}
    monkeypatch.setattr(
        avatar_voice,
        "generate_voice_pack",
        lambda tts="nara", force=False, log=print: seen.update(tts=tts, force=force) or [],
    )
    assert avatar_voice.main(["--tts", "howard", "--force"]) == 0
    assert seen == {"tts": "howard", "force": True}


# --- Tier 3: LLM poke replies -----------------------------------------------


def test_poke_settings_reads_robots_file_and_defaults(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    defaults = avatar_poke.poke_settings()
    assert defaults["url"] == ollama_client.DEFAULT_URL
    assert defaults["model"] == ollama_client.DEFAULT_MODEL
    assert defaults["prompt"] == robots.DEFAULT_PROMPT
    assert defaults["roleplay"] == ""
    assert defaults["translator_out"] == avatar_poke.DEFAULT_TRANSLATOR_OUT

    (tmp_path / "robots_models.json").write_text(
        json.dumps(
            {
                "url": "http://192.168.1.3:11434",
                "model": "bonsai-2:4b",
                "prompt": "You are a cat-eared doctor.",
                "roleplay": "You are Nyan, a shy cat girl.",
                "translator_out": "myanmar",
            }
        ),
        encoding="utf-8",
    )
    assert avatar_poke.poke_settings() == {
        "url": "http://192.168.1.3:11434",
        "model": "bonsai-2:4b",
        "prompt": "You are a cat-eared doctor.",
        "roleplay": "You are Nyan, a shy cat girl.",
        "translator_out": "myanmar",
    }
    assert avatar_poke.poke_settings_file() == tmp_path / "robots_models.json"

    # Broken / non-dict files fall back to the defaults.
    (tmp_path / "robots_models.json").write_text("not json", encoding="utf-8")
    assert avatar_poke.poke_settings()["url"] == ollama_client.DEFAULT_URL
    (tmp_path / "robots_models.json").write_text("[]", encoding="utf-8")
    assert avatar_poke.poke_settings()["model"] == ollama_client.DEFAULT_MODEL


def test_clean_poke_reply_and_finalize_burmese():
    text, mood = avatar_poke.clean_poke_reply("Avatar: **မင်္ဂလာပါ** [mood:relaxed]")
    assert text == "မင်္ဂလာပါ" and mood == "relaxed"
    text, mood = avatar_poke.clean_poke_reply(
        "<think>hmm</think> ဘာလဲ ခင်ဗျာ? [mood:surprised]"
    )
    assert text == "ဘာလဲ ခင်ဗျာ?" and mood == "surprised"
    # English replies (the normal case — translated afterwards) are kept.
    text, mood = avatar_poke.clean_poke_reply('  "Oh! You startled me." [mood:happy]')
    assert text == "Oh! You startled me." and mood == "happy"
    # Only the first non-empty line is used; the mood may sit on a later line.
    text, mood = avatar_poke.clean_poke_reply("Hey! That tickles.\n[ mood = angry ]")
    assert text == "Hey! That tickles." and mood == "angry"
    # Nothing usable -> empty text (canned line stays).
    assert avatar_poke.clean_poke_reply("") == ("", "neutral")
    assert avatar_poke.clean_poke_reply("   [mood:sad]  ") == ("", "sad")
    assert avatar_poke.clean_poke_reply("*** ---") == ("", "neutral")
    # Long replies are cut at a word boundary with an ellipsis.
    text, mood = avatar_poke.clean_poke_reply("hello world " * 40 + "[mood:happy]")
    assert mood == "happy"
    assert len(text) <= avatar_poke.POKE_MAX_CHARS + 1 and text.endswith("…")

    assert avatar_poke.finalize_poke_burmese("  \"မင်္ဂလာပါ\"  ") == "မင်္ဂလာပါ"
    assert avatar_poke.finalize_poke_burmese("Hello there") == ""
    assert avatar_poke.finalize_poke_burmese("") == ""


def test_poke_reply_llm_translate_and_voice_cache(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_POKE_LLM", raising=False)
    monkeypatch.delenv("AVATAR_POKE_TTS", raising=False)
    monkeypatch.setattr(robots, "active_translator", lambda: None)
    settings = {
        "url": "http://127.0.0.1:11434",
        "model": "m",
        "prompt": "You are a doctor.",
        "roleplay": "Speak like a shy cat girl.",
        "translator_out": "voxnexus",
    }

    class FakeClient:
        def __init__(self, reply):
            self.reply = reply
            self.calls = []

        def chat(self, messages, **kwargs):
            self.calls.append(messages)
            return self.reply

    class FakeTranslator:
        def __init__(self, reply):
            self.reply = reply
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return self.reply

    synth_calls = []

    def fake_synth(text):
        synth_calls.append(text)
        return b"\x01\x00" * 40, 24000

    client = FakeClient('  "Oh! You startled me." [mood:surprised]\nsecond line ignored')
    translator = FakeTranslator("ဟယ်! လန့်သွားတယ်")
    result = avatar_poke.poke_reply(
        "head",
        settings=settings,
        client=client,
        synth=fake_synth,
        translator=translator,
    )
    assert result["ok"] is True and result["kind"] == "head"
    assert result["en"] == "Oh! You startled me."
    assert result["text"] == "ဟယ်! လန့်သွားတယ်"
    assert result["emotion"] == "surprised"
    assert result["voice"] is True and result["url"].startswith("/avatar-voice/poke-")
    assert result["url"].endswith(".wav")
    assert translator.calls == ["Oh! You startled me."]
    assert synth_calls == ["ဟယ်! လန့်သွားတယ်"]
    clip = assets / "voice" / Path(result["url"]).name
    assert clip.is_file()
    with wave.open(str(clip), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24000)
        assert wav.getnframes() == 40

    messages = client.calls[0]
    assert [m["role"] for m in messages] == ["system", "user"]
    system = messages[0]["content"]
    assert "You are a doctor." in system
    assert "Speak like a shy cat girl." in system
    assert avatar_poke.POKE_INSTRUCTION in system
    assert robots.MOOD_INSTRUCTION in system
    assert "top of the head" in messages[1]["content"]
    assert "English" in messages[1]["content"]

    # Same reply -> cached clip, no second synthesis; poke clips are not part
    # of the canned voice manifest.
    again = avatar_poke.poke_reply(
        "head",
        settings=settings,
        client=client,
        synth=fake_synth,
        translator=translator,
    )
    assert again["url"] == result["url"]
    assert synth_calls == ["ဟယ်! လန့်သွားတယ်"]
    assert avatar.voice_manifest()["available"] == 0

    # A Burmese reply straight from the model skips the translator.
    direct_tr = FakeTranslator("should not be used")
    out = avatar_poke.poke_reply(
        "face",
        settings=settings,
        client=FakeClient("ရှက်သွားတယ် နော် [mood:happy]"),
        synth=fake_synth,
        translator=direct_tr,
    )
    assert out["ok"] is True and out["text"] == "ရှက်သွားတယ် နော်"
    assert out["emotion"] == "happy" and direct_tr.calls == []

    # The running robot session's EN→MY translator is reused when present.
    class FakeRobot:
        def __init__(self):
            self.shared = []

        def translate_out_shared(self, text):
            self.shared.append(text)
            return "မနှောက်ပါနဲ့ဦး"

    fake_robot = FakeRobot()
    monkeypatch.setattr(robots, "active_translator", lambda: fake_robot)
    out = avatar_poke.poke_reply(
        "body",
        settings=settings,
        client=FakeClient("Hey, stop poking me! [mood:angry]"),
        synth=fake_synth,
    )
    assert out["ok"] is True and out["text"] == "မနှောက်ပါနဲ့ဦး"
    assert fake_robot.shared == ["Hey, stop poking me!"]

    # Only the newest POKE_VOICE_KEEP generated clips are kept.
    monkeypatch.setattr(avatar_poke, "POKE_VOICE_KEEP", 2)
    for index in range(4):
        out = avatar_poke.poke_reply(
            "body",
            settings=settings,
            client=FakeClient(f"Reply number {index} [mood:angry]"),
            synth=fake_synth,
            translator=FakeTranslator(f"တုံ့ပြန်ချက် {index}"),
        )
        assert out["ok"] and out["voice"]
        generated = assets / "voice" / Path(out["url"]).name
        os.utime(generated, (2000 + index, 2000 + index))
    assert len(list((assets / "voice").glob("poke-*.wav"))) == 2


def test_poke_reply_error_paths_and_switches(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_POKE_LLM", raising=False)
    monkeypatch.delenv("AVATAR_POKE_TTS", raising=False)
    monkeypatch.setattr(robots, "active_translator", lambda: None)
    settings = {
        "url": "http://127.0.0.1:11434",
        "model": "m",
        "prompt": "",
        "roleplay": "",
        "translator_out": "voxnexus",
    }

    class FixedClient:
        def __init__(self, reply):
            self.reply = reply

        def chat(self, messages, **kwargs):
            return self.reply

    class FixedTranslator:
        def __init__(self, reply=None, boom=False):
            self.reply = reply
            self.boom = boom

        def translate(self, text):
            if self.boom:
                raise RuntimeError("translator down")
            return self.reply

    class BoomClient:
        def chat(self, messages, **kwargs):
            raise ollama_client.OllamaError("Ollama server ချိတ်ဆက်မရပါ")

    def broken_synth(text):
        raise RuntimeError("no tts")

    assert (
        avatar_poke.poke_reply("tail", settings=settings, client=FixedClient("x"))["code"]
        == "bad_kind"
    )
    out = avatar_poke.poke_reply("face", settings=settings, client=BoomClient())
    assert out["ok"] is False and out["code"] == "llm_error"

    for raw in ("", "   ", "*** ---", "   [mood:sad]  "):
        out = avatar_poke.poke_reply(
            "face", settings=settings, client=FixedClient(raw), synth=broken_synth
        )
        assert out["ok"] is False and out["code"] == "bad_reply", raw

    # Translator failure / non-Burmese output -> soft failure (canned stays).
    out = avatar_poke.poke_reply(
        "face",
        settings=settings,
        client=FixedClient("Hi there [mood:happy]"),
        translator=FixedTranslator(boom=True),
    )
    assert out["ok"] is False and out["code"] == "translate_error"
    out = avatar_poke.poke_reply(
        "face",
        settings=settings,
        client=FixedClient("Hi there [mood:happy]"),
        translator=FixedTranslator(reply="Hello again"),
    )
    assert out["ok"] is False and out["code"] == "translate_error"

    # Voice failure keeps the text reply (no clip, no crash).
    out = avatar_poke.poke_reply(
        "face",
        settings=settings,
        client=FixedClient("So shy! [mood:happy]"),
        translator=FixedTranslator(reply="ရှက်သွားတယ် နော်"),
        synth=broken_synth,
    )
    assert out["ok"] is True and out["text"] == "ရှက်သွားတယ် နော်"
    assert out["url"] is None and out["voice"] is False

    # AVATAR_POKE_TTS=off -> no synthesis attempt at all.
    monkeypatch.setenv("AVATAR_POKE_TTS", "off")
    synth_calls = []
    out = avatar_poke.poke_reply(
        "body",
        settings=settings,
        client=FixedClient("Stop it! [mood:angry]"),
        translator=FixedTranslator(reply="မနှောက်ပါနဲ့ဦး"),
        synth=lambda text: synth_calls.append(text) or (b"\x00\x00" * 10, 24000),
    )
    assert out["ok"] is True and out["url"] is None and synth_calls == []

    # AVATAR_POKE_LLM=0 disables the whole feature.
    monkeypatch.setenv("AVATAR_POKE_LLM", "0")
    out = avatar_poke.poke_reply(
        "body", settings=settings, client=FixedClient("Stop it!"), translator=FixedTranslator("x")
    )
    assert out["ok"] is False and out["code"] == "disabled"
    assert avatar_poke.poke_llm_enabled() is False


def test_avatar_poke_http_route(monkeypatch):
    calls = []

    def fake_reply(kind):
        calls.append(kind)
        return {
            "ok": True,
            "kind": kind,
            "text": "ဘာလဲ ခင်ဗျာ?",
            "en": "What is it?",
            "emotion": "happy",
            "url": "/avatar-voice/poke-abc.wav",
            "voice": True,
            "ms": 42,
        }

    monkeypatch.setattr(avatar_poke, "poke_reply", fake_reply)

    def post(port, query):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("POST", f"/avatar-poke?{query}")
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            connection.close()

    with _server() as (_, port):
        status, payload = post(port, "kind=head")
        assert status == 200 and payload["ok"] is True
        assert payload["text"] == "ဘာလဲ ခင်ဗျာ?"
        assert payload["url"] == "/avatar-voice/poke-abc.wav"
        assert calls == ["head"]

        status, payload = post(port, "kind=tail")
        assert status == 400 and payload["code"] == "bad_kind"
        status, payload = post(port, "")
        assert status == 400 and payload["code"] == "bad_kind"
        assert calls == ["head"]

        # While the robot is thinking the poke is skipped (no LLM contention).
        avatar_state.update(enabled=True, mode="thinking")
        status, payload = post(port, "kind=body")
        assert status == 200 and payload["ok"] is False and payload["code"] == "busy"
        assert calls == ["head"]

        # Soft failures pass through as HTTP 200 {ok: false}.
        avatar_state.update(mode="idle")
        monkeypatch.setattr(
            avatar_poke,
            "poke_reply",
            lambda kind: {"ok": False, "code": "llm_error", "error": "down"},
        )
        status, payload = post(port, "kind=face")
        assert status == 200 and payload["ok"] is False and payload["code"] == "llm_error"


# --- HTTP: /avatar/ static viewer ------------------------------------------


def test_avatar_static_serves_built_viewer(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>avatar</title>")
    (dist / "assets" / "app-abc.js").write_text("console.log('avatar')")
    (tmp_path / "secret.txt").write_text("top secret")
    monkeypatch.setattr(avatar, "AVATAR_DIST", dist)

    with _server() as (_, port):
        status, headers, body = _get(port, "/avatar/")
        assert status == 200
        assert headers.get_content_type() == "text/html"
        assert "avatar" in body.decode("utf-8")
        assert headers["Cache-Control"] == "no-cache"

        status, headers, body = _get(port, "/avatar/assets/app-abc.js")
        assert status == 200
        assert headers.get_content_type() == "text/javascript"
        assert body == b"console.log('avatar')"
        assert "immutable" in headers["Cache-Control"]

        # No directory listing / traversal outside dist.
        for path in ("/avatar/../secret.txt", "/avatar/missing.js", "/avatar/assets/../../secret.txt"):
            with pytest.raises(urllib.error.HTTPError) as info:
                _get(port, path)
            assert info.value.code == 404


def test_avatar_static_shows_build_hint_when_not_built(tmp_path, monkeypatch):
    monkeypatch.setattr(avatar, "AVATAR_DIST", tmp_path / "missing")
    with _server() as (_, port):
        with pytest.raises(urllib.error.HTTPError) as info:
            _get(port, "/avatar/")
        assert info.value.code == 503
        page = info.value.read().decode("utf-8")
        assert "npm run build" in page
        assert "Avatar viewer" in page


def test_avatar_redirects_to_trailing_slash():
    with _server() as (_, port):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("GET", "/avatar")
            response = connection.getresponse()
            response.read()
            assert response.status == 302
            assert response.getheader("Location") == "/avatar/"
        finally:
            connection.close()


# --- HTTP: /avatar-assets + /avatar-config ---------------------------------


def test_avatar_assets_serves_vrm_and_rejects_other_files(tmp_path, monkeypatch):
    assets = tmp_path / "avatar"
    assets.mkdir()
    (assets / "default.vrm").write_bytes(b"glb-bytes")
    (assets / "notes.txt").write_text("nope")
    (assets / "sub").mkdir()
    (assets / "sub" / "x.vrm").write_bytes(b"nested")
    monkeypatch.setattr(avatar, "AVATAR_ASSETS", assets)
    monkeypatch.delenv("AVATAR_MODEL", raising=False)

    with _server() as (_, port):
        status, headers, body = _get(port, "/avatar-assets/default.vrm")
        assert status == 200
        assert headers.get_content_type() == "model/gltf-binary"
        assert body == b"glb-bytes"
        assert headers["Content-Length"] == str(len(b"glb-bytes"))

        status, headers, body = _get(port, "/avatar-config")
        assert headers.get_content_type() == "application/json"
        config = json.loads(body.decode("utf-8"))
        assert config["model"] == "/avatar-assets/default.vrm"
        assert [item["name"] for item in config["models"]] == ["default.vrm"]

        for path in (
            "/avatar-assets/notes.txt",
            "/avatar-assets/sub%2Fx.vrm",
            "/avatar-assets/missing.vrm",
            "/avatar-assets/..%2Fdefault.vrm",
        ):
            with pytest.raises(urllib.error.HTTPError) as info:
                _get(port, path)
            assert info.value.code == 404


# --- HTTP: /events (SSE) ----------------------------------------------------


def test_events_stream_pushes_state_and_ends_on_hub_close():
    with _server() as (hub, port):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("GET", "/events")
            response = connection.getresponse()
            assert response.status == 200
            assert response.getheader("Content-Type").startswith("text/event-stream")
            assert response.getheader("Cache-Control") == "no-store"

            first = response.readline().decode("utf-8")
            assert first.startswith("data: ")
            initial = json.loads(first[len("data: ") :])
            assert initial["mode"] == "idle" and initial["enabled"] is False
            assert response.readline() == b"\n"

            avatar_state.update(mode="listening", enabled=True)
            second = response.readline().decode("utf-8")
            update = json.loads(second[len("data: ") :])
            assert update["mode"] == "listening" and update["enabled"] is True
            assert update["seq"] == initial["seq"] + 1
            assert response.readline() == b"\n"

            hub.close()
            # Stream ends once the session's hub closes (viewer reconnects).
            assert response.read() in (b"", b"\n")
        finally:
            connection.close()
    assert avatar_state.subscriber_count() == 0


# --- My Robots session hooks ------------------------------------------------


def test_session_robot_hooks_drive_avatar_state():
    session = Session()
    session._robots = True
    session._typed_queue = queue.Queue(maxsize=4)

    session._ptt_press(None, "Robot")
    assert avatar_state.snapshot()["mode"] == "listening"

    # Busy robot ignores the press -> avatar state untouched.
    session._robot_busy = True
    avatar_state.update(mode="idle")
    session._ptt_press(None, "Robot")
    assert avatar_state.snapshot()["mode"] == "idle"
    session._robot_busy = False

    session._ptt_release(None, "Robot")
    assert avatar_state.snapshot()["mode"] == "thinking"

    assert session.submit_text("ငါ့နာမည် ဘာလဲ", True) is True
    snap = avatar_state.snapshot()
    assert snap["mode"] == "thinking"
    assert snap["heard"] == "ငါ့နာမည် ဘာလဲ"

    session._robot_started()
    assert avatar_state.snapshot()["mode"] == "thinking"
    session.add_line("[01:02:03] MY: ငါ့နာမည် ဘာလဲ")
    session.add_line("[01:02:04] ROBOT-EN: What is my name?")
    session.add_line("[01:02:05] ROBOT-MY: ခင်ဗျားနာမည်က မောင်ဝင်းထိုက်ပါ။")
    snap = avatar_state.snapshot()
    assert snap["text"] == "ခင်ဗျားနာမည်က မောင်ဝင်းထိုက်ပါ။"
    assert snap["heard"] == "ငါ့နာမည် ဘာလဲ"
    # The reply text arrives right before TTS starts -> speaking pose.
    assert snap["mode"] == "speaking"

    session._robot_finished()
    assert avatar_state.snapshot()["mode"] == "idle"

    # Mood tag from the LLM reply drives the avatar expression; a new turn
    # resets it to neutral.
    session._robot_mood("happy")
    assert avatar_state.snapshot()["emotion"] == "happy"
    session._robot_started()
    assert avatar_state.snapshot()["emotion"] == "neutral"
    session._robot_finished()
    session._robot_mood("surprised")
    assert avatar_state.snapshot()["emotion"] == "surprised"
    session._ptt_press(None, "Robot")
    assert avatar_state.snapshot()["emotion"] == "neutral"

    session.clear_robot_history()
    snap = avatar_state.snapshot()
    assert snap["text"] == "" and snap["heard"] == ""


def test_session_non_robots_modes_do_not_touch_avatar_state():
    session = Session()
    session._ptt_press(None, "Mic")
    session._ptt_release(None, "Mic")
    session.add_line("[01:02:03] MY: မင်္ဂလာပါ")
    session._robot_started()
    session._robot_finished()
    session._robot_mood("angry")
    snap = avatar_state.snapshot()
    assert snap["mode"] == "idle"
    assert snap["emotion"] == "neutral"
    assert snap["text"] == "" and snap["heard"] == ""


def test_session_start_sets_avatar_enabled_only_for_robots(monkeypatch):
    monkeypatch.setattr(Session, "_run", lambda self, *args, **kwargs: None)
    models = {
        "asr": "frecoco",
        "translator_in": "voxnexus",
        "translator_out": "voxnexus",
        "tts": "howard",
        "url": "http://127.0.0.1:11434",
        "model": "bonsai-2:4b",
        "prompt": "",
        "roleplay": "",
        "memory": 6,
    }
    robots = Session()
    assert robots.start(
        "mic",
        None,
        [],
        None,
        False,
        False,
        1.25,
        direction="robots",
        translate=True,
        models=models,
        ptt=True,
    )
    robots.thread.join(timeout=5)
    assert avatar_state.snapshot()["enabled"] is True

    other = Session()
    assert other.start(
        "mic",
        None,
        [],
        None,
        False,
        False,
        1.25,
        direction="my2en",
        translate=True,
        models={"asr": "frecoco", "translator": "myanmar", "tts": "howard"},
    )
    other.thread.join(timeout=5)
    assert avatar_state.snapshot()["enabled"] is False


def test_web_markdown_avatar_url_points_to_viewer():
    url = "http://127.0.0.1:8765/avatar/"
    text = _web_markdown(url)
    assert url in text
    assert "3D Avatar" in text
    # The LAN audio page keeps its own wording.
    audio = _web_markdown("http://192.168.1.5:8765/")
    assert "နားထောင်ရန်" in audio
