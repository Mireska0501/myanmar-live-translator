"""Command-line entry point: capture, ASR, Burmese translation, subtitles."""

from __future__ import annotations

import argparse
import queue
import threading
import time
from typing import Any, Callable

from .asr import MockTranscriber, make_transcriber
from .capture import (
    AudioSource,
    SoundDeviceSource,
    WavFileSource,
    find_system_audio_input,
    list_devices,
)
from .dedup import dedup_text
from . import metrics
from .platform_support import (
    IS_MAC,
    default_tts_for_target,
    system_audio_help,
    virtual_mic_help,
)
from .translator import Translator, TranslatorError, warm_burmese
from .tts import HowardSpeaker
from .ui import SubtitleWindow, SubtitleWindowError
from .vad import UtteranceChunker, pcm_rms
from .web import StreamHub, StreamTTSWorker, start_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="myanmar-live-translator",
        description="Capture system audio and show live English to Burmese subtitles.",
    )
    parser.add_argument(
        "--source",
        choices=["auto", "blackhole", "loopback", "mic", "file"],
        default="auto",
        help=(
            "auto uses the system-audio input if present (BlackHole on Mac, "
            "VB-Cable / Stereo Mix on Windows), otherwise the default input; "
            "loopback forces the system-audio input"
        ),
    )
    parser.add_argument("--file", help="audio file for --source file")
    parser.add_argument("--device", help="sounddevice name fragment or index")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--no-asr", action="store_true", help="test capture without ASR")
    parser.add_argument(
        "--debug", action="store_true", help="print input audio level once per second"
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "ASR model (MLX Qwen3-ASR name on Mac, Whisper model on "
            "Windows/Linux; default: mlx-community/Qwen3-ASR-0.6B-8bit on "
            "Mac, tiny Whisper on Windows/Linux)"
        ),
    )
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
        help=(
            "serve a LAN page for the Burmese audio stream "
            "(Nara TTS on Windows/Linux, Howard TTS on Mac)"
        ),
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
    parser.add_argument(
        "--direction",
        choices=["en2my", "my2en"],
        default="en2my",
        help="en2my: system audio -> Burmese subtitles; my2en: mic/system audio Burmese -> English voice -> virtual mic",
    )
    parser.add_argument(
        "--virtual-device",
        help=(
            "MY->EN output virtual device (name fragment or index); "
            "default auto virtual device (BlackHole on Mac, VB-Cable on "
            "Windows)"
        ),
    )
    return parser


def _system_audio_or_exit(source: str) -> int | None:
    """Resolve the system-audio (loopback) input, or exit when forced.

    ``source`` is ``"blackhole"`` (explicit loopback request) or ``"auto"``
    (loopback preferred, default input as fallback).  The device name in
    the messages is platform-specific: BlackHole on Mac, VB-Cable /
    Stereo Mix on Windows.
    """

    device = find_system_audio_input()
    if device is None and source in {"blackhole", "loopback"}:
        raise SystemExit(f"System-audio input device not found. {system_audio_help()}")
    if device is None:
        print("Warning: system-audio input not found; using the default input device.")
    return device


def _resolve_source(args: argparse.Namespace) -> AudioSource:
    if args.source == "file":
        if not args.file:
            raise SystemExit("--source file requires --file PATH")
        return WavFileSource(args.file)

    if args.device is not None:
        device: int | None = (
            int(args.device) if args.device.isdigit() else _device_by_name(args.device)
        )
    elif args.source in {"auto", "blackhole", "loopback"}:
        device = _system_audio_or_exit(args.source)
    else:
        device = None
    return SoundDeviceSource(device=device)


def _device_by_name(name_part: str) -> int | None:
    for index, info in enumerate(list_devices()):
        if name_part.lower() in str(info.get("name", "")).lower():
            return index
    raise SystemExit(f"No input device matching {name_part!r}")


