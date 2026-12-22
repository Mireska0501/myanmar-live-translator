"""Always-on-top native subtitle window backed by a small AppKit helper."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
SWIFT_SOURCE = REPO_ROOT / "tools" / "SubtitleWindow.swift"
BINARY = REPO_ROOT / ".cache" / "bin" / "SubtitleWindow"
PTT_SWIFT_SOURCE = REPO_ROOT / "tools" / "PTTWindow.swift"
PTT_BINARY = REPO_ROOT / ".cache" / "bin" / "PTTWindow"
# Last dragged position of the PTT panel (JSON {"x","y"}, Cocoa coordinates).
PTT_POSITION_PATH = REPO_ROOT / ".cache" / "ptt_window.json"
# Last dragged position of the Write-to-talk window (JSON {"x","y"}).
WRITE_POSITION_PATH = REPO_ROOT / ".cache" / "write_window.json"
# Write-to-talk "ဘာသာပြန်" checkbox state (JSON {"translate": bool}).
WRITE_SETTINGS_PATH = REPO_ROOT / ".cache" / "write_settings.json"


class SubtitleWindowError(RuntimeError):
    """Raised when the native helper cannot be built or started."""


class PTTOverlayError(RuntimeError):
    """Raised when the push-to-talk overlay helper cannot be built or started."""


def _ensure_binary(source: Path, binary: Path) -> Path:
    if not source.exists():
        raise SubtitleWindowError(f"Missing helper source: {source}")
    if binary.exists() and binary.stat().st_mtime >= source.stat().st_mtime:
        return binary
    binary.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["swiftc", "-O", str(source), "-o", str(binary)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SubtitleWindowError(
            (result.stderr or "swiftc failed").strip()
        )
    return binary


def ensure_binary() -> Path:
    return _ensure_binary(SWIFT_SOURCE, BINARY)


def ensure_ptt_binary() -> Path:
    return _ensure_binary(PTT_SWIFT_SOURCE, PTT_BINARY)


def _clean(text: str) -> str:
    return text.replace("\t", " ").replace("\n", " ").replace("\r", " ").strip()


class SubtitleWindow:
    """Sends tab-separated English/Burmese lines to the floating window.

    ``primary`` selects which language is shown big/white: ``"my"`` (EN->MY,
    default: English small on top, Burmese big below) or ``"en"`` (MY->EN:
    English big white on top, Burmese small dimmed below).
    """

    def __init__(
        self,
        font: str = "Myanmar Sans Pro",
        primary: str = "my",
        offset: tuple[int, int] | None = None,
    ) -> None:
        self.font = font
        self.primary = "en" if primary == "en" else "my"
        # Optional (dx, dy) shift from the default window position (Both mode
        # opens two windows so the two directions do not overlap).
        self.offset = offset
        self._process: subprocess.Popen[str] | None = None

    def start(self) -> None:
        if self._process is not None:
            return
        binary = ensure_binary()
        environment = dict(os.environ)
        environment["SUBTITLE_FONT"] = self.font
        if self.offset is not None:
            environment["SUBTITLE_WINDOW_OFFSET"] = f"{int(self.offset[0])},{int(self.offset[1])}"
        else:
            environment.pop("SUBTITLE_WINDOW_OFFSET", None)
        self._process = subprocess.Popen(
            [str(binary)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=environment,
        )

    def show(self, english: str, burmese: str) -> None:
        if self._process is None or self._process.poll() is not None:
            return
        assert self._process.stdin is not None
        try:
            self._process.stdin.write(
                f"{_clean(english)}\t{_clean(burmese)}\t{self.primary}\n"
            )
            self._process.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def close(self) -> None:
        if self._process is None:
            return
        process = self._process
        self._process = None
        if process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)


class PTTOverlay:
    """Always-on-top mic overlay helper (Push-to-talk and/or Write-to-talk).

    ``mode`` picks which windows the helper opens: ``"ptt"`` (hold-to-talk
    button), ``"write"`` (separate text-field window) or ``"both"``.
    Pressing the button makes the helper print ``down`` (on_press); releasing
    it prints ``up`` (on_release).  Sending text from the Write-to-talk window
    prints ``say<TAB><0|1><TAB>text`` (on_text(text, translate)); Python
    answers ``ok`` / ``err`` so the window can show a short status.  Python
    can send ``idle`` / ``busy`` / ``ok`` / ``err`` / ``quit`` back over stdin.
    """

    def __init__(
        self,
        on_press: Callable[[], None] | None = None,
        on_release: Callable[[], None] | None = None,
        on_text: Callable[[str, bool], bool] | None = None,
        mode: str = "ptt",
        font: str = "Myanmar Sans Pro",
    ) -> None:
        self.on_press = on_press
        self.on_release = on_release
        self.on_text = on_text
        self.mode = mode if mode in ("ptt", "write", "both") else "ptt"
        self.font = font
        # My Robots mode sets this before start(): the helper also ignores
        # presses during the short "busy" state right after release.
        self.lock_busy = False
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None

    def start(self) -> None:
        if self._process is not None:
            return
        try:
            binary = ensure_ptt_binary()
        except SubtitleWindowError as exc:
            raise PTTOverlayError(str(exc)) from exc
        environment = dict(os.environ)
        environment["SUBTITLE_FONT"] = self.font
        environment["PTT_MODE"] = self.mode
        if self.lock_busy:
            environment["PTT_LOCK_BUSY"] = "1"
        environment["PTT_POSITION_FILE"] = str(PTT_POSITION_PATH)
        environment["WRITE_POSITION_FILE"] = str(WRITE_POSITION_PATH)
        environment["WRITE_SETTINGS_FILE"] = str(WRITE_SETTINGS_PATH)
        self._process = subprocess.Popen(
            [str(binary)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env=environment,
        )
        self._reader = threading.Thread(
            target=self._read_loop,
            args=(self._process,),
            daemon=True,
            name="ptt-overlay-reader",
        )
        self._reader.start()

    def _read_loop(self, process: subprocess.Popen[str]) -> None:
        if process.stdout is None:
            return
        try:
            for line in process.stdout:
                self._handle_line(line)
        except (OSError, ValueError):
            pass

    def _fire(self, callback: Callable[..., Any] | None, *args: Any) -> bool:
        if callback is None:
            return False
        try:
            return bool(callback(*args))
        except Exception:
            return False

    def _handle_line(self, line: str) -> None:
        command = line.rstrip("\r\n")
        stripped = command.strip()
        if stripped == "down":
            self._fire(self.on_press)
        elif stripped == "up":
            self._fire(self.on_release)
        elif command.startswith("say\t"):
            parts = command.split("\t", 2)
            if len(parts) != 3:
                return
            text = parts[2].strip()
            translate = parts[1].strip() != "0"
            ok = False
            if text and self.on_text is not None:
                ok = self._fire(self.on_text, text, translate)
            self.set_state("ok" if ok else "err")

    def set_state(self, state: str) -> None:
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            return
        try:
            process.stdin.write(f"{state}\n")
            process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass

    def close(self) -> None:
        if self._process is None:
            return
        process = self._process
        self._process = None
        if process.stdin is not None:
            try:
                process.stdin.close()
            except (OSError, ValueError):
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        reader = self._reader
        self._reader = None
        if reader is not None and reader.is_alive():
            reader.join(timeout=1.0)
