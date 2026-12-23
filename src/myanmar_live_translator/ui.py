"""Always-on-top subtitle window and push-to-talk overlay.

On macOS the windows are backed by small AppKit helpers compiled with
``swiftc`` (``tools/SubtitleWindow.swift``, ``tools/PTTWindow.swift``).
On Windows/Linux the same classes are backed by Tkinter (bundled with
CPython on Windows): always-on-top borderless windows driven from a
dedicated event-loop thread, with the identical public interface, so the
CLI and GUI do not care which backend they got.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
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


class _SwiftSubtitleWindow:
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


class _SwiftPTTOverlay:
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

# ---------------------------------------------------------------------------
# Tkinter backend (Windows / Linux)
# ---------------------------------------------------------------------------
# One shared Tk event loop per process (a single Tcl interpreter): all
# widget work happens on its thread; other threads post callables into a
# queue that the loop drains with ``after()``.  Public classes below have
# the same constructor / method names as the Swift ones above.

_TK_LOCK = threading.Lock()
_TK_STATE: dict[str, Any] = {
    "root": None,
    "queue": None,
    "ready": None,
    "error": None,
    "thread": None,
}


def _tk_ensure() -> "queue.Queue[Callable[[], None] | None]":
    """Start the shared Tk event loop (once per process); return its queue."""

    with _TK_LOCK:
        if _TK_STATE["queue"] is not None:
            if _TK_STATE.get("error"):
                raise SubtitleWindowError(str(_TK_STATE["error"]))
            return _TK_STATE["queue"]
        cmd_queue: queue.Queue[Callable[[], None] | None] = queue.Queue()
        ready = threading.Event()
        _TK_STATE.update(queue=cmd_queue, ready=ready)
        thread = threading.Thread(
            target=_tk_main, args=(cmd_queue, ready), daemon=True, name="tk-overlay"
        )
        thread.start()
        _TK_STATE["thread"] = thread
    if not ready.wait(timeout=10):
        raise SubtitleWindowError("Tkinter event loop did not start")
    if _TK_STATE.get("error"):
        raise SubtitleWindowError(str(_TK_STATE["error"]))
    return cmd_queue


def _tk_main(
    cmd_queue: "queue.Queue[Callable[[], None] | None]",
    ready: threading.Event,
) -> None:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        _TK_STATE["root"] = root
    except Exception as exc:  # Tkinter missing (e.g. minimal Linux install)
        _TK_STATE["error"] = f"Tkinter unavailable: {exc}"
        ready.set()
        return
    ready.set()

    def pump() -> None:
        while True:
            try:
                item = cmd_queue.get_nowait()
            except queue.Empty:
                break
            if item is None:
                root.quit()
                return
            try:
                item()
            except Exception:
                pass
        root.after(50, pump)

    root.after(50, pump)
    try:
        root.mainloop()
    except Exception:
        pass


def _tk_font_family(preferred: str) -> str:
    """Best available Tk font family for Burmese text."""

    try:
        import tkinter.font as tkfont

        available = set(tkfont.families())
    except Exception:
        return "TkDefaultFont"
    for name in (
        preferred,
        "Myanmar Text",  # Windows Burmese font
        "Myanmar Sans Pro",
        "Noto Sans Myanmar",
        "Segoe UI",
    ):
        if name in available:
            return name
    return "TkDefaultFont"


def _tk_load_position(path: Path) -> tuple[int, int] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return int(data["x"]), int(data["y"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _tk_save_position(path: Path, x: int, y: int) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    except OSError:
        pass


def _tk_make_draggable(window: Any, on_moved: Callable[[int, int], None]) -> None:
    """Let the user drag a borderless window by any of its widgets."""

    state: dict[str, int] = {}

    def press(event: Any) -> None:
        state["x"] = int(event.x_root)
        state["y"] = int(event.y_root)
        state["wx"] = window.winfo_x()
        state["wy"] = window.winfo_y()

    def drag(event: Any) -> None:
        if "x" not in state:
            return
        x = state["wx"] + (int(event.x_root) - state["x"])
        y = state["wy"] + (int(event.y_root) - state["y"])
        window.geometry(f"+{x}+{y}")

    def release(event: Any) -> None:
        on_moved(window.winfo_x(), window.winfo_y())

    for widget in (window, *window.winfo_children()):
        try:
            widget.bind("<ButtonPress-1>", press)
            widget.bind("<B1-Motion>", drag)
            widget.bind("<ButtonRelease-1>", release)
        except Exception:
            pass


class _TkSubtitleWindow:
    """Tkinter floating subtitle window (same API as the Swift one)."""

    def __init__(
        self,
        font: str = "Myanmar Sans Pro",
        primary: str = "my",
        offset: tuple[int, int] | None = None,
    ) -> None:
        self.font = font
        self.primary = "en" if primary == "en" else "my"
        self.offset = offset
        self._queue: queue.Queue[Callable[[], None] | None] | None = None
        self._window: Any | None = None
        self._labels: tuple[Any, Any] | None = None
        self._started = threading.Event()

    def start(self) -> None:
        if self._queue is not None:
            return
        self._queue = _tk_ensure()
        queue_ = self._queue

        def build() -> None:
            import tkinter as tk
            from tkinter import font as tkfont

            root = _TK_STATE["root"]
            win = tk.Toplevel(root)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.configure(bg="black")
            try:
                win.attributes("-alpha", 0.92)
            except Exception:
                pass
            family = _tk_font_family(self.font)
            big = tkfont.Font(family=family, size=28, weight="bold")
            small = tkfont.Font(family=family, size=15)
            top = tk.Label(
                win, bg="black", fg="#bbbbbb", font=small,
                wraplength=900, justify="center",
            )
            bottom = tk.Label(
                win, bg="black", fg="white", font=big,
                wraplength=900, justify="center",
            )
            top.pack(padx=16, pady=(10, 0))
            bottom.pack(padx=16, pady=(0, 10))
            self._window = win
            self._labels = (top, bottom)
            win.update_idletasks()
            width = win.winfo_reqwidth()
            height = win.winfo_reqheight()
            screen_w = win.winfo_screenwidth()
            screen_h = win.winfo_screenheight()
            dx, dy = self.offset or (0, 0)
            x = max(0, (screen_w - width) // 2 + dx)
            y = max(0, screen_h - height - 80 + dy)
            win.geometry(f"{width}x{height}+{x}+{y}")
            _tk_make_draggable(win, lambda nx, ny: None)
            self._started.set()

        queue_.put(build)
        if not self._started.wait(timeout=10):
            raise SubtitleWindowError("Subtitle window did not open")

    def show(self, english: str, burmese: str) -> None:
        queue_ = self._queue
        if queue_ is None:
            return

        def update() -> None:
            labels = self._labels
            if labels is None:
                return
            top, bottom = labels
            if self.primary == "en":
                top.configure(text=_clean(english), fg="white")
                bottom.configure(text=_clean(burmese), fg="#bbbbbb")
            else:
                top.configure(text=_clean(english), fg="#bbbbbb")
                bottom.configure(text=_clean(burmese), fg="white")
            win = self._window
            if win is not None:
                win.update_idletasks()
                width = win.winfo_reqwidth()
                height = win.winfo_reqheight()
                x = win.winfo_x()
                y = win.winfo_y()
                win.geometry(f"{width}x{height}+{x}+{y}")

        queue_.put(update)

    def close(self) -> None:
        queue_ = self._queue
        if queue_ is None:
            return
        self._queue = None

        def destroy() -> None:
            win = self._window
            self._window = None
            self._labels = None
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass

        queue_.put(destroy)


class _TkPTTOverlay:
    """Tkinter push-to-talk / write-to-talk overlay (same API as Swift)."""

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
        self.lock_busy = False
        self._busy = False
        self._queue: queue.Queue[Callable[[], None] | None] | None = None
        self._ptt_win: Any | None = None
        self._write_win: Any | None = None
        self._ptt_button: Any | None = None
        self._write_entry: Any | None = None
        self._write_translate: Any | None = None
        self._write_status: Any | None = None
        self._started = threading.Event()

    def start(self) -> None:
        if self._queue is not None:
            return
        try:
            self._queue = _tk_ensure()
        except SubtitleWindowError as exc:
            raise PTTOverlayError(str(exc)) from exc
        queue_ = self._queue

        def build() -> None:
            import tkinter as tk
            from tkinter import font as tkfont

            root = _TK_STATE["root"]
            family = _tk_font_family(self.font)
            if self.mode in ("ptt", "both"):
                win = tk.Toplevel(root)
                win.overrideredirect(True)
                win.attributes("-topmost", True)
                win.configure(bg="#1c1c1c")
                button = tk.Button(
                    win,
                    text="ပြောရန် ဖိထားပါ",
                    font=tkfont.Font(family=family, size=15, weight="bold"),
                    bg="#2d6a4f",
                    fg="white",
                    activebackground="#40916c",
                    relief="flat",
                    padx=18,
                    pady=12,
                )
                button.pack(padx=6, pady=6)
                button.bind("<ButtonPress-1>", lambda e: self._press())
                button.bind("<ButtonRelease-1>", lambda e: self._release())
                self._ptt_win = win
                self._ptt_button = button
                pos = _tk_load_position(PTT_POSITION_PATH)
                win.update_idletasks()
                x, y = pos or (win.winfo_screenwidth() - win.winfo_reqwidth() - 24, 24)
                win.geometry(f"+{x}+{y}")
                _tk_make_draggable(
                    win, lambda nx, ny: _tk_save_position(PTT_POSITION_PATH, nx, ny)
                )
            if self.mode in ("write", "both"):
                win = tk.Toplevel(root)
                win.overrideredirect(True)
                win.attributes("-topmost", True)
                win.configure(bg="#1c1c1c")
                translate_var = tk.BooleanVar(value=self._load_write_translate())
                entry = tk.Entry(
                    win,
                    font=tkfont.Font(family=family, size=14),
                    bg="#2b2b2b",
                    fg="white",
                    insertbackground="white",
                    relief="flat",
                    width=48,
                )
                entry.pack(padx=10, pady=(10, 2), fill="x")
                check = tk.Checkbutton(
                    win,
                    text="ဘာသာပြန်",
                    variable=translate_var,
                    bg="#1c1c1c",
                    fg="#dddddd",
                    selectcolor="#1c1c1c",
                    activebackground="#1c1c1c",
                    font=tkfont.Font(family=family, size=12),
                    command=lambda: self._save_write_translate(bool(translate_var.get())),
                )
                check.pack(padx=10, pady=2, anchor="w")
                status = tk.Label(
                    win, text="", bg="#1c1c1c", fg="#888888",
                    font=tkfont.Font(family=family, size=11),
                )
                status.pack(padx=10, pady=(0, 8), anchor="w")
                entry.bind("<Return>", lambda e: self._submit_text())
                self._write_win = win
                self._write_entry = entry
                self._write_translate = translate_var
                self._write_status = status
                pos = _tk_load_position(WRITE_POSITION_PATH)
                win.update_idletasks()
                x, y = pos or (24, win.winfo_screenheight() - win.winfo_reqheight() - 80)
                win.geometry(f"+{x}+{y}")
                _tk_make_draggable(
                    win, lambda nx, ny: _tk_save_position(WRITE_POSITION_PATH, nx, ny)
                )
            self._started.set()

        queue_.put(build)
        if not self._started.wait(timeout=10):
            raise PTTOverlayError("Push-to-talk overlay did not open")

    def _load_write_translate(self) -> bool:
        try:
            data = json.loads(WRITE_SETTINGS_PATH.read_text(encoding="utf-8"))
            return bool(data.get("translate", True))
        except (OSError, ValueError, KeyError, TypeError):
            return True

    def _save_write_translate(self, value: bool) -> None:
        try:
            WRITE_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            WRITE_SETTINGS_PATH.write_text(
                json.dumps({"translate": value}), encoding="utf-8"
            )
        except OSError:
            pass

    def _fire(self, callback: Callable[..., Any] | None, *args: Any) -> bool:
        if callback is None:
            return False
        try:
            return bool(callback(*args))
        except Exception:
            return False

    def _press(self) -> None:
        # Robots mode ignores presses while the robot is busy answering.
        if self.lock_busy and self._busy:
            return
        self._fire(self.on_press)
        if self._ptt_button is not None:
            try:
                self._ptt_button.configure(bg="#e76f51", text="●  နားထောင်နေတယ်")
            except Exception:
                pass

    def _release(self) -> None:
        self._fire(self.on_release)
        if self._ptt_button is not None:
            try:
                self._ptt_button.configure(bg="#2d6a4f", text="ပြောရန် ဖိထားပါ")
            except Exception:
                pass

    def _submit_text(self) -> None:
        entry = self._write_entry
        if entry is None:
            return
        try:
            text = entry.get().strip()
        except Exception:
            return
        if not text:
            return
        translate = True
        if self._write_translate is not None:
            try:
                translate = bool(self._write_translate.get())
            except Exception:
                pass
        ok = self._fire(self.on_text, text, translate)
        self.set_state("ok" if ok else "err")
        if ok:
            try:
                entry.delete(0, "end")
            except Exception:
                pass

    def set_state(self, state: str) -> None:
        queue_ = self._queue
        if queue_ is None:
            return
        self._busy = state == "busy"

        def update() -> None:
            if state == "busy" and self._ptt_button is not None:
                try:
                    self._ptt_button.configure(bg="#555555", text="… စောင့်နေတယ်")
                except Exception:
                    pass
            if self._write_status is not None:
                try:
                    self._write_status.configure(
                        text={
                            "ok": "✓ ပို့ပြီး",
                            "err": "✗ မပို့နိုင်ပါ",
                            "busy": "… လုပ်နေတယ်",
                            "idle": "",
                        }.get(state, "")
                    )
                except Exception:
                    pass

        queue_.put(update)

    def close(self) -> None:
        queue_ = self._queue
        if queue_ is None:
            return
        self._queue = None

        def destroy() -> None:
            for win in (self._ptt_win, self._write_win):
                if win is not None:
                    try:
                        win.destroy()
                    except Exception:
                        pass
            self._ptt_win = None
            self._write_win = None
            self._ptt_button = None
            self._write_entry = None
            self._write_status = None

        queue_.put(destroy)


# Public names: Swift helpers on macOS, Tkinter everywhere else.
if sys.platform == "darwin":
    SubtitleWindow = _SwiftSubtitleWindow
    PTTOverlay = _SwiftPTTOverlay
else:
    SubtitleWindow = _TkSubtitleWindow
    PTTOverlay = _TkPTTOverlay