def _output_device_by_name(name_part: str) -> int | None:
    for index, info in enumerate(list_devices()):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        if name_part.lower() in str(info.get("name", "")).lower():
            return index
    raise SystemExit(f"No output device matching {name_part!r}")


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
    source_code: str = "EN",
    target_code: str = "MY",
    speak_source: bool = False,
    gate: Any | None = None,
    typed_queue: Any | None = None,
) -> None:
    """Capture -> chunk -> transcribe -> translate -> emit.

    ``gate`` (optional) is a push-to-talk switch: an ``Event`` (``is_set``)
    or a callable.  While closed, mic audio is dropped before VAD/ASR;
    pressing it starts a fresh turn, releasing it finalizes the held speech
    immediately (no silence wait).  Without a gate the source is always on.
    ``typed_queue`` (optional) receives ``(text, translate)`` tuples from the
    Write-to-talk window: they bypass ASR/VAD/the gate and go straight to
    translation + TTS (see :func:`_handle_text`).
    """
    previous = ""
    translator_lock = threading.Lock() if typed_queue is not None else None

    def handle(chunks: list[bytes], prev: str) -> str:
        for chunk in chunks:
            prev = _handle_chunk(
                chunk,
                transcriber,
                emit,
                prev,
                translator,
                window,
                stream_worker,
                source_code=source_code,
                target_code=target_code,
                speak_source=speak_source,
                translator_lock=translator_lock,
            )
        return prev

    text_stop = threading.Event()
    text_thread: threading.Thread | None = None
    if typed_queue is not None:

        def text_worker() -> None:
            while not text_stop.is_set():
                if should_stop is not None and should_stop():
                    return
                try:
                    item = typed_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is None:
                    return
                try:
                    text, translate_typed = item
                except (TypeError, ValueError):
                    continue
                _handle_text(
                    text,
                    translate=bool(translate_typed),
                    emit=emit,
                    translator=translator,
                    window=window,
                    stream_worker=stream_worker,
                    source_code=source_code,
                    target_code=target_code,
                    speak_source=speak_source,
                    translator_lock=translator_lock,
                )

        text_thread = threading.Thread(
            target=text_worker, daemon=True, name="typed-text"
        )
        text_thread.start()

    gate_open: Callable[[], bool] | None = None
    if gate is not None:
        if callable(gate):
            gate_open = lambda: bool(gate())  # noqa: E731
        else:
            gate_open = gate.is_set
    gate_was_open = False
    held = bytearray()
    stopped = False
    try:
        for pcm in source.frames():
            if should_stop is not None and should_stop():
                stopped = True
                break
            if not pcm:
                continue
            if gate_open is not None:
                is_open = gate_open()
                if is_open and not gate_was_open:
                    # Pressed: start a clean turn (no stale audio / overlap).
                    gate_was_open = True
                    held.clear()
                    chunker.reset()
                    previous = ""
                elif not is_open:
                    if gate_was_open:
                        # Released: confirm what was held right now.
                        gate_was_open = False
                        block = bytes(held)
                        held.clear()
                        if block:
                            previous = handle(chunker.feed(block), previous)
                            previous = handle(chunker.flush(), previous)
                        chunker.reset()
                    # Gate closed: ignore mic audio entirely (ambient noise).
                    continue
                if on_level is not None:
                    on_level(pcm_rms(pcm))
                held.extend(pcm)
                if len(held) >= chunker.max_bytes:
                    block = bytes(held)
                    held.clear()
                    previous = handle(chunker.feed(block), previous)
                continue
            if on_level is not None:
                on_level(pcm_rms(pcm))
            previous = handle(chunker.feed(pcm), previous)
        if not stopped:
            if gate_open is not None and gate_was_open and held:
                previous = handle(chunker.feed(bytes(held)), previous)
            previous = handle(chunker.flush(), previous)
    finally:
        text_stop.set()
        if text_thread is not None:
            text_thread.join(timeout=2.0)


