"""Persistent VoxNexus-MT process for line-by-line English to Burmese."""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CLI = PROJECT_ROOT / "third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli"
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/VoxNexus-MT-0.6B-Q4_0.gguf"
SOURCE = "eng_Latn"
TARGET = "mya_Mymr"


def cli_path() -> Path:
    """Path of the VoxNexus CLI binary for this platform.

    On Windows the binary is ``voxnexus-mt-cli.exe``; MSVC multi-config
    builds put it in ``build/bin/Release/``, single-config (Ninja) builds
    in ``build/bin/``.  Prefer the one that exists, else the Release path
    (so the "not found" error names the usual location).
    """

    override = os.environ.get("VOXNEXUS_CLI")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = PROJECT_ROOT / "third_party/voxnexus-mt.cpp/build/bin"
        for candidate in (
            base / "Release/voxnexus-mt-cli.exe",
            base / "voxnexus-mt-cli.exe",
        ):
            if candidate.exists():
                return candidate
        return base / "Release/voxnexus-mt-cli.exe"
    return Path(str(DEFAULT_CLI))


def model_path() -> Path:
    return Path(os.environ.get("VOXNEXUS_MODEL", str(DEFAULT_MODEL)))


class TranslatorError(RuntimeError):
    """Raised when the VoxNexus process cannot translate."""


_WRITTEN_ENDING = re.compile(r"သည်(\s*။|\s*$)")


def warm_burmese(text: str) -> str:
    """Soften written-style sentence endings: final "သည်" -> "ပါတယ်".

    VoxNexus often ends sentences with formal written "သည်။"; spoken
    "ပါတယ်။" sounds warmer in the subtitle and in Howard TTS.  Only the
    sentence-ending "သည်" (followed by "။" or end of text) is replaced;
    "သည်" in the middle of a sentence stays as is.
    """
    if not text:
        return text
    return _WRITTEN_ENDING.sub(r"ပါတယ်\1", text)


class Translator:
    """Keeps one CLI process alive and translates one line per call."""

    def __init__(
        self,
        cli: str | Path | None = None,
        model: str | Path | None = None,
        source: str = SOURCE,
        target: str = TARGET,
        gpu_layers: int = -1,
        first_timeout: float = 90.0,
        timeout: float = 30.0,
    ) -> None:
        self.cli = Path(cli) if cli is not None else cli_path()
        self.model = Path(model) if model is not None else model_path()
        self.source = source
        self.target = target
        self.gpu_layers = gpu_layers
        self.first_timeout = first_timeout
        self.timeout = timeout
        self._process: subprocess.Popen[str] | None = None
        self._calls = 0
        self.last_latency = 0.0
        # Lines read from the CLI's stdout by a background thread.  The
        # original code used select.select() on the pipe, which only works
        # on sockets on Windows; a reader thread + queue works everywhere.
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._reader: threading.Thread | None = None

    def start(self) -> None:
        if self._process is not None:
            return
        if not self.cli.exists():
            raise TranslatorError(f"VoxNexus CLI not found: {self.cli}")
        if not self.model.exists():
            raise TranslatorError(f"VoxNexus model not found: {self.model}")
        self._process = subprocess.Popen(
            [
                str(self.cli),
                "--model", str(self.model),
                "--source", self.source,
                "--target", self.target,
                "--n-gpu-layers", str(self.gpu_layers),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._reader = threading.Thread(
            target=self._pump_stdout,
            args=(self._process,),
            daemon=True,
            name="voxnexus-reader",
        )
        self._reader.start()

    def _pump_stdout(self, process: subprocess.Popen[str]) -> None:
        """Feed stdout lines into the queue; None marks end-of-stream."""

        try:
            assert process.stdout is not None
            for line in process.stdout:
                self._lines.put(line)
        except (OSError, ValueError):
            pass
        finally:
            self._lines.put(None)

    def translate(self, text: str) -> str:
        if not text.strip():
            return ""
        if self._process is None:
            self.start()
        process = self._process
        assert process is not None and process.stdin is not None and process.stdout is not None
        if process.poll() is not None:
            raise TranslatorError(self._stderr(process))

        started = time.monotonic()
        process.stdin.write(text.replace("\n", " ") + "\n")
        process.stdin.flush()
        limit = self.first_timeout if self._calls == 0 else self.timeout
        try:
            line = self._lines.get(timeout=limit)
        except queue.Empty:
            raise TranslatorError(f"translation timed out after {limit:.0f}s")
        if line is None:
            raise TranslatorError(self._stderr(process) or "translator closed stdout")
        self._calls += 1
        if not line:
            raise TranslatorError(self._stderr(process) or "translator closed stdout")
        self.last_latency = time.monotonic() - started
        return line.strip()

    @staticmethod
    def _stderr(process: subprocess.Popen[str]) -> str:
        handle: TextIO | None = process.stderr
        if handle is None:
            return "translator failed"
        try:
            return handle.read().strip() or "translator failed"
        except (OSError, ValueError):
            return "translator failed"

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

    def __enter__(self) -> Translator:
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
