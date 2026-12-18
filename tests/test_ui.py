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

    assert "hello\tမင်္ဂလာ" in log.read_text(encoding="utf-8")


def test_clean_removes_protocol_characters():
    assert ui._clean("a\tb\nc") == "a b c"