def _handle_chunk(
    chunk: bytes,
    transcriber: Any,
    emit: Callable[[str], None],
    previous: str,
    translator: Any | None = None,
    window: Any | None = None,
    stream_worker: Any | None = None,
    source_code: str = "EN",
    target_code: str = "MY",
    speak_source: bool = False,
    translator_lock: Any | None = None,
) -> str:
    started = time.perf_counter()
    text = dedup_text(previous, transcriber.transcribe(chunk))
    metrics.record_stage("asr", time.perf_counter() - started)
    if not text:
        return previous
    # ASR is loaded by transcribe() above; now it is safe to load TTS in parallel.
    if stream_worker is not None:
        stream_worker.warm()
    stamp = time.strftime("%H:%M:%S")
    emit(f"[{stamp}] {source_code}: {text}")
    translated = ""
    if translator is not None:
        try:
            started = time.perf_counter()
            if translator_lock is not None:
                with translator_lock:
                    translated = translator.translate(text)
            else:
                translated = translator.translate(text)
            metrics.record_stage("translate", time.perf_counter() - started)
            if translated:
                if str(target_code).upper() == "MY":
                    translated = warm_burmese(translated)
                emit(f"[{stamp}] {target_code}: {translated}")
        except Exception as exc:
            metrics.count_error("translate")
            emit(f"[{stamp}] translation error: {exc}")
    elif speak_source:
        # Same-language run: no translator, TTS speaks the transcript itself.
        translated = text
    if window is not None:
        window.show(text, translated)
    if stream_worker is not None and translated:
        stream_worker.submit(translated, text if translator is not None else "")
    return f"{previous} {text}".strip()


def _handle_text(
    text: str,
    translate: bool,
    emit: Callable[[str], None],
    translator: Any | None = None,
    window: Any | None = None,
    stream_worker: Any | None = None,
    source_code: str = "EN",
    target_code: str = "MY",
    speak_source: bool = False,
    translator_lock: Any | None = None,
) -> None:
    """Send text typed in the Write-to-talk window through the pipeline.

    There is no ASR, no overlap de-dup and no repetition guard: the text is
    exactly what the user typed.  With ``translate=False`` it is treated as
    already being in the output language and goes straight to TTS.
    """
    text = " ".join(str(text or "").split())
    if not text:
        return
    if stream_worker is not None:
        stream_worker.warm()
    stamp = time.strftime("%H:%M:%S")
    if not translate:
        # Typed in the output language: speak it as-is (no translator).
        emit(f"[{stamp}] {target_code}: {text}")
        if window is not None:
            try:
                window.show("", text)
            except Exception:
                pass
        if stream_worker is not None:
            stream_worker.submit(text, "")
        return
    emit(f"[{stamp}] {source_code}: {text}")
    translated = ""
    if translator is not None:
        try:
            started = time.perf_counter()
            if translator_lock is not None:
                with translator_lock:
                    translated = translator.translate(text)
            else:
                translated = translator.translate(text)
            metrics.record_stage("translate", time.perf_counter() - started)
            if translated:
                if str(target_code).upper() == "MY":
                    translated = warm_burmese(translated)
                emit(f"[{stamp}] {target_code}: {translated}")
        except Exception as exc:
            metrics.count_error("translate")
            emit(f"[{stamp}] translation error: {exc}")
    elif speak_source:
        # Same-language run: no translator, TTS speaks the typed text itself.
        translated = text
    if window is not None:
        try:
            window.show(text, translated)
        except Exception:
            pass
    if stream_worker is not None and translated:
        stream_worker.submit(translated, text if translator is not None else "")


