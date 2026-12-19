"""Always-on-top native subtitle window backed by a small AppKit helper."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SWIFT_SOURCE = REPO_ROOT / "tools" / "SubtitleWindow.swift"
BINARY = REPO_ROOT / ".cache" / "bin" / "SubtitleWindow"


class SubtitleWindowError(RuntimeError):
    """Raised when the native helper cannot be built or started."""


def ensure_binary() -> Path:
    if not SWIFT_SOURCE.exists():
        raise SubtitleWindowError(f"Missing helper source: {SWIFT_SOURCE}")
    if BINARY.exists() and BINARY.stat().st_mtime >= SWIFT_SOURCE.stat().st_mtime:
        return BINARY
    BINARY.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["swiftc", "-O", str(SWIFT_SOURCE), "-o", str(BINARY)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SubtitleWindowError(
            (result.stderr or "swiftc failed").strip()
        )
    return BINARY


def _clean(text: str) -> str:
    return text.replace("\t", " ").replace("\n", " ").replace("\r", " ").strip()


class SubtitleWindow:
    """Sends tab-separated English/Burmese lines to the floating window.

    ``primary`` selects which language is shown big/white: ``"my"`` (EN->MY,
    default: English small on top, Burmese big below) or ``"en"`` (MY->EN:
    English big white on top, Burmese small dimmed below).
    """

    def __init__(self, font: str = "Myanmar Sans Pro", primary: str = "my") -> None:
        self.font = font
        self.primary = "en" if primary == "en" else "my"
        self._process: subprocess.Popen[str] | None = None

    def start(self) -> None:
        if self._process is not None:
            return
        binary = ensure_binary()
        environment = dict(os.environ)
        environment["SUBTITLE_FONT"] = self.font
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
