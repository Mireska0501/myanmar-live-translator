import http.client
import json
import queue
import urllib.error
import urllib.request
from contextlib import contextmanager

import pytest

from myanmar_live_translator import avatar, web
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
    assert avatar.avatar_config() == {"model": None, "name": None, "models": []}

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
