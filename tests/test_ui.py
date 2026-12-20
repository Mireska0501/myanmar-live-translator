from live_subtitle import ui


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

    window = ui.SubtitleWindow()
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

    window = ui.SubtitleWindow(primary="en")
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

    window = ui.SubtitleWindow(primary="en", offset=(0, 300))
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

    window = ui.SubtitleWindow()
    window.start()
    window.close()
    assert log.read_text(encoding="utf-8") == "none"


def test_ptt_overlay_handle_line_dispatches_callbacks():
    events = []
    overlay = ui.PTTOverlay(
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
    overlay = ui.PTTOverlay(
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
    overlay = ui.PTTOverlay()
    overlay.start()
    deadline = time.time() + 5
    while time.time() < deadline and not log.exists():
        time.sleep(0.05)
    overlay.close()
    assert log.read_text(encoding="utf-8").strip() == str(tmp_path / "ptt_window.json")
