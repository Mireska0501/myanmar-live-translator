"""Gradio web UI for live English -> Burmese subtitles.

Run with:  ./run.sh --gui   (opens http://127.0.0.1:7860/)
The pipeline runs in a background thread; the page polls its state with gr.Timer.
"""

from __future__ import annotations

import re
import socket
import subprocess
import threading
from collections import deque
from typing import Any

from .asr import Transcriber
from .capture import SoundDeviceSource, find_device, list_devices, reload_devices
from .cli import run as run_pipeline
from .translator import Translator
from .tts import HowardSpeaker, LocalSpeakerSink, local_output_device
from .ui import SubtitleWindow, SubtitleWindowError
from .vad import UtteranceChunker
from .web import StreamHub, StreamTTSWorker, start_server

UI_PORT = 7860
STREAM_PORT = 8765
MAX_LINES = 40
EN_PATTERN = re.compile(r"^\[\d\d:\d\d:\d\d\] EN: (.*)$")
MY_PATTERN = re.compile(r"^\[\d\d:\d\d:\d\d\] MY: (.*)$")


def lan_ip() -> str:
    """Best-effort LAN address for the phone/other-device audio page."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        address = str(sock.getsockname()[0])
        sock.close()
        return address
    except OSError:
        return "127.0.0.1"


def _devices(refresh: bool) -> list[dict[str, Any]]:
    """Device list; ``refresh`` re-enumerates so newly connected AirPods show up."""
    try:
        return reload_devices() if refresh else list_devices()
    except Exception:
        return []


def input_devices(refresh: bool = False) -> list[tuple[str, str]]:
    """(label, value) choices for the microphone dropdown: Auto + every input device."""
    choices: list[tuple[str, str]] = [("Auto (system default input)", "default")]
    devices = _devices(refresh)
    for index, info in enumerate(devices):
        if int(info.get("max_input_channels", 0)) > 0:
            name = str(info.get("name", "Unknown"))
            choices.append((f"{index}: {name}", str(index)))
    return choices


def parse_mic_choice(choice: Any) -> int | None:
    """Turn a dropdown value into a sounddevice index (None = system default)."""
    if choice in (None, "", "default"):
        return None
    try:
        return int(choice)
    except (TypeError, ValueError):
        return None


def output_devices(refresh: bool = False) -> list[tuple[str, str]]:
    """(label, value) choices for the speaker dropdown.

    BlackHole / Multi-Output are skipped on purpose: playing TTS into the
    loopback device would feed the Burmese voice back into the ASR.
    """
    choices: list[tuple[str, str]] = [("Auto (MacBook Air Speakers / Built-in)", "auto")]
    devices = _devices(refresh)
    for index, info in enumerate(devices):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        name = str(info.get("name", "Unknown"))
        lowered = name.lower()
        if "blackhole" in lowered or "multi-output" in lowered:
            continue
        choices.append((f"{index}: {name}", str(index)))
    return choices


def parse_speaker_choice(choice: Any) -> tuple[bool, int | None]:
    """Return (auto, device_index) for a speaker dropdown value."""
    if choice in (None, "", "auto"):
        return True, None
    try:
        return False, int(choice)
    except (TypeError, ValueError):
        return True, None


def merge_choices(
    choices: list[tuple[str, str]], current: Any, fallback: str
) -> tuple[list[tuple[str, str]], str]:
    """Keep the current dropdown value if it still exists, else use fallback."""
    values = {value for _, value in choices}
    return choices, (current if current in values else fallback)


def start_keep_awake() -> Any | None:
    """Keep the Mac from idle-sleeping while a session runs.

    The display may still turn off (caffeinate without -d), but the pipeline,
    the overlay and the LAN audio stream keep running with the screen dark.
    """
    try:
        return subprocess.Popen(
            ["caffeinate", "-ims"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, OSError):
        return None


def stop_keep_awake(process: Any | None) -> None:
    if process is None:
        return
    try:
        process.terminate()
        process.wait(timeout=2)
    except Exception:
        pass


class Session:
    """Thread-safe state for one running pipeline, driven by the Gradio UI."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.status = "အဆင်သင့် — Start နှိပ်ပါ (ပထမအကြိမ် model များ တင် ~20–40s ကြာနိုင်တယ်)"
        self.english = ""
        self.burmese = ""
        self.lines: deque[str] = deque(maxlen=MAX_LINES)
        self.web_url = ""
        self.error = ""

    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "status": self.status,
                "english": self.english,
                "burmese": self.burmese,
                "lines": "\n".join(self.lines),
                "web_url": self.web_url,
                "error": self.error,
                "running": self.running(),
            }

    def set_status(self, status: str) -> None:
        with self.lock:
            self.status = status

    def add_line(self, line: str) -> None:
        with self.lock:
            self.lines.append(line)
            english = EN_PATTERN.match(line)
            if english:
                self.english = english.group(1)
                self.burmese = ""
            burmese = MY_PATTERN.match(line)
            if burmese:
                self.burmese = burmese.group(1)

    def start(
        self,
        source_kind: str,
        mic_device: int | None,
        audio_mode: str,
        speaker_device: int | None,
        english_only: bool,
        show_window: bool,
        speed: float,
    ) -> bool:
        if self.running():
            return False
        self.stop_event.clear()
        with self.lock:
            self.english = ""
            self.burmese = ""
            self.lines.clear()
            self.web_url = ""
            self.error = ""
        self.set_status("စတင်နေတယ် …")
        self.thread = threading.Thread(
            target=self._run,
            args=(
                source_kind,
                mic_device,
                audio_mode,
                speaker_device,
                english_only,
                show_window,
                speed,
            ),
            daemon=True,
            name="live-subtitle-session",
        )
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stop_event.set()
        if self.running():
            self.set_status("ရပ်နေတယ် …")

    def _run(
        self,
        source_kind: str,
        mic_device: int | None,
        audio_mode: str,
        speaker_device: int | None,
        english_only: bool,
        show_window: bool,
        speed: float,
    ) -> None:
        translator: Any | None = None
        window: Any | None = None
        tts_worker: Any | None = None
        server: Any | None = None
        hub: StreamHub | None = None
        awake: Any | None = None
        try:
            awake = start_keep_awake()
            # Pick up AirPods / Bluetooth devices connected after the app started.
            reload_devices()
            if source_kind == "mic":
                source: Any = SoundDeviceSource(device=mic_device)
                source_label = "Microphone"
                if mic_device is not None:
                    try:
                        source_label = f"Mic: {list_devices()[mic_device].get('name', mic_device)}"
                    except Exception:
                        source_label = f"Mic #{mic_device}"
                self.set_status("မော်ဒယ် တင်နေတယ် …")
            else:
                device = find_device("blackhole")
                if device is None:
                    raise RuntimeError(
                        "BlackHole input device မတွေ့ပါ — BlackHole 2ch install လုပ်ပြီး "
                        "Multi-Output Device ချိန်ထားရမယ်"
                    )
                source = SoundDeviceSource(device=device)
                source_label = "System audio (BlackHole)"
                self.set_status("မော်ဒယ် တင်နေတယ် …")

            chunker = UtteranceChunker()
            transcriber = Transcriber()
            if not english_only:
                self.set_status("မော်ဒယ် တင်နေတယ် — Translator (VoxNexus) …")
                translator = Translator()
                translator.start()
            if not self.stop_event.is_set():
                self.set_status("မော်ဒယ် တင်နေတယ် — ASR (Qwen3-ASR) …")
                transcriber.load()
            if show_window:
                try:
                    window = SubtitleWindow()
                    window.start()
                except SubtitleWindowError:
                    window = None

            audio_labels: list[str] = []
            local_sink: LocalSpeakerSink | None = None
            if audio_mode in ("stream", "both"):
                hub = StreamHub()
                server = start_server(
                    hub, host="0.0.0.0", port=STREAM_PORT, speed=speed
                )
                with self.lock:
                    self.web_url = f"http://{lan_ip()}:{STREAM_PORT}/"
                audio_labels.append("Stream")
            if audio_mode in ("speakers", "both"):
                speaker_name = "Speakers"
                if speaker_device is not None:
                    try:
                        speaker_name = f"Speakers: {list_devices()[speaker_device].get('name', speaker_device)}"
                    except Exception:
                        speaker_name = f"Speakers #{speaker_device}"
                local_sink = LocalSpeakerSink(device=speaker_device)
                audio_labels.append(speaker_name)
            if audio_mode in ("stream", "speakers", "both"):
                # One Howard model feeds both outputs (stream + local speakers).
                tts_worker = StreamTTSWorker(
                    hub, HowardSpeaker(device=None), local=local_sink
                )
                if not self.stop_event.is_set():
                    # Preload TTS now (after ASR finished loading, to avoid the
                    # concurrent tokenizer crash) so the first sentences are
                    # translated and spoken immediately when capture starts.
                    self.set_status("မော်ဒယ် တင်နေတယ် — TTS (Howard) …")
                    tts_worker.speaker.load()
                    tts_worker.start()

            if not self.stop_event.is_set():
                suffix = f" · 🔊 {' + '.join(audio_labels)}" if audio_labels else ""
                self.set_status(f"နားထောင်နေတယ် — {source_label}{suffix}")
            run_pipeline(
                source,
                chunker,
                transcriber,
                emit=self.add_line,
                translator=translator,
                window=window,
                stream_worker=tts_worker,
                should_stop=self.stop_event.is_set,
            )
        except Exception as exc:  # surfaced in the UI status box
            with self.lock:
                self.error = str(exc)
            self.set_status(f"error: {exc}")
        finally:
            if translator is not None:
                translator.close()
            if window is not None:
                window.close()
            if tts_worker is not None:
                tts_worker.stop(wait=False)
            if hub is not None:
                # Close open /pcm connections so browsers reconnect cleanly.
                hub.close()
            if server is not None:
                server.shutdown()
                server.server_close()
            stop_keep_awake(awake)
            if self.stop_event.is_set():
                self.set_status("ရပ်ထားတယ်")
            elif not self.error:
                self.set_status("ပြီးသွားပြီ")


