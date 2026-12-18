"""Command-line entry point: capture, ASR, Burmese translation, subtitles."""

from __future__ import annotations

import argparse
import time
from typing import Any, Callable

from .asr import ASR_MODEL, MockTranscriber, Transcriber
from .capture import (
    AudioSource,
    SoundDeviceSource,
    WavFileSource,
    find_device,
    list_devices,
)
from .dedup import dedup_text
from .translator import Translator, TranslatorError, warm_burmese
from .tts import HowardSpeaker
from .ui import SubtitleWindow, SubtitleWindowError
from .vad import UtteranceChunker, pcm_rms
from .web import StreamHub, StreamTTSWorker, start_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="live-subtitle",
        description="Capture system audio and show live English to Burmese subtitles.",
    )
    parser.add_argument(
        "--source",
        choices=["auto", "blackhole", "mic", "file"],
        default="auto",
        help="auto uses BlackHole if present, otherwise the default input",
    )
    parser.add_argument("--file", help="audio file for --source file")
    parser.add_argument("--device", help="sounddevice name fragment or index")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--no-asr", action="store_true", help="test capture without MLX")
    parser.add_argument(
        "--debug", action="store_true", help="print input audio level once per second"
    )
    parser.add_argument("--model", default=ASR_MODEL)
    parser.add_argument("--language", default="English")
    parser.add_argument("--chunk-max", type=float, default=4.0)
    parser.add_argument("--min-seconds", type=float, default=0.5)
    parser.add_argument("--silence-ms", type=int, default=350)
    parser.add_argument("--overlap-ms", type=int, default=400)
    parser.add_argument("--threshold", type=float, default=0.003)
    parser.add_argument("--noise-factor", type=float, default=1.5)
    parser.add_argument(
        "--english-only", action="store_true", help="skip Burmese translation"
    )
    parser.add_argument("--vox-cli", help="override VoxNexus CLI path")
    parser.add_argument("--vox-model", help="override VoxNexus GGUF path")
    parser.add_argument("--no-window", action="store_true", help="terminal output only")
    parser.add_argument("--font", default="Myanmar Sans Pro", help="Burmese font for the window")
    parser.add_argument(
        "--web",
        action="store_true",
        help="serve a LAN page for the Burmese audio stream (Howard TTS on this Mac)",
    )
    parser.add_argument("--web-host", default="0.0.0.0")
    parser.add_argument("--web-port", type=int, default=8765)
    parser.add_argument(
        "--tts-speed",
        type=float,
        default=1.25,
        help="playback speed of the Burmese audio stream (default 1.25x, pitch preserved)",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="open the Gradio web UI (start/stop, live subtitles, options)",
    )
    return parser


def _resolve_source(args: argparse.Namespace) -> AudioSource:
    if args.source == "file":
        if not args.file:
            raise SystemExit("--source file requires --file PATH")
        return WavFileSource(args.file)

    if args.device is not None:
        device: int | None = (
            int(args.device) if args.device.isdigit() else _device_by_name(args.device)
        )
    elif args.source in {"auto", "blackhole"}:
        device = find_device("blackhole")
        if device is None and args.source == "blackhole":
            raise SystemExit(
                "BlackHole input device not found. Install it with: brew install --cask blackhole-2ch"
            )
        if device is None:
            print("Warning: BlackHole not found; using the default input device.")
    else:
        device = None
    return SoundDeviceSource(device=device)


def _device_by_name(name_part: str) -> int | None:
    for index, info in enumerate(list_devices()):
        if name_part.lower() in str(info.get("name", "")).lower():
            return index
    raise SystemExit(f"No input device matching {name_part!r}")


def _emit_line(line: str) -> None:
    print(line, flush=True)