def _main_my2en(args: argparse.Namespace) -> int:
    """Burmese speech (mic or system audio) -> English voice into a virtual mic / stream."""
    from .capture import find_virtual_output, virtual_output_devices
    from .my_asr import make_my_asr
    from .my_pipeline import run_my_to_en
    from .my_translator import make_my_translator
    from .tts import LocalSpeakerSink

    translate = not args.english_only
    input_device: int | None = None
    if args.source == "file":
        if not args.file:
            raise SystemExit("--source file requires --file PATH")
        source: AudioSource = WavFileSource(args.file)
    elif args.source in ("auto", "blackhole", "loopback"):
        if args.device:
            input_device = (
                int(args.device) if args.device.isdigit() else _device_by_name(args.device)
            )
        else:
            input_device = _system_audio_or_exit(args.source)
        source = SoundDeviceSource(device=input_device)
    else:
        device: int | None = None
        if args.device:
            device = int(args.device) if args.device.isdigit() else _device_by_name(args.device)
        source = SoundDeviceSource(device=device)

    virtual_mic: int | None = None
    if translate:
        if args.virtual_device:
            if args.virtual_device.isdigit():
                virtual_mic = int(args.virtual_device)
            else:
                virtual_mic = _output_device_by_name(args.virtual_device)
        elif input_device is not None:
            # System audio input occupies one virtual device; the English
            # voice must go to a different virtual output device.
            virtual_mic = find_virtual_output(exclude=input_device)
        else:
            virtual_mic = find_virtual_output()
        if virtual_mic is None:
            if input_device is not None:
                names = ", ".join(f"{index}: {name}" for index, name in virtual_output_devices())
                raise SystemExit(
                    "System audio input needs a separate virtual mic output device "
                    f"(found only: {names or 'none'}). {virtual_mic_help()} "
                    "and pass --virtual-device."
                )
            raise SystemExit(
                f"Virtual mic output device not found. {virtual_mic_help()}"
            )
        if input_device is not None and virtual_mic == input_device:
            raise SystemExit(
                "System audio input and virtual mic output cannot be the same device. "
                f"{virtual_mic_help()} and pass --virtual-device, or use --source mic."
            )
    asr = make_my_asr()
    translator: Any | None = None
    tts: Any | None = None
    sink: Any | None = None
    hub: Any | None = None
    server: Any | None = None
    if translate:
        translator = make_my_translator()
        translator.load()
        # MY→EN voice: Kokoro (MLX) on Mac, Nara Mini v1 (ONNX CPU) elsewhere.
        if IS_MAC:
            from .kokoro import KokoroSpeaker

            tts = KokoroSpeaker()
            tts_name = "Kokoro am_liam"
        else:
            from .nara import NaraSpeaker

            tts = NaraSpeaker()
            tts_name = "Nara Mini v1 (shoon)"
        sink = LocalSpeakerSink(device=virtual_mic, channels=2)
    if args.web:
        hub = StreamHub(mode="my2en")
        server = start_server(
            hub,
            host=args.web_host,
            port=args.web_port,
            speed=args.tts_speed,
            mode="my2en",
        )
        print(
            f"Web audio: http://{args.web_host}:{args.web_port}/ "
            f"(English audio stream; MP3 fallback: /stream)",
            flush=True,
        )
    window: Any | None = None
    if not args.no_window:
        try:
            window = SubtitleWindow(font=args.font, primary="en" if translate else "my")
            window.start()
        except SubtitleWindowError as exc:
            print(f"Subtitle window unavailable: {exc}", flush=True)
            window = None
    print(
        "MY → EN listening (mic/system audio -> ASR (freococo / Raj) -> translator (VoxNexus / MyanmarTranslator / MyTranslation-300M) "
        f"-> {tts_name if translate else 'no TTS'} -> output device / stream). Press Ctrl+C to stop.",
        flush=True,
    )
    try:
        run_my_to_en(
            source,
            asr,
            translator,
            tts,
            sink,
            emit=_emit_line,
            window=window,
            hub=hub,
            translate=translate,
        )
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        asr.close()
        if translator is not None:
            translator.close()
        if tts is not None:
            tts.close()
        if sink is not None:
            sink.close()
        if window is not None:
            window.close()
        if hub is not None:
            hub.close()
        if server is not None:
            server.shutdown()
            server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        from .gui import launch

        return launch()
    if args.list_devices:
        for index, info in enumerate(list_devices()):
            print(f"{index}: {info.get('name')}  in={info.get('max_input_channels')}")
        return 0
    if args.direction == "my2en":
        return _main_my2en(args)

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
        MockTranscriber()
        if args.no_asr
        else make_transcriber(model_name=args.model, language=args.language)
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
        # EN→MY stream voice: Howard (MLX) on Mac, Nara Mini v1 (ONNX) elsewhere.
        if IS_MAC:
            stream_speaker: Any = HowardSpeaker(device=None)
            stream_tts_name = "Howard TTS"
        else:
            from .nara import NaraStreamSpeaker

            stream_speaker = NaraStreamSpeaker()
            stream_tts_name = "Nara TTS"
        stream_worker = StreamTTSWorker(hub, stream_speaker)
        server = start_server(
            hub,
            host=args.web_host,
            port=args.web_port,
            speed=args.tts_speed,
        )
        print(
            f"Web audio: http://{args.web_host}:{args.web_port}/ "
            f"({stream_tts_name} on server; MP3 fallback: /stream)",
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
