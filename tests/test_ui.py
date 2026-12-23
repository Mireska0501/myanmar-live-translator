from myanmar_live_translator import ui
#
# NOTE (Windows port): these tests target the Swift backend directly
# (``ui._SwiftSubtitleWindow`` / ``ui._SwiftPTTOverlay``).  The public
# names ``ui.SubtitleWindow`` / ``ui.PTTOverlay`` dispatch to the Swift
# helpers on macOS and to the Tkinter backend elsewhere; see
# tests/test_windows_port.py for the Tk side.


def test_subtitle_window_sends_tab_separated_lines(tmp_path, monkeypatch):
    log = tmp_path / "lines.txt"
    script = tmp_path / "fake_window.sh"
    script.write_text(
        '#!/bin/sh\nwhile IFS= read -r line; do printf "%s\\n" "$line" >> "'
        + str(log)
        + '"; done\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "BINARY", script)

    window = ui._SwiftSubtitleWindow()
    window.start()
    window.show("hello", "မင်္ဂလာ")
    window.close()

    assert "hello\tမင်္ဂလာ\tmy" in log.read_text(encoding="utf-8")


def test_subtitle_window_primary_en_sends_reversed_mode(tmp_path, monkeypatch):
    log = tmp_path / "lines.txt"
    script = tmp_path / "fake_window.sh"
    script.write_text(
        '#!/bin/sh\nwhile IFS= read -r line; do printf "%s\\n" "$line" >> "'
        + str(log)
        + '"; done\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "BINARY", script)

    window = ui._SwiftSubtitleWindow(primary="en")
    window.start()
    window.show("Today is good.", "ဒီနေ့ ကောင်းတယ်။")
    window.close()

    assert "Today is good.\tဒီနေ့ ကောင်းတယ်။\ten" in log.read_text(encoding="utf-8")


def test_clean_removes_protocol_characters():
    assert ui._clean("a\tb\nc") == "a b c"


def test_subtitle_window_offset_sets_position_env(tmp_path, monkeypatch):
    log = tmp_path / "env.txt"
    script = tmp_path / "fake_window.sh"
    script.write_text(
        '#!/bin/sh\nprintf "%s" "${SUBTITLE_WINDOW_OFFSET:-none}" > "' + str(log) + '"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "BINARY", script)

    window = ui._SwiftSubtitleWindow(primary="en", offset=(0, 300))
    window.start()
    window.close()
    assert log.read_text(encoding="utf-8") == "0,300"


def test_subtitle_window_without_offset_clears_position_env(tmp_path, monkeypatch):
    log = tmp_path / "env.txt"
    script = tmp_path / "fake_window.sh"
    script.write_text(
        '#!/bin/sh\nprintf "%s" "${SUBTITLE_WINDOW_OFFSET:-none}" > "' + str(log) + '"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "BINARY", script)
    monkeypatch.setenv("SUBTITLE_WINDOW_OFFSET", "5,5")

    window = ui._SwiftSubtitleWindow()
    window.start()
    window.close()
    assert log.read_text(encoding="utf-8") == "none"


def test_ptt_overlay_handle_line_dispatches_callbacks():
    events = []
    overlay = ui._SwiftPTTOverlay(
        on_press=lambda: events.append("press"),
        on_release=lambda: events.append("release"),
    )
    overlay._handle_line("down\n")
    overlay._handle_line("up\n")
    overlay._handle_line("unknown\n")
    overlay._handle_line("\n")
    assert events == ["press", "release"]
    overlay.close()  # safe when never started


def test_ptt_overlay_reports_press_release_and_states(tmp_path, monkeypatch):
    import threading
    import time

    log = tmp_path / "states.txt"
    script = tmp_path / "fake_ptt.sh"
    script.write_text(
        "#!/bin/sh\n"
        'printf "down\\n"\n'
        "while IFS= read -r line; do\n"
        '  printf "%s\\n" "$line" >> "' + str(log) + '"\n'
        '  if [ "$line" = "busy" ]; then printf "up\\n"; fi\n'
        "done\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "PTT_SWIFT_SOURCE", script)
    monkeypatch.setattr(ui, "PTT_BINARY", script)

    pressed = threading.Event()
    released = threading.Event()
    overlay = ui._SwiftPTTOverlay(
        on_press=pressed.set,
        on_release=released.set,
    )
    overlay.start()
    assert pressed.wait(timeout=5)
    overlay.set_state("busy")
    assert released.wait(timeout=5)
    overlay.close()
    time.sleep(0.05)
    assert "busy" in log.read_text(encoding="utf-8")


def test_ptt_overlay_passes_position_file_env(tmp_path, monkeypatch):
    import time

    log = tmp_path / "env.txt"
    script = tmp_path / "fake_ptt.sh"
    script.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$PTT_POSITION_FILE" > "' + str(log) + '"\n'
        "cat > /dev/null\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "PTT_SWIFT_SOURCE", script)
    monkeypatch.setattr(ui, "PTT_BINARY", script)
    monkeypatch.setattr(ui, "PTT_POSITION_PATH", tmp_path / "ptt_window.json")
    overlay = ui._SwiftPTTOverlay()
    overlay.start()
    deadline = time.time() + 5
    while time.time() < deadline and not log.exists():
        time.sleep(0.05)
    overlay.close()
    assert log.read_text(encoding="utf-8").strip() == str(tmp_path / "ptt_window.json")


def test_ptt_overlay_handle_line_say_calls_on_text_and_replies():
    import io

    class FakeProc:
        def __init__(self):
            self.stdin = io.StringIO()

        def poll(self):
            return None

    calls = []

    def on_text(text, translate):
        calls.append((text, translate))
        return True

    overlay = ui._SwiftPTTOverlay(on_text=on_text)
    proc = FakeProc()
    overlay._process = proc
    overlay._handle_line("say\t1\tHello world\n")
    assert calls == [("Hello world", True)]
    assert proc.stdin.getvalue() == "ok\n"
    # translate flag "0": speak the typed text as-is.
    overlay._handle_line("say\t0\t  မင်္ဂလာပါ \n")
    assert calls[-1] == ("မင်္ဂလာပါ", False)
    assert proc.stdin.getvalue() == "ok\nok\n"
    # Empty text never reaches the callback and reports an error.
    overlay._handle_line("say\t1\t   \n")
    # Malformed say line is ignored entirely (no reply).
    overlay._handle_line("say\t1\n")
    assert len(calls) == 2
    assert proc.stdin.getvalue() == "ok\nok\nerr\n"
    overlay._process = None

    # Callback returning False or raising reports "err" (no crash).
    failing = ui._SwiftPTTOverlay(on_text=lambda text, translate: False)
    proc2 = FakeProc()
    failing._process = proc2
    failing._handle_line("say\t1\tHello\n")
    assert proc2.stdin.getvalue() == "err\n"
    failing._process = None

    broken = ui._SwiftPTTOverlay(on_text=lambda text, translate: 1 / 0)
    proc3 = FakeProc()
    broken._process = proc3
    broken._handle_line("say\t1\tHello\n")
    assert proc3.stdin.getvalue() == "err\n"
    broken._process = None

    # No on_text callback: still answers so the window is not left waiting.
    silent = ui._SwiftPTTOverlay()
    proc4 = FakeProc()
    silent._process = proc4
    silent._handle_line("say\t1\tHello\n")
    assert proc4.stdin.getvalue() == "err\n"
    silent._process = None
    assert ui._SwiftPTTOverlay(mode="nonsense").mode == "ptt"
    assert ui._SwiftPTTOverlay(mode="both").mode == "both"
    assert ui._SwiftPTTOverlay(mode="write").mode == "write"


def test_ptt_overlay_passes_mode_and_write_env(tmp_path, monkeypatch):
    import time

    log = tmp_path / "env.txt"
    script = tmp_path / "fake_ptt.sh"
    script.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$PTT_MODE" "$PTT_POSITION_FILE" "$WRITE_POSITION_FILE" '
        '"$WRITE_SETTINGS_FILE" > "' + str(log) + '"\n'
        "cat > /dev/null\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(ui, "PTT_SWIFT_SOURCE", script)
    monkeypatch.setattr(ui, "PTT_BINARY", script)
    monkeypatch.setattr(ui, "PTT_POSITION_PATH", tmp_path / "ptt_window.json")
    monkeypatch.setattr(ui, "WRITE_POSITION_PATH", tmp_path / "write_window.json")
    monkeypatch.setattr(ui, "WRITE_SETTINGS_PATH", tmp_path / "write_settings.json")
    overlay = ui._SwiftPTTOverlay(mode="both")
    overlay.start()
    deadline = time.time() + 5
    while time.time() < deadline and not log.exists():
        time.sleep(0.05)
    overlay.close()
    assert log.read_text(encoding="utf-8").splitlines() == [
        "both",
        str(tmp_path / "ptt_window.json"),
        str(tmp_path / "write_window.json"),
        str(tmp_path / "write_settings.json"),
    ]