def run(
    source: AudioSource,
    chunker: UtteranceChunker,
    transcriber: Any,
    emit: Callable[[str], None] = _emit_line,
    on_level: Callable[[float], None] | None = None,
    translator: Any | None = None,
    window: Any | None = None,
    stream_worker: Any | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> None:
    previous = ""
    for pcm in source.frames():
        if should_stop is not None and should_stop():
            return
        if on_level is not None:
            on_level(pcm_rms(pcm))
        for chunk in chunker.feed(pcm):
            previous = _handle_chunk(
                chunk, transcriber, emit, previous, translator, window, stream_worker
            )
    for chunk in chunker.flush():
        previous = _handle_chunk(
            chunk,
            transcriber=transcriber,
            emit=emit,
            previous=previous,
            translator=translator,
            window=window,
            stream_worker=stream_worker,
        )


def _handle_chunk(
    chunk: bytes,
    transcriber: Any,
    emit: Callable[[str], None],
    previous: str,
    translator: Any | None = None,
    window: Any | None = None,
    stream_worker: Any | None = None,
) -> str:
    text = dedup_text(previous, transcriber.transcribe(chunk))
    if not text:
        return previous
    # ASR is loaded by transcribe() above; now it is safe to load TTS in parallel.
    if stream_worker is not None:
        stream_worker.warm()
    stamp = time.strftime("%H:%M:%S")
    emit(f"[{stamp}] EN: {text}")
    translated = ""
    if translator is not None:
        try:
            translated = translator.translate(text)
            if translated:
                translated = warm_burmese(translated)
                emit(f"[{stamp}] MY: {translated}")
        except Exception as exc:
            emit(f"[{stamp}] translation error: {exc}")
    if window is not None:
        window.show(text, translated)
    if stream_worker is not None and translated:
        stream_worker.submit(translated)
    return f"{previous} {text}".strip()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        from .gui import launch

        return launch()
    if args.list_devices:
        for index, info in enumerate(list_devices()):
            print(f"{index}: {info.get('name')}  in={info.get('max_input_channels')}")
        return 0

    source = _resolve_source(args)
    chunker = UtteranceChunker(
        max_seconds=args.chunk_max,
        min_seconds=args.min_seconds,
        silence_ms=args.silence_ms,
        overlap_ms=args.overlap_ms,
        threshold=args.threshold,
        noise_factor=args.noise_factor,
    )
    transcriber: Any = (
        MockTranscriber() if args.no_asr else Transcriber(model_name=args.model, language=args.language)
    )
    on_level = None
    if args.debug:
        count = 0

        def report(level: float) -> None:
            nonlocal count
            count += 1
            if count % 10 == 0:
                print(f"input level: {level:.4f}", flush=True)

        on_level = report
        print("Debug: showing input level once per second.", flush=True)

    translator: Any | None = None
    if args.english_only:
        print("English only (--english-only).", flush=True)
    elif args.no_asr:
        print("Translation skipped in --no-asr mode.", flush=True)
    else:
        try:
            translator = Translator(cli=args.vox_cli, model=args.vox_model)
            translator.start()
        except TranslatorError as exc:
            print(f"Translation unavailable: {exc}", flush=True)
            translator = None

    window: Any | None = None
    if not args.no_window:
        try:
            window = SubtitleWindow(font=args.font)
            window.start()
        except SubtitleWindowError as exc:
            print(f"Subtitle window unavailable: {exc}", flush=True)
            window = None

    stream_worker: Any | None = None
    server: Any | None = None
    if args.web:
        hub = StreamHub()
        stream_worker = StreamTTSWorker(hub, HowardSpeaker(device=None))
        server = start_server(
            hub,
            host=args.web_host,
            port=args.web_port,
            speed=args.tts_speed,
        )
        print(
            f"Web audio: http://{args.web_host}:{args.web_port}/ "
            f"(Howard TTS on server; MP3 fallback: /stream)",
            flush=True,
        )

    print("Listening. Press Ctrl+C to stop.", flush=True)
    try:
        run(
            source,
            chunker,
            transcriber,
            on_level=on_level,
            translator=translator,
            window=window,
            stream_worker=stream_worker,
        )
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if translator is not None:
            translator.close()
        if window is not None:
            window.close()
        if stream_worker is not None:
            stream_worker.stop(wait=(args.source == "file"))
        if server is not None:
            server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