def _web_markdown(url: str) -> str:
    if not url:
        return ""
    return (
        "### 🔊 ဖုန်း/တခြားစက်နဲ့ နားထောင်ရန်\n"
        f"Browser မှာ ဖွင့်ပါ: [{url}]({url})\n\n"
        "Mac ရဲ့ browser နဲ့ဖွင့်ရင် အသံပြန်ဖမ်းမိနိုင်တာမို့ LAN device က ပိုကောင်းပါတယ်။"
    )


SETUP_GUIDE = """
### Setup (တစ်ခါပဲ လုပ်ရမယ်)
1. **BlackHole 2ch** install လုပ်ပါ (system audio loopback)။
2. **Audio MIDI Setup** → `+` → **Create Multi-Output Device** → `MacBook Air Speakers` + `BlackHole 2ch` ကို အမှန်ခြစ်ပါ။
3. System Settings → Sound → Output ကို အဲဒီ **Multi-Output Device** ရွေးပါ။
4. Terminal (ဒါမှမဟုတ် ဒီ app ကို run နေတဲ့ app) ကို **Microphone permission** ပေးပါ။
5. Chrome (သို့) စက်ထဲက ဘယ်မီဒီယာ player မဆို English video/audio ဖွင့်ပြီး **Start** နှိပ်ပါ — မြန်မာစာသားက floating window နဲ့ ဒီ page မှာ ပေါ်လာမယ်။
"""


def build_ui() -> Any:
    import gradio as gr

    session = Session()

    def refresh() -> tuple[str, str, str, str, str, Any]:
        state = session.snapshot()
        status = state["status"]
        if state["running"]:
            status = "● " + status
        button = (
            gr.update(value="■ Stop", variant="stop")
            if state["running"]
            else gr.update(value="▶ Start", variant="primary")
        )
        return (
            status,
            state["english"],
            state["burmese"],
            state["lines"],
            _web_markdown(state["web_url"]),
            button,
        )

    def on_toggle(
        source_kind: str,
        mic_choice: Any,
        audio_mode: str,
        speaker_choice: Any,
        english_only: bool,
        show_window: bool,
        speed: float,
    ) -> tuple[str, str, str, str, str, Any]:
        if session.running():
            session.stop()
            return refresh()
        mic_device = parse_mic_choice(mic_choice) if source_kind == "mic" else None
        speaker_device: int | None = None
        if audio_mode in ("speakers", "both"):
            auto, index = parse_speaker_choice(speaker_choice)
            speaker_device = local_output_device() if auto else index
        session.start(
            source_kind,
            mic_device,
            audio_mode,
            speaker_device,
            bool(english_only),
            bool(show_window),
            float(speed),
        )
        return refresh()

    def can_refresh() -> bool:
        return not session.running()

    def on_source_change(kind: str, current_mic: Any) -> tuple[Any, Any]:
        show = kind == "mic"
        if not show:
            return gr.update(visible=False), gr.update(visible=False)
        choices, value = merge_choices(input_devices(refresh=can_refresh()), current_mic, "default")
        return (
            gr.update(visible=True, choices=choices, value=value),
            gr.update(visible=True),
        )

    def on_refresh_devices(current: Any) -> Any:
        choices, value = merge_choices(input_devices(refresh=can_refresh()), current, "default")
        return gr.update(choices=choices, value=value)

    def on_audio_mode_change(mode: str, current_speaker: Any) -> tuple[Any, Any]:
        show = mode in ("speakers", "both")
        if not show:
            return gr.update(visible=False), gr.update(visible=False)
        choices, value = merge_choices(
            output_devices(refresh=can_refresh()), current_speaker, "auto"
        )
        return (
            gr.update(visible=True, choices=choices, value=value),
            gr.update(visible=True),
        )

    def on_refresh_speakers(current: Any) -> Any:
        choices, value = merge_choices(output_devices(refresh=can_refresh()), current, "auto")
        return gr.update(choices=choices, value=value)

    def on_refresh_all(current_mic: Any, current_speaker: Any) -> tuple[Any, Any]:
        mic_choices, mic_value = merge_choices(
            input_devices(refresh=can_refresh()), current_mic, "default"
        )
        speaker_choices, speaker_value = merge_choices(
            output_devices(refresh=can_refresh()), current_speaker, "auto"
        )
        return (
            gr.update(choices=mic_choices, value=mic_value),
            gr.update(choices=speaker_choices, value=speaker_value),
        )

    with gr.Blocks(title="Live Subtitle — English → မြန်မာ") as demo:
        gr.Markdown(
            "# Live Subtitle — English → မြန်မာ\n"
            "Chrome မှာ ဖွင့်ထားတဲ့ English video ရဲ့ အသံကို မြန်မာစာသားအဖြစ် တိုက်ရိုက်ပြမယ်။"
        )
        with gr.Row():
            source_kind = gr.Radio(
                choices=[
                    ("System audio (BlackHole) — Chrome, VLC, QuickTime, မည်သည့်အသံမဆို", "blackhole"),
                    ("Microphone", "mic"),
                ],
                value="blackhole",
                label="Source / အသံရင်းမြစ်",
            )
        with gr.Row():
            mic_device = gr.Dropdown(
                choices=input_devices(),
                value="default",
                label="Microphone input / mic ရွေးရန်",
                info="မည်သည့် mic ကနေ အသံယူမလဲ — ရွေးပြီးမှ Start နှိပ်ပါ",
                visible=False,
                allow_custom_value=False,
            )
            mic_refresh = gr.Button("🔄 Refresh mic list", visible=False)
        with gr.Row():
            toggle_btn = gr.Button("▶ Start", variant="primary")
            refresh_all_btn = gr.Button("🔄 Refresh device list (mic + speakers)")
        status_box = gr.Textbox(
            label="Status / အခြေအနေ", interactive=False, lines=1
        )
        with gr.Row():
            english_box = gr.Textbox(
                label="English", interactive=False, lines=2
            )
            burmese_box = gr.Textbox(
                label="မြန်မာ", interactive=False, lines=2
            )
        with gr.Accordion("Options / ရွေးချယ်စရာများ", open=True):
            with gr.Row():
                english_only = gr.Checkbox(
                    label="English only (မြန်မာ မပြန်)", value=False
                )
                show_window = gr.Checkbox(
                    label="Floating subtitle window", value=True
                )
            audio_mode = gr.Radio(
                choices=[
                    ("Off — စာသားပဲ", "off"),
                    ("Browser Stream (LAN page)", "stream"),
                    ("Speakers (Mac local output)", "speakers"),
                    ("Both (Stream + Speakers)", "both"),
                ],
                value="stream",
                label="Audio output / အသံထွက်ပေါက်",
                info="Howard TTS အသံကို ဘယ်ဆီ ပို့မလဲ — Browser stream, Mac speaker, နှစ်ခုလုံး (သို့) ပိတ်",
            )
            with gr.Row():
                speaker_device = gr.Dropdown(
                    choices=output_devices(),
                    value="auto",
                    label="Speaker output / ဘယ်စက်ကနေ အသံထုတ်မလဲ",
                    info="Auto = MacBook Air Speakers / Built-in · AirPods, Bluetooth speaker စတဲ့ output device တွေ ရွေးလို့ရတယ်",
                    visible=False,
                    allow_custom_value=False,
                )
                speaker_refresh = gr.Button("🔄 Refresh speaker list", visible=False)
            speed = gr.Slider(
                minimum=0.5,
                maximum=2.0,
                value=1.25,
                step=0.05,
                label="TTS speed / အသံအမြန်နှုန်း (Browser Stream အတွက်)",
            )
        web_link = gr.Markdown("")
        history = gr.Textbox(
            label="History / မှတ်တမ်း", interactive=False, lines=10
        )
        with gr.Accordion("Setup guide / ပြင်ဆင်နည်း", open=False):
            gr.Markdown(SETUP_GUIDE)

        inputs = [
            source_kind,
            mic_device,
            audio_mode,
            speaker_device,
            english_only,
            show_window,
            speed,
        ]
        outputs = [status_box, english_box, burmese_box, history, web_link, toggle_btn]
        source_kind.change(
            on_source_change,
            inputs=[source_kind, mic_device],
            outputs=[mic_device, mic_refresh],
        )
        mic_refresh.click(on_refresh_devices, inputs=mic_device, outputs=mic_device)
        audio_mode.change(
            on_audio_mode_change,
            inputs=[audio_mode, speaker_device],
            outputs=[speaker_device, speaker_refresh],
        )
        speaker_refresh.click(
            on_refresh_speakers, inputs=speaker_device, outputs=speaker_device
        )
        refresh_all_btn.click(
            on_refresh_all,
            inputs=[mic_device, speaker_device],
            outputs=[mic_device, speaker_device],
        )
        toggle_btn.click(on_toggle, inputs=inputs, outputs=outputs)
        timer = gr.Timer(0.5)
        timer.tick(refresh, inputs=None, outputs=outputs)
    return demo


def launch(host: str = "127.0.0.1", port: int = UI_PORT, inbrowser: bool = True) -> int:
    demo = build_ui()
    demo.launch(
        server_name=host,
        server_port=port,
        inbrowser=inbrowser,
        show_error=True,
    )
    return 0
