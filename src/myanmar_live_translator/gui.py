"""Gradio web UI for live English -> Burmese subtitles.

Run with:  ./run.sh --gui   (opens http://127.0.0.1:7860/)
The pipeline runs in a background thread; the page polls its state with gr.Timer.
"""

from __future__ import annotations

import json
import os
import queue
import re
import socket
import subprocess
import threading
from collections import deque
from pathlib import Path
from typing import Any

from .asr import make_transcriber
from .platform_support import (
    IS_MAC,
    SYSTEM_AUDIO_LABEL,
    default_en_asr_id,
    default_tts_for_target,
    system_audio_help,
)
from .avatar import (
    AvatarUploadError,
    avatar_config,
    avatar_model_names,
    avatar_state,
    delete_avatar_model,
    save_avatar_model_choice,
)
from .capture import (
    VIRTUAL_OUTPUT_KEYWORDS,
    SoundDeviceSource,
    find_system_audio_input,
    find_virtual_output,
    list_devices,
    reload_devices,
)
from .cli import run as run_pipeline
from . import metrics
from .ollama_client import OllamaError, fetch_models as fetch_ollama_models, normalize_url
from .robots import (
    DEFAULT_MEMORY_TURNS as ROBOT_DEFAULT_MEMORY,
    DEFAULT_MODEL as ROBOT_DEFAULT_MODEL,
    DEFAULT_PROMPT as ROBOT_DEFAULT_PROMPT,
    DEFAULT_URL as ROBOT_DEFAULT_URL,
)
from .translator import Translator
from .tts import HowardSpeaker, LocalSpeakerSink, local_output_device
from .ui import PTTOverlay, PTTOverlayError, SubtitleWindow, SubtitleWindowError
from .vad import UtteranceChunker
from .web import StreamHub, StreamTTSWorker, start_server

PROJECT_ROOT = Path(__file__).resolve().parents[3]
# Last "Customize Models" selection, remembered across page reloads / restarts.
CUSTOM_MODELS_PATH = PROJECT_ROOT / ".cache/custom_models.json"
# Last "Audio output" checkbox + device selection, remembered across reloads.
OUTPUT_SETTINGS_PATH = PROJECT_ROOT / ".cache/output_settings.json"
UI_SETTINGS_PATH = PROJECT_ROOT / ".cache/ui_settings.json"
# "Both Customize" (EN→MY + MY→EN at the same time) selections + routing.
BOTH_MODELS_PATH = PROJECT_ROOT / ".cache/both_models.json"
BOTH_ROUTING_PATH = PROJECT_ROOT / ".cache/both_routing.json"
BOTH_DEFAULT_MODELS: dict[str, dict[str, str]] = {
    "en2my": {
        "asr": default_en_asr_id(),
        "translator": "mytranslation",
        "tts": "nara",
    },
    "my2en": {
        "asr": "frecoco",
        "translator": "myanmar",
        "tts": "kokoro" if IS_MAC else "nara",
    },
}
BOTH_DEFAULT_ROUTING: dict[str, str] = {
    "mic": "default",
    "speaker": "auto",
    "virtual": "2",
}
# "My Robots": MY ASR -> MY→EN translator -> Ollama LLM -> EN→MY translator -> MY TTS.
ROBOTS_MODELS_PATH = PROJECT_ROOT / ".cache/robots_models.json"
ROBOTS_ROUTING_PATH = PROJECT_ROOT / ".cache/robots_routing.json"
ROBOTS_ASR = frozenset({"frecoco", "raj", "nara_sar"})
ROBOTS_TRANSLATORS = frozenset({"voxnexus", "myanmar", "mytranslation"})
ROBOTS_TTS = frozenset({"howard", "nara"})
ROBOTS_DEFAULT_MODELS: dict[str, Any] = {
    "asr": "frecoco",
    "translator_in": "voxnexus",
    "translator_out": "voxnexus",
    "tts": "howard" if IS_MAC else "nara",
    "url": ROBOT_DEFAULT_URL,
    "model": ROBOT_DEFAULT_MODEL,
    "prompt": ROBOT_DEFAULT_PROMPT,
    "roleplay": "",
    "memory": ROBOT_DEFAULT_MEMORY,
}
ROBOTS_ROLEPLAY_MAX_CHARS = 4000
ROBOTS_ROLEPLAY_PLACEHOLDER = (
    "ဥပမာ — You are a patient English teacher in Yangon. After each answer, "
    "ask me one short follow-up question. / You are a pirate captain who "
    "speaks in playful pirate slang."
)
ROBOTS_DEFAULT_ROUTING: dict[str, str] = {
    "mic": "default",
    "speaker": "auto",
    "virtual": "2",
}
# Both mode opens two floating subtitle windows: EN→MY at the default
# position, MY→EN shifted up by this (dx, dy) so they do not overlap.
BOTH_MY2EN_WINDOW_OFFSET = (0, 300)
DEFAULT_AUDIO_MODES = ["stream"]
UI_PORT = 7860
STREAM_PORT = 8765
MAX_LINES = 40
EN_PATTERN = re.compile(r"^\[\d\d:\d\d:\d\d\] EN: (.*)$")
MY_PATTERN = re.compile(r"^\[\d\d:\d\d:\d\d\] MY: (.*)$")
LINE_PATTERN = re.compile(r"^\[\d\d:\d\d:\d\d\] ([A-Za-z][A-Za-z-]*): (.*)$")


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
    loopback device would feed the Burmese voice back into the ASR.  To use a
    BlackHole device as a virtual microphone pick the "virtual" audio mode
    (``virtual_output_choices`` / ``resolve_virtual_sink``) instead.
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


def my2en_output_choices(refresh: bool = False) -> list[tuple[str, str]]:
    """Output choices for MY->EN: virtual devices first, then speakers/AirPods.

    Virtual devices (BlackHole) feed OmeTV/OBS as a microphone; real outputs
    (MacBook Air Speakers, AirPods, ...) let you listen to the English voice
    directly (e.g. watching a Burmese YouTube video).  Multi-Output Device is
    skipped because it would feed the English voice back into BlackHole.
    """
    virtual: list[tuple[str, str]] = []
    others: list[tuple[str, str]] = []
    for index, info in enumerate(_devices(refresh)):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        name = str(info.get("name", "Unknown"))
        lowered = name.lower()
        if any(keyword in lowered for keyword in VIRTUAL_OUTPUT_KEYWORDS):
            virtual.append((f"{index}: {name}", str(index)))
        elif "multi-output" not in lowered:
            others.append((f"{index}: {name}", str(index)))
    return virtual + others


def virtual_output_choices(
    refresh: bool = False, exclude: int | None = None
) -> list[tuple[str, str]]:
    """(label, value) choices for the "Virtual mic (BlackHole)" output mode.

    Only virtual output devices (BlackHole, loopback, ...): the TTS voice is
    played into the virtual device so another app (OmeTV, OBS, Zoom, ...) can
    use it as a microphone.  ``exclude`` skips the device that is already used
    as the system-audio input (feeding the same BlackHole would loop).
    """
    virtual: list[tuple[int, str]] = []
    for index, info in enumerate(_devices(refresh)):
        if int(info.get("max_output_channels", 0)) <= 0:
            continue
        name = str(info.get("name", "Unknown"))
        if not any(keyword in name.lower() for keyword in VIRTUAL_OUTPUT_KEYWORDS):
            continue
        if exclude is not None and index == exclude:
            continue
        virtual.append((index, name))
    # Prefer BlackHole 2ch (classic virtual mic) first, like find_virtual_output.
    virtual.sort(key=lambda item: 0 if "2ch" in item[1].lower().replace(" ", "") else 1)
    return [(f"{index}: {name} (virtual mic)", str(index)) for index, name in virtual]


def resolve_virtual_sink(
    speaker_device: int | None,
    system_input: int | None = None,
    refresh: bool = False,
) -> int:
    """Pick the virtual output device index for the "virtual" audio mode.

    Uses the chosen device when it is a usable virtual device, otherwise the
    first available one (never the system-audio input).  Raises RuntimeError
    with an actionable message when no separate BlackHole device exists.
    """
    choices = virtual_output_choices(refresh=refresh, exclude=system_input)
    values = [int(value) for _, value in choices]
    if speaker_device is not None:
        if speaker_device in values:
            return speaker_device
        if system_input is not None and speaker_device == system_input:
            raise RuntimeError(
                "System audio input နဲ့ output ကို BlackHole device တစ်ခုတည်း "
                "မသုံးနိုင်ပါ — `brew install --cask blackhole-16ch` နဲ့ BlackHole 16ch "
                "ထပ်တင်ပြီး Output device မှာ BlackHole 16ch ရွေးပါ (သို့) Source ကို "
                "Microphone ရွေးပါ"
            )
    if values:
        return values[0]
    if not virtual_output_choices(refresh=False):
        raise RuntimeError(
            "BlackHole / virtual output device မတွေ့ပါ — "
            "`brew install --cask blackhole-2ch` (သို့ `brew install --cask blackhole-16ch`) နဲ့ တင်ပါ"
        )
    raise RuntimeError(
        "System audio input (BlackHole) ကလွဲလို့ တခြား virtual output device မရှိပါ — "
        "`brew install --cask blackhole-16ch` နဲ့ BlackHole 16ch ထပ်တင်ပါ (သို့) "
        "Source ကို Microphone ရွေးပါ"
    )


def _sink_channels(device: int | None) -> int:
    """Output channels for a local/virtual sink (stereo when the device allows)."""
    try:
        info = list_devices()[device] if device is not None else {}
        return 2 if int(info.get("max_output_channels", 2)) >= 2 else 1
    except Exception:
        return 2


def parse_device_choice(choice: Any) -> int | None:
    """Turn a dropdown value into a sounddevice index (None = auto)."""
    if choice in (None, ""):
        return None
    try:
        return int(choice)
    except (TypeError, ValueError):
        return None


def _merge_speaker(
    direction: str,
    current: Any,
    refresh: bool,
    exclude: int | None = None,
    virtual_only: bool = False,
) -> tuple[list[tuple[str, str]], Any]:
    """Speaker/output choices, keeping ``current`` if valid.

    ``virtual_only`` lists BlackHole/virtual outputs (for the Virtual mic
    checkbox); otherwise real outputs only (Auto + speakers/AirPods).  Both
    directions share the same lists now that Virtual mic has its own checkbox.
    """
    if virtual_only:
        choices = virtual_output_choices(refresh=refresh, exclude=exclude)
        values = {value for _, value in choices}
        if current in values:
            return choices, current
        return choices, (choices[0][1] if choices else None)
    choices = output_devices(refresh=refresh)
    return merge_choices(choices, current, "auto")


def _merge_virtual(
    current: Any, refresh: bool, exclude: int | None = None
) -> tuple[list[tuple[str, str]], Any]:
    return _merge_speaker(
        "my2en", current, refresh, exclude=exclude, virtual_only=True
    )


def merge_choices(
    choices: list[tuple[str, str]], current: Any, fallback: str
) -> tuple[list[tuple[str, str]], str]:
    """Keep the current dropdown value if it still exists, else use fallback."""
    values = {value for _, value in choices}
    return choices, (current if current in values else fallback)


# Audio output checkboxes: any combination can be enabled at the same time
# (e.g. Browser Stream + Speakers + Virtual mic).  Nothing checked = text only.
AUDIO_OUTPUT_CHOICES: list[tuple[str, str]] = [
    ("Browser Stream (LAN page)", "stream"),
    ("Speakers / Device (Mac speaker, AirPods)", "speakers"),
    ("🎙 Virtual mic (BlackHole)", "virtual"),
]
AUDIO_MODE_ORDER = ("stream", "speakers", "virtual")


def normalize_audio_modes(value: Any) -> list[str]:
    """Normalize the Audio output checkbox selection (or a legacy radio string).

    ``None`` / ``""`` / ``"off"`` / an empty list → no output (text only).
    Legacy ``"both"`` → stream + speakers.  Result keeps AUDIO_MODE_ORDER.
    """
    if value in (None, "", "off", "none"):
        return []
    if isinstance(value, str):
        if value == "both":
            return ["stream", "speakers"]
        items = [value]
    else:
        try:
            items = [str(item) for item in value]
        except TypeError:
            items = []
    chosen = {item.strip().lower() for item in items}
    return [mode for mode in AUDIO_MODE_ORDER if mode in chosen]


class MultiSink:
    """Fan-out sink: writes every TTS chunk to several local/virtual sinks."""

    def __init__(self, sinks: list[Any]) -> None:
        self.sinks = list(sinks)

    def write(self, pcm: bytes, rate: int) -> None:
        for sink in self.sinks:
            try:
                sink.write(pcm, rate)
            except Exception as exc:
                print(f"Speaker output error: {exc}", flush=True)

    def close(self, drain: bool = True) -> None:
        for sink in self.sinks:
            try:
                sink.close(drain=drain)
            except TypeError:
                try:
                    sink.close()
                except Exception:
                    pass
            except Exception:
                pass


def combine_sinks(sinks: list[Any]) -> Any | None:
    """None / single sink / MultiSink for the checked Audio output boxes."""
    if not sinks:
        return None
    if len(sinks) == 1:
        return sinks[0]
    return MultiSink(sinks)


# --- Customize Models ------------------------------------------------------
# Third direction "custom": the user picks the input language, the output
# language and one model per stage (ASR, translator, TTS).  No language
# direction is hard-coded: the chosen languages decide which models are
# offered (ASR must support the input language, the translator the language
# pair, TTS a voice for the output language) and the chosen models run the
# pipeline accordingly.
LANGUAGES: dict[str, dict[str, str | None]] = {
    "en": {"label": "English", "flores": "eng_Latn", "qwen": "English", "tts": "kokoro"},
    "my": {"label": "မြန်မာ", "flores": "mya_Mymr", "qwen": None, "tts": "howard"},
    "zh-hans": {"label": "Chinese (简体)", "flores": "zho_Hans", "qwen": "Chinese", "tts": None},
    "zh-hant": {"label": "Chinese (繁體)", "flores": "zho_Hant", "qwen": None, "tts": None},
    "ja": {"label": "Japanese", "flores": "jpn_Jpan", "qwen": "Japanese", "tts": None},
    "ko": {"label": "Korean", "flores": "kor_Hang", "qwen": "Korean", "tts": None},
    "th": {"label": "Thai", "flores": "tha_Thai", "qwen": "Thai", "tts": None},
    "vi": {"label": "Vietnamese", "flores": "vie_Latn", "qwen": "Vietnamese", "tts": None},
    "id": {"label": "Indonesian", "flores": "ind_Latn", "qwen": "Indonesian", "tts": None},
    "ms": {"label": "Malay", "flores": "zsm_Latn", "qwen": "Malay", "tts": None},
    "ar": {"label": "Arabic", "flores": "arb_Arab", "qwen": "Arabic", "tts": None},
    "de": {"label": "German", "flores": "deu_Latn", "qwen": "German", "tts": None},
    "es": {"label": "Spanish", "flores": "spa_Latn", "qwen": "Spanish", "tts": None},
    "fr": {"label": "French", "flores": "fra_Latn", "qwen": "French", "tts": None},
    "pt": {"label": "Portuguese", "flores": "por_Latn", "qwen": "Portuguese", "tts": None},
    "it": {"label": "Italian", "flores": "ita_Latn", "qwen": "Italian", "tts": None},
    "ru": {"label": "Russian", "flores": "rus_Cyrl", "qwen": "Russian", "tts": None},
    "tr": {"label": "Turkish", "flores": "tur_Latn", "qwen": "Turkish", "tts": None},
    "hi": {"label": "Hindi", "flores": "hin_Deva", "qwen": "Hindi", "tts": None},
    "nl": {"label": "Dutch", "flores": "nld_Latn", "qwen": "Dutch", "tts": None},
    "pl": {"label": "Polish", "flores": "pol_Latn", "qwen": "Polish", "tts": None},
    "cs": {"label": "Czech", "flores": "ces_Latn", "qwen": "Czech", "tts": None},
    "fa": {"label": "Persian", "flores": "pes_Arab", "qwen": "Persian", "tts": None},
    "fil": {"label": "Filipino", "flores": "tgl_Latn", "qwen": "Filipino", "tts": None},
    "bn": {"label": "Bengali", "flores": "ben_Beng", "qwen": None, "tts": None},
    "gu": {"label": "Gujarati", "flores": "guj_Gujr", "qwen": None, "tts": None},
    "he": {"label": "Hebrew", "flores": "heb_Hebr", "qwen": None, "tts": None},
    "km": {"label": "Khmer", "flores": "khm_Khmr", "qwen": None, "tts": None},
    "mr": {"label": "Marathi", "flores": "mar_Deva", "qwen": None, "tts": None},
    "ta": {"label": "Tamil", "flores": "tam_Taml", "qwen": None, "tts": None},
    "te": {"label": "Telugu", "flores": "tel_Telu", "qwen": None, "tts": None},
    "uk": {"label": "Ukrainian", "flores": "ukr_Cyrl", "qwen": None, "tts": None},
    "ur": {"label": "Urdu", "flores": "urd_Arab", "qwen": None, "tts": None},
}
# Languages some ASR model can transcribe (Qwen3's 30 languages + မြန်မာ).
INPUT_LANGUAGES: list[str] = [
    code for code in LANGUAGES if LANGUAGES[code]["qwen"] or code == "my"
]
# Languages some translator can produce (VoxNexus-MT's 33 languages).
OUTPUT_LANGUAGES: list[str] = [
    code for code in LANGUAGES if LANGUAGES[code]["flores"]
]

ASR_MODEL_CHOICES: list[tuple[str, str]] = [
    ("Qwen3-ASR-0.6B — ဘာသာစကား ၃၀ (MLX)", "qwen3"),
    ("Whisper tiny — ဘာသာစကား ၃၀ (PyTorch CPU)", "whisper"),
    ("freococo/myanmar_asr — မြန်မာ (အမြန်, CPU)", "frecoco"),
    ("Raj-0.6B — မြန်မာ + English (streaming, MLX)", "raj"),
    ("Nara SAR — မြန်မာ + English (ONNX CPU)", "nara_sar"),
]
if not IS_MAC:
    # MLX models cannot run here: mark them so the choice is explicit.
    ASR_MODEL_CHOICES = [
        (label + " (macOS only)" if value in ("qwen3", "raj") else label, value)
        for label, value in ASR_MODEL_CHOICES
    ]
ASR_MODEL_IDS = frozenset(value for _, value in ASR_MODEL_CHOICES)
MY_ASR_IDS = frozenset({"frecoco", "raj", "nara_sar"})
# Input languages each ASR model can handle.  Whisper covers the same
# 30 languages as Qwen3-ASR here (its full list is wider).
ASR_MODEL_LANGS: dict[str, frozenset[str]] = {
    "qwen3": frozenset(code for code, info in LANGUAGES.items() if info["qwen"]),
    "whisper": frozenset(code for code, info in LANGUAGES.items() if info["qwen"]),
    "frecoco": frozenset({"my"}),
    "raj": frozenset({"my", "en"}),
    "nara_sar": frozenset({"my", "en"}),
}

# Every translator model is listed; which ones are offered depends on the
# chosen language pair (VoxNexus = any of its 33 languages, MyanmarTranslator
# and MyTranslation-300M = English <-> Burmese only).  Every TTS voice is
# listed; the note warns when a voice does not match the output language.
TRANSLATOR_MODEL_CHOICES: list[tuple[str, str]] = [
    ("VoxNexus-MT-0.6B (ဘာသာစကား ၃၃ မျိုး)", "voxnexus"),
    ("MyanmarTranslator-210M-Pro (EN ↔ MY)", "myanmar"),
    ("MyTranslation-300M-Base (EN ↔ MY, MPS)", "mytranslation"),
    ("Off — ဘာသာမပြန် (စာသားပဲ၊ အသံမထုတ်)", "off"),
]
TTS_MODEL_CHOICES: list[tuple[str, str]] = [
    ("Howard 0.6B — မြန်မာအသံ (local MLX)", "howard"),
    ("Kokoro-82M am_liam — English အသံ (local MLX)", "kokoro"),
    ("Nara Mini v1 — shoon (မြန်မာ + English အသံ, local ONNX)", "nara"),
    ("Off — အသံမထုတ်", "off"),
]
if not IS_MAC:
    TTS_MODEL_CHOICES = [
        (label + " (macOS only)" if value in ("howard", "kokoro") else label, value)
        for label, value in TTS_MODEL_CHOICES
    ]
TRANSLATOR_MODEL_IDS = frozenset(value for _, value in TRANSLATOR_MODEL_CHOICES)
TTS_MODEL_IDS = frozenset(value for _, value in TTS_MODEL_CHOICES)

_MODEL_SHORT_NAMES = {
    "qwen3": "Qwen3-ASR-0.6B",
    "frecoco": "freococo/myanmar_asr",
    "raj": "Raj-0.6B (streaming)",
    "nara_sar": "Nara SAR (ONNX)",
    "voxnexus": "VoxNexus-MT-0.6B",
    "myanmar": "MyanmarTranslator-210M-Pro",
    "mytranslation": "MyTranslation-300M-Base",
    "howard": "Howard (မြန်မာအသံ)",
    "kokoro": "Kokoro am_liam (English)",
    "nara": "Nara Mini v1 shoon (မြန်မာ + English)",
    "off": "Off",
    "none": "မလိုပါ (ဘာသာတူ)",
}


def language_label(code: str | None) -> str:
    info = LANGUAGES.get(str(code or "").strip().lower())
    return str(info["label"]) if info else "—"


def asr_direction(asr: str | None) -> str:
    """Pipeline flavour implied by an ASR choice (streaming MY pipeline)."""
    return "my2en" if str(asr or "").strip().lower() in MY_ASR_IDS else "en2my"


def effective_direction(direction: str, asr: str | None = None) -> str:
    """Resolve "custom" (or unknown values) to the pipeline flavour."""
    if direction == "custom":
        return asr_direction(asr)
    return "my2en" if direction == "my2en" else "en2my"


def default_asr_for(source: str | None) -> str:
    source = str(source or "").strip().lower()
    if source == "my":
        return "frecoco"
    if source in ASR_MODEL_LANGS["qwen3"]:
        # Qwen3-ASR is MLX-only; Windows/Linux use Whisper instead.
        return "qwen3" if IS_MAC else "whisper"
    if source in ASR_MODEL_LANGS["raj"]:
        return "raj"
    return "frecoco"


def default_tts_for(target: str | None) -> str:
    # Windows/Linux: Nara (ONNX CPU) is the only TTS that runs everywhere.
    # macOS: the original per-language defaults (Howard / Kokoro).
    return default_tts_for_target(target)


def asr_choices_for(source: str | None) -> list[tuple[str, str]]:
    source = str(source or "").strip().lower()
    return [
        (label, value)
        for label, value in ASR_MODEL_CHOICES
        if source in ASR_MODEL_LANGS[value]
    ]


def translator_supports(model: str | None, source: str, target: str) -> bool:
    """Whether a translator model can translate source -> target."""
    model = str(model or "").strip().lower()
    if model == "off":
        return True
    if model == "voxnexus":
        return bool(
            LANGUAGES.get(source, {}).get("flores")
            and LANGUAGES.get(target, {}).get("flores")
        )
    if model in ("myanmar", "mytranslation"):
        return {source, target} == {"en", "my"}
    return False


def translator_choices_for(source: str, target: str) -> list[tuple[str, str]]:
    if source == target:
        return [("— မလိုပါ (ဘာသာတူ — ဘာသာမပြန်ဘဲ အသံထွက်မယ်)", "none")]
    src, tgt = language_label(source), language_label(target)
    choices: list[tuple[str, str]] = []
    for label, value in TRANSLATOR_MODEL_CHOICES:
        if value == "voxnexus":
            label = f"VoxNexus-MT-0.6B ({src} → {tgt})"
        elif value == "myanmar":
            label = f"MyanmarTranslator-210M-Pro ({src} ↔ {tgt})"
        elif value == "mytranslation":
            label = f"MyTranslation-300M-Base ({src} ↔ {tgt})"
        if translator_supports(value, source, target):
            choices.append((label, value))
    return choices


def custom_box_codes(source: str, target: str) -> tuple[str, str | None]:
    """Which language goes to the top box and which to the bottom box.

    English stays on top and မြန်မာ at the bottom (same layout as the fixed
    directions); other languages fill the free box (source top / target
    bottom).  A same-language run uses the top box only.
    """
    if source == target:
        return source, None
    if source == "en" or target == "en":
        return "en", (target if source == "en" else source)
    if source == "my" or target == "my":
        return (source if target == "my" else target), "my"
    return source, target


def tts_supports(tts: str | None, target: str | None) -> bool:
    """Whether a TTS voice can speak the output language."""
    voice = str(tts or "").strip().lower()
    target = str(target or "").strip().lower()
    if voice == "howard":
        return target == "my"
    if voice == "kokoro":
        return target == "en"
    if voice == "nara":
        # Nara Mini v1 (shoon) is adapted for Burmese and English.
        return target in ("my", "en")
    return False


def tts_after_target_change(tts: str | None, target: str | None) -> str:
    """Voice to use after the output language changed.

    A voice that no longer matches the new output language follows that
    language's default voice (or turns off when no voice exists); an "off"
    choice is kept.
    """
    current = str(tts or "").strip().lower()
    target = str(target or "").strip().lower()
    voice = default_tts_for(target)
    if current in ("howard", "kokoro", "nara") and not tts_supports(current, target):
        return str(voice) if voice else "off"
    return current


def resolve_custom_models(models: dict[str, Any] | None) -> dict[str, str]:
    """Normalize a custom selection (languages + models) to a runnable setup.

    ``source`` / ``target`` are language codes.  Selections saved before the
    language pickers existed (no ``source`` / ``target``) keep their old
    meaning: Qwen3-ASR = English -> မြန်မာ, freococo / Raj = မြန်မာ -> English.
    The ASR must support the input language, the translator the language
    pair (same language needs no translator) and TTS is off when there is
    nothing to speak.
    """
    models = dict(models or {})
    asr_raw = str(models.get("asr") or "").strip().lower()
    source = str(models.get("source") or "").strip().lower()
    target = str(models.get("target") or "").strip().lower()
    if source not in INPUT_LANGUAGES:
        source = "my" if asr_raw in MY_ASR_IDS else "en"
    if target not in OUTPUT_LANGUAGES:
        target = "en" if source == "my" else "my"
    asr = asr_raw
    if asr not in ASR_MODEL_IDS or source not in ASR_MODEL_LANGS[asr]:
        asr = default_asr_for(source)
    if source == target:
        translator = "none"
    else:
        translator = str(models.get("translator") or "").strip().lower()
        if translator == "none" or not translator_supports(
            translator, source, target
        ):
            translator = (
                "voxnexus"
                if translator_supports("voxnexus", source, target)
                else "off"
            )
    if translator == "off":
        tts = "off"
    else:
        tts = str(models.get("tts") or "").strip().lower()
        if tts not in TTS_MODEL_IDS:
            tts = default_tts_for(target)
    return {
        "source": source,
        "target": target,
        "asr": asr,
        "translator": translator,
        "tts": tts,
    }


BOTH_EN_ASR = frozenset({"qwen3", "whisper"})  # Whisper is the portable EN ASR (Windows/Linux).
BOTH_EN_TRANSLATORS = frozenset({"voxnexus", "myanmar", "mytranslation"})
BOTH_EN_TTS = frozenset({"howard", "nara", "off"})
BOTH_MY_ASR = frozenset({"frecoco", "raj", "nara_sar"})
BOTH_MY_TRANSLATORS = frozenset({"voxnexus", "myanmar", "mytranslation"})
BOTH_MY_TTS = frozenset({"kokoro", "nara", "off"})


def resolve_both_models(models: dict[str, Any] | None = None) -> dict[str, dict[str, str]]:
    """Normalize a "Both Customize" selection (two independent legs).

    EN→MY currently supports Qwen3-ASR only (kept as a dropdown so more
    models can be added later) → translator → Burmese voice; MY→EN is
    freococo/Raj → translator → English voice.  Each direction gets its own
    translator instance so neither leg waits on the other.
    """
    data = dict(models or {})
    en_raw = data.get("en2my") if isinstance(data.get("en2my"), dict) else {}
    my_raw = data.get("my2en") if isinstance(data.get("my2en"), dict) else {}
    en_asr = str(en_raw.get("asr") or BOTH_DEFAULT_MODELS["en2my"]["asr"]).strip().lower()
    if en_asr not in BOTH_EN_ASR:
        en_asr = BOTH_DEFAULT_MODELS["en2my"]["asr"]
    en_translator = str(
        en_raw.get("translator") or BOTH_DEFAULT_MODELS["en2my"]["translator"]
    ).strip().lower()
    if en_translator not in BOTH_EN_TRANSLATORS:
        en_translator = BOTH_DEFAULT_MODELS["en2my"]["translator"]
    en_tts = str(en_raw.get("tts") or BOTH_DEFAULT_MODELS["en2my"]["tts"]).strip().lower()
    if en_tts not in BOTH_EN_TTS:
        en_tts = BOTH_DEFAULT_MODELS["en2my"]["tts"]
    my_asr = str(my_raw.get("asr") or BOTH_DEFAULT_MODELS["my2en"]["asr"]).strip().lower()
    if my_asr not in BOTH_MY_ASR:
        my_asr = BOTH_DEFAULT_MODELS["my2en"]["asr"]
    my_translator = str(
        my_raw.get("translator") or BOTH_DEFAULT_MODELS["my2en"]["translator"]
    ).strip().lower()
    if my_translator not in BOTH_MY_TRANSLATORS:
        my_translator = BOTH_DEFAULT_MODELS["my2en"]["translator"]
    my_tts = str(my_raw.get("tts") or BOTH_DEFAULT_MODELS["my2en"]["tts"]).strip().lower()
    if my_tts not in BOTH_MY_TTS:
        my_tts = BOTH_DEFAULT_MODELS["my2en"]["tts"]
    return {
        "en2my": {"asr": en_asr, "translator": en_translator, "tts": en_tts},
        "my2en": {"asr": my_asr, "translator": my_translator, "tts": my_tts},
    }


def both_model_choices() -> dict[str, list[tuple[str, str]]]:
    """Dropdown choices for each Both-mode model picker."""
    return {
        "en_asr": [
            (label, value)
            for label, value in asr_choices_for("en")
            if value in BOTH_EN_ASR
        ],
        "en_translator": [
            (label, value)
            for label, value in TRANSLATOR_MODEL_CHOICES
            if value in BOTH_EN_TRANSLATORS
        ],
        "en_tts": [
            (label, value)
            for label, value in TTS_MODEL_CHOICES
            if value in BOTH_EN_TTS
        ],
        "my_asr": asr_choices_for("my"),
        "my_translator": [
            (label, value)
            for label, value in TRANSLATOR_MODEL_CHOICES
            if value in BOTH_MY_TRANSLATORS
        ],
        "my_tts": [
            (label, value)
            for label, value in TTS_MODEL_CHOICES
            if value in BOTH_MY_TTS
        ],
    }


def both_note_markdown(models: dict[str, Any] | None = None) -> str:
    """Live summary of the two parallel legs in Both mode."""
    resolved = resolve_both_models(models)
    en = resolved["en2my"]
    my = resolved["my2en"]
    en_name = lambda key: _MODEL_SHORT_NAMES.get(en[key], en[key])
    my_name = lambda key: _MODEL_SHORT_NAMES.get(my[key], my[key])
    return (
        "**Both mode — ဦးတည်ချက် နှစ်ခု တပြိုင်တည်း (translator instance နှစ်ခု သီးခြား):**\n"
        f"- **EN→MY**: `{en_name('asr')}` → `{en_name('translator')}` → `{en_name('tts')}` → Speakers / headphones\n"
        f"- **MY→EN**: `{my_name('asr')}` → `{my_name('translator')}` → `{my_name('tts')}` → Virtual mic (BlackHole 16ch)\n"
        "⚠️ AirPods / Headphone သုံးပါ — မြန်မာအသံ speakers ကနေ mic ထဲ ပြန်ဝင်ရင် echo ဖြစ်မယ်။"
    )


def load_both_models(path: Path | None = None) -> dict[str, dict[str, str]]:
    """Last Both-mode model selection saved by the GUI (defaults when absent)."""
    target = Path(path) if path is not None else BOTH_MODELS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    return resolve_both_models(data)


def save_both_models(
    models: dict[str, Any] | None, path: Path | None = None
) -> dict[str, dict[str, str]]:
    """Persist the Both-mode model selection (best effort; never raises)."""
    resolved = resolve_both_models(models)
    target = Path(path) if path is not None else BOTH_MODELS_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return resolved


def load_both_routing(path: Path | None = None) -> dict[str, str]:
    """Last Both-mode mic/speaker/virtual device selection."""
    target = Path(path) if path is not None else BOTH_ROUTING_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    result = dict(BOTH_DEFAULT_ROUTING)
    for key in ("mic", "speaker", "virtual"):
        value = data.get(key)
        if value not in (None, ""):
            result[key] = str(value)
    return result


def save_both_routing(
    settings: dict[str, Any] | None, path: Path | None = None
) -> dict[str, str]:
    """Persist the Both-mode device routing (best effort; never raises)."""
    data = dict(settings or {})
    result = dict(BOTH_DEFAULT_ROUTING)
    for key in ("mic", "speaker", "virtual"):
        value = data.get(key)
        if value not in (None, ""):
            result[key] = str(value)
    target = Path(path) if path is not None else BOTH_ROUTING_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return result


def resolve_robots_models(models: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize a "My Robots" selection (ASR, two translators, LLM, TTS)."""
    data = dict(models or {})
    defaults = ROBOTS_DEFAULT_MODELS
    asr = str(data.get("asr") or defaults["asr"]).strip().lower()
    if asr not in ROBOTS_ASR:
        asr = str(defaults["asr"])
    translator_in = str(
        data.get("translator_in") or defaults["translator_in"]
    ).strip().lower()
    if translator_in not in ROBOTS_TRANSLATORS:
        translator_in = str(defaults["translator_in"])
    translator_out = str(
        data.get("translator_out") or defaults["translator_out"]
    ).strip().lower()
    if translator_out not in ROBOTS_TRANSLATORS:
        translator_out = str(defaults["translator_out"])
    tts = str(data.get("tts") or defaults["tts"]).strip().lower()
    if tts not in ROBOTS_TTS:
        tts = str(defaults["tts"])
    url = normalize_url(data.get("url") or defaults["url"])
    model = str(data.get("model") or "").strip() or str(defaults["model"])
    prompt = str(data.get("prompt") or "").strip() or str(defaults["prompt"])
    roleplay = str(data.get("roleplay") or "").strip()[:ROBOTS_ROLEPLAY_MAX_CHARS]
    try:
        memory = int(data.get("memory", defaults["memory"]))
    except (TypeError, ValueError):
        memory = int(defaults["memory"])
    memory = max(0, min(20, memory))
    return {
        "asr": asr,
        "translator_in": translator_in,
        "translator_out": translator_out,
        "tts": tts,
        "url": url,
        "model": model,
        "prompt": prompt,
        "roleplay": roleplay,
        "memory": memory,
    }


def robots_model_choices() -> dict[str, list[tuple[str, str]]]:
    """Dropdown choices for the My Robots pickers (MY ASR, translators, MY TTS)."""
    return {
        "asr": asr_choices_for("my"),
        "translator": [
            (label, value)
            for label, value in TRANSLATOR_MODEL_CHOICES
            if value in ROBOTS_TRANSLATORS
        ],
        "tts": [
            (label, value)
            for label, value in TTS_MODEL_CHOICES
            if value in ROBOTS_TTS
        ],
    }


def robots_note_markdown(models: dict[str, Any] | None = None) -> str:
    """Live summary of the My Robots chain."""
    resolved = resolve_robots_models(models)
    name = lambda key: _MODEL_SHORT_NAMES.get(str(key), str(key))
    roleplay = resolved["roleplay"]
    if roleplay:
        short = roleplay if len(roleplay) <= 120 else roleplay[:117] + "…"
        role_line = f"🎭 Role-play: {short}"
    else:
        role_line = "🎭 Role-play — မထည့်ထားပါ (System prompt ပဲ သုံးမယ်)"
    return (
        "**🤖 My Robots — PTT / Write-to-talk နဲ့ပဲ ပြောပါ (echo မဝင်အောင် mic ကို ခလုတ်နဲ့ပဲ ဖွင့်တယ်):**\n"
        f"- 🎤 `{name(resolved['asr'])}` → `{name(resolved['translator_in'])}` (MY→EN) → "
        f"🤖 Ollama `{resolved['model']}` @ `{resolved['url']}` (think=false) → "
        f"`{name(resolved['translator_out'])}` (EN→MY) → `{name(resolved['tts'])}`\n"
        f"- {role_line} · ✅ Start တိုင်း System prompt + Role-play ကို LLM ဆီ ပို့မယ် (auto-save)\n"
        "- ကိုယ်ပြောတာ → Robot English ဖြေချက် → မြန်မာဘာသာပြန် (TTS ဖတ်မယ်)။ "
        "Robot ဖြေနေချိန် PTT / Write-to-talk ကနေ ထပ်ပို့တာ ignore ဖြစ်မယ်။\n"
        "- Write window ရဲ့ **✓ ဘာသာပြန်** = ဘာသာပြန်ပြီး LLM ဆီပို့ · "
        "**✗ ဘာသာပြန်** = ရိုက်တဲ့စာသားအတိုင်း LLM ဆီ တိုက်ရိုက်ပို့ (MY→EN translator မဖြတ်)။\n"
        "- 🔇 အသံမထွက်စေချင်ရင် Audio output အကုန် မခြစ်ပါနဲ့ (စာသားပဲ ပြမယ်)။"
    )


def load_robots_models(path: Path | None = None) -> dict[str, Any]:
    """Last My Robots selection saved by the GUI (defaults when absent)."""
    target = Path(path) if path is not None else ROBOTS_MODELS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    return resolve_robots_models(data)


def save_robots_models(
    models: dict[str, Any] | None, path: Path | None = None
) -> dict[str, Any]:
    """Persist the My Robots selection (best effort; never raises)."""
    resolved = resolve_robots_models(models)
    target = Path(path) if path is not None else ROBOTS_MODELS_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return resolved


def load_robots_routing(path: Path | None = None) -> dict[str, str]:
    """Last My Robots mic/speaker/virtual device selection."""
    target = Path(path) if path is not None else ROBOTS_ROUTING_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    result = dict(ROBOTS_DEFAULT_ROUTING)
    for key in ("mic", "speaker", "virtual"):
        value = data.get(key)
        if value not in (None, ""):
            result[key] = str(value)
    return result


def save_robots_routing(
    settings: dict[str, Any] | None, path: Path | None = None
) -> dict[str, str]:
    """Persist the My Robots device routing (best effort; never raises)."""
    data = dict(settings or {})
    result = dict(ROBOTS_DEFAULT_ROUTING)
    for key in ("mic", "speaker", "virtual"):
        value = data.get(key)
        if value not in (None, ""):
            result[key] = str(value)
    target = Path(path) if path is not None else ROBOTS_ROUTING_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return result


def custom_selection(
    source: str | None,
    target: str | None,
    asr: str | None,
    translator: str | None,
    tts: str | None,
) -> dict[str, Any]:
    """Dropdown state (choices / values / interactive) for a custom selection.

    When the translator is off the TTS dropdown is disabled but keeps showing
    the chosen voice (so re-enabling the translator restores it instead of
    leaving TTS on "off").
    """
    resolved = resolve_custom_models(
        {
            "source": source,
            "target": target,
            "asr": asr,
            "translator": translator,
            "tts": tts,
        }
    )
    translator_on = resolved["translator"] != "off"
    requested_tts = str(tts or "").strip().lower()
    if translator_on:
        tts_value = resolved["tts"]
    elif requested_tts in TTS_MODEL_IDS and requested_tts != "off":
        tts_value = requested_tts
    else:
        tts_value = default_tts_for(resolved["target"])
    return {
        "asr_choices": asr_choices_for(resolved["source"]),
        "asr_value": resolved["asr"],
        "translator_choices": translator_choices_for(
            resolved["source"], resolved["target"]
        ),
        "translator_value": resolved["translator"],
        "tts_choices": TTS_MODEL_CHOICES,
        "tts_value": tts_value,
        "tts_interactive": translator_on,
    }


def custom_note_markdown(
    source: str | None,
    target: str | None,
    asr: str | None,
    translator: str | None,
    tts: str | None,
) -> str:
    """Live summary of the pipeline the current custom selection will run."""
    resolved = resolve_custom_models(
        {
            "source": source,
            "target": target,
            "asr": asr,
            "translator": translator,
            "tts": tts,
        }
    )
    src, tgt = resolved["source"], resolved["target"]
    flow = f"{language_label(src)} → {language_label(tgt)}"
    asr_name = _MODEL_SHORT_NAMES.get(resolved["asr"], resolved["asr"])
    translator_name = _MODEL_SHORT_NAMES.get(
        resolved["translator"], resolved["translator"]
    )
    tts_name = _MODEL_SHORT_NAMES.get(resolved["tts"], resolved["tts"])
    note = (
        f"**လက်ရှိ pipeline ({flow}):** ASR `{asr_name}` → Translator "
        f"`{translator_name}` → TTS `{tts_name}`"
    )
    if resolved["translator"] == "none":
        note += (
            "\n\nℹ️ ဘာသာတူဖြစ်လို့ ဘာသာမပြန်ဘဲ TTS က မူရင်းစာသားကို ဖတ်ပါမယ်။"
        )
    elif resolved["translator"] == "off":
        note += (
            "\n\nℹ️ Translator Off — ဘာသာမပြန်ဘဲ စာသားပဲ ပြမယ် (အသံမထုတ်ပါ)။"
        )
    tts_choice = resolved["tts"]
    if tts_choice in ("howard", "kokoro", "nara") and not tts_supports(tts_choice, tgt):
        if tts_choice == "kokoro":
            if tgt == "my":
                note += (
                    "\n\n⚠️ Kokoro am_liam က **English အသံ** သာ ဖြစ်လို့ မြန်မာစာသားကို "
                    "မှန်ကန်စွာ မဖတ်နိုင်ပါ (အမှိုက်သံ) — မြန်မာအသံ လိုရင် **Howard** "
                    "(သို့) **Nara Mini v1** ကို ရွေးပါ။"
                )
            else:
                note += (
                    f"\n\n⚠️ Kokoro am_liam က **English အသံ** သာ ဖြစ်လို့ {language_label(tgt)} "
                    "စာသားကို မဖတ်နိုင်ပါ — TTS **Off** ကို ရွေးပါ။"
                )
        elif tts_choice == "howard":
            if tgt == "en":
                note += (
                    "\n\nℹ️ Howard က **မြန်မာအသံ** ဖြစ်လို့ English စာသားကို "
                    "မြန်မာသံဖြင့် ဖတ်ပါမယ် — English အသံ လိုရင် **Kokoro am_liam** "
                    "(သို့) **Nara Mini v1** ကို ရွေးပါ။"
                )
            else:
                note += (
                    f"\n\n⚠️ Howard က **မြန်မာအသံ** သာ ဖြစ်လို့ {language_label(tgt)} "
                    "စာသားကို မဖတ်နိုင်ပါ — TTS **Off** ကို ရွေးပါ။"
                )
        elif tts_choice == "nara":
            note += (
                f"\n\n⚠️ Nara Mini v1 (shoon) က **မြန်မာ + English** အသံသာ ဖြစ်လို့ "
                f"{language_label(tgt)} စာသားကို မဖတ်နိုင်ပါ — TTS **Off** ကို ရွေးပါ။"
            )
    return note


def load_custom_models(path: Path | None = None) -> dict[str, str]:
    """Last custom model selection saved by the GUI (defaults when absent)."""
    target = Path(path) if path is not None else CUSTOM_MODELS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    return resolve_custom_models(data)


def save_custom_models(
    models: dict[str, Any] | None, path: Path | None = None
) -> dict[str, str]:
    """Persist the custom model selection (best effort; never raises)."""
    resolved = resolve_custom_models(models)
    target = Path(path) if path is not None else CUSTOM_MODELS_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return resolved


def load_output_settings(path: Path | None = None) -> dict[str, Any]:
    """Last Audio output selection (checkbox modes + devices); defaults when absent."""
    target = Path(path) if path is not None else OUTPUT_SETTINGS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    if "modes" in data:
        modes = normalize_audio_modes(data.get("modes"))
    else:
        modes = list(DEFAULT_AUDIO_MODES)
    speaker = data.get("speaker_device", "auto")
    speaker = str(speaker) if speaker not in (None, "") else "auto"
    virtual = data.get("virtual_device")
    virtual = str(virtual) if virtual not in (None, "") else None
    return {"modes": modes, "speaker_device": speaker, "virtual_device": virtual}


def save_output_settings(
    settings: dict[str, Any] | None, path: Path | None = None
) -> dict[str, Any]:
    """Persist the Audio output selection (best effort; never raises)."""
    data = dict(settings or {})
    modes = normalize_audio_modes(data.get("modes"))
    speaker = data.get("speaker_device", "auto")
    speaker = str(speaker) if speaker not in (None, "") else "auto"
    virtual = data.get("virtual_device")
    virtual = str(virtual) if virtual not in (None, "") else None
    resolved = {"modes": modes, "speaker_device": speaker, "virtual_device": virtual}
    target = Path(path) if path is not None else OUTPUT_SETTINGS_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return resolved


def load_ui_settings(path: Path | None = None) -> dict[str, Any]:
    """UI options that persist across restarts (PTT / Write-to-talk overlays)."""
    target = Path(path) if path is not None else UI_SETTINGS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    return {
        "ptt": bool(data.get("ptt", False)),
        "write": bool(data.get("write", False)),
    }


def save_ui_settings(
    settings: dict[str, Any] | None, path: Path | None = None
) -> dict[str, Any]:
    """Persist UI options (best effort; never raises)."""
    data = dict(settings or {})
    resolved = {
        "ptt": bool(data.get("ptt", False)),
        "write": bool(data.get("write", False)),
    }
    target = Path(path) if path is not None else UI_SETTINGS_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, target)
    except OSError:
        pass
    return resolved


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
        self.direction = "en2my"
        # Customize Models state: language pair and which language each of the
        # two text boxes shows (top box = english field, bottom = burmese).
        self.custom = False
        self.source_lang = "en"
        self.target_lang = "my"
        self.box_langs: tuple[str | None, str | None] = ("en", "my")
        # Both mode: two independent pipelines share one Session/stop_event.
        self._both = False
        self._leg_status: dict[str, str] = {}
        self._tls = threading.local()
        # Both mode boxes (two pairs): EN→MY = what the other person said
        # (English source → Burmese translation); MY→EN = what I said
        # (Burmese source → English translation).
        self.both_en_src = ""
        self.both_my_out = ""
        self.both_my_src = ""
        self.both_en_out = ""
        # Push-to-talk / Write-to-talk: MY→EN only listens while the overlay
        # button is held; Write-to-talk sends typed text to the same leg.
        self._ptt_gate = threading.Event()
        self._ptt_overlay: Any | None = None
        self._ptt_enabled = False
        self._write_enabled = False
        # Queue the running pipeline reads typed text from (per active leg).
        self._typed_queue: Any | None = None
        # My Robots mode: the mic is gated by the PTT / Write-to-talk overlay
        # and every new turn is ignored while the robot is answering (echo).
        self._robots = False
        self._robot_busy = False
        self._robot_translator: Any | None = None
        self._robot_wait_status = ""
        self.robot_user = ""
        self.robot_en = ""
        self.robot_my = ""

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
                "custom": self.custom,
                "top_label": language_label(self.box_langs[0])
                if self.box_langs[0]
                else "—",
                "bottom_label": language_label(self.box_langs[1])
                if self.box_langs[1]
                else "—",
                "both_en_src": self.both_en_src,
                "both_my_out": self.both_my_out,
                "both_my_src": self.both_my_src,
                "both_en_out": self.both_en_out,
                "robot_user": self.robot_user,
                "robot_en": self.robot_en,
                "robot_my": self.robot_my,
            }

    def _leg_emit(self, leg: str | None) -> Any:
        """Wrap add_line so worker threads keep the Both-mode leg tag."""
        if not leg:
            return self.add_line

        def emit(line: str) -> None:
            previous = getattr(self._tls, "leg", None)
            self._tls.leg = leg
            try:
                self.add_line(line)
            finally:
                self._tls.leg = previous

        return emit

    def set_status(self, status: str) -> None:
        leg = getattr(self._tls, "leg", None) if self._both else None
        self.set_leg_status(leg, status)

    def set_leg_status(self, leg: str | None, status: str) -> None:
        """Set a leg's status (thread-safe; callable from the overlay thread)."""
        with self.lock:
            if leg and self._both:
                self._leg_status[leg] = status
                parts: list[str] = []
                for key, label in (("en2my", "EN→MY"), ("my2en", "MY→EN")):
                    if key in self._leg_status:
                        parts.append(f"{label}: {self._leg_status[key]}")
                self.status = " · ".join(parts) if parts else status
                return
            self.status = status

    def _ptt_press(self, leg: str | None, label: str) -> None:
        if self._robots and self._robot_busy:
            # The robot is still answering: ignore the press (no echo, v1).
            return
        self._ptt_gate.set()
        if self._robots:
            avatar_state.update(mode="listening", emotion="neutral")
        self.set_leg_status(leg, f"● ဖမ်းနေတယ် — {label}")

    def _ptt_release(self, leg: str | None, label: str) -> None:
        self._ptt_gate.clear()
        if self._robots:
            avatar_state.update(mode="thinking", emotion="neutral")
        waiting = f"🎤 PTT — ဖိထားပြီး ပြောပါ · {label}"
        if not self.running():
            return
        self.set_leg_status(leg, f"⏳ ဘာသာပြန်နေတယ် — {label}")

        def back_to_wait() -> None:
            if self.running() and not self._ptt_gate.is_set() and not self._robot_busy:
                self.set_leg_status(leg, waiting)

        timer = threading.Timer(3.0, back_to_wait)
        timer.daemon = True
        timer.start()

    def submit_text(self, text: str, translate: bool = True) -> bool:
        """Queue text typed in the Write-to-talk window (no ASR, no mic gate).

        Returns True when the text was accepted by the running pipeline (the
        overlay then shows ``✓ ပို့ပြီး``).  ``translate=False`` sends the text
        as-is (output language) straight to TTS.
        """
        cleaned = " ".join(str(text or "").split())
        if not cleaned:
            return False
        if self._robots and self._robot_busy:
            # Robots mode: typed text is ignored while the robot answers.
            return False
        typed_queue = self._typed_queue
        if typed_queue is None:
            return False
        try:
            typed_queue.put_nowait((cleaned, bool(translate)))
        except queue.Full:
            # Keep the newest typed line: drop the oldest queued one.
            try:
                typed_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                typed_queue.put_nowait((cleaned, bool(translate)))
            except queue.Full:
                return False
        if self._robots:
            avatar_state.update(mode="thinking", heard=cleaned, emotion="neutral")
        return True

    def _write_submit(
        self, leg: str | None, label: str, text: str, translate: bool
    ) -> bool:
        """Overlay callback for Write-to-talk: queue the text, show status."""
        ok = self.submit_text(text, translate)
        if not ok:
            return False
        waiting = f"⌨️ Write — စာသားရိုက်ပြီး ပို့ · {label}"
        self.set_leg_status(leg, f"⏳ ဘာသာပြန်နေတယ် — {label}")

        def back_to_wait() -> None:
            if self.running() and not self._robot_busy:
                self.set_leg_status(leg, waiting)

        timer = threading.Timer(3.0, back_to_wait)
        timer.daemon = True
        timer.start()
        return True

    def robot_busy(self) -> bool:
        return self._robots and self._robot_busy

    def _robot_started(self) -> None:
        """Worker thread: a robot turn (translate → LLM → translate → TTS) began."""
        with self.lock:
            self._robot_busy = True
            self.robot_en = ""
            self.robot_my = ""
        avatar_state.update(mode="thinking", emotion="neutral")
        overlay = self._ptt_overlay
        if overlay is not None:
            try:
                overlay.set_state("robot")
            except Exception:
                pass
        self.set_status("🤖 ဖြေနေတယ် — ခဏစောင့်ပါ …")

    def _robot_mood(self, emotion: str) -> None:
        """Worker thread: the robot reply's mood tag drives the avatar face."""
        if not self._robots:
            return
        avatar_state.update(emotion=str(emotion or "neutral"))

    def _robot_finished(self) -> None:
        """Worker thread: the robot reply is done — listen again."""
        with self.lock:
            self._robot_busy = False
        avatar_state.update(mode="idle")
        overlay = self._ptt_overlay
        if overlay is not None:
            try:
                overlay.set_state("idle")
            except Exception:
                pass
        if not self.stop_event.is_set():
            waiting = self._robot_wait_status
            if waiting:
                self.set_status(waiting)

    def clear_robot_history(self) -> None:
        """🧹 button: clear the history and the three robot boxes."""
        with self.lock:
            self.lines.clear()
            self.robot_user = ""
            self.robot_en = ""
            self.robot_my = ""
        avatar_state.update(text="", heard="")
        translator = self._robot_translator
        reset = getattr(translator, "reset", None)
        if callable(reset):
            try:
                reset()
            except Exception:
                pass

    def update_robot_prompt(self, prompt: str, roleplay: str = "") -> None:
        """Apply an edited System prompt / Role-play to the running robot.

        The next robot turn uses the new text (no restart needed); when no
        session is running this is a no-op.
        """
        translator = self._robot_translator
        setter = getattr(translator, "set_prompt", None)
        if callable(setter):
            try:
                setter(prompt, roleplay)
            except Exception:
                pass

    def add_line(self, line: str) -> None:
        leg = getattr(self._tls, "leg", None) if self._both else None
        with self.lock:
            self.lines.append(f"[{leg}] {line}" if leg else line)
            if self._robots:
                match = LINE_PATTERN.match(line)
                if not match:
                    return
                code = match.group(1).lower()
                text = match.group(2)
                if code == "robot-en":
                    self.robot_en = text
                elif code == "robot-my":
                    self.robot_my = text
                    # The reply text arrives right before TTS starts: switch
                    # the avatar from thinking to speaking so its pose follows
                    # the voice (the lips are driven by the /pcm audio).
                    avatar_state.update(text=text, mode="speaking")
                elif code == "my":
                    self.robot_user = text
                    avatar_state.update(heard=text)
                return
            if self.custom:
                match = LINE_PATTERN.match(line)
                if not match:
                    return
                code = match.group(1).lower()
                text = match.group(2)
                top, bottom = self.box_langs
                if code == top or bottom is None:
                    self.english = text
                elif code == bottom:
                    self.burmese = text
                return
            if self.direction == "both":
                # Keep both legacy boxes live, and fill the per-direction
                # pairs: EN→MY (other person) and MY→EN (me).
                english_match = EN_PATTERN.match(line)
                if english_match:
                    text = english_match.group(1)
                    self.english = text
                    if leg == "my2en":
                        self.both_en_out = text
                    else:
                        self.both_en_src = text
                burmese_match = MY_PATTERN.match(line)
                if burmese_match:
                    text = burmese_match.group(1)
                    self.burmese = text
                    if leg == "my2en":
                        self.both_my_src = text
                    else:
                        self.both_my_out = text
                return
            english = EN_PATTERN.match(line)
            if english:
                text = english.group(1)
                if self.direction == "my2en":
                    # Progressive chunks: keep the English text growing.
                    self.english = f"{self.english} {text}".strip() if self.english else text
                    if len(self.english) > 600:
                        self.english = self.english[-600:].lstrip()
                else:
                    self.english = text
                    self.burmese = ""
            burmese = MY_PATTERN.match(line)
            if burmese:
                self.burmese = burmese.group(1)

    def set_partial(self, text: str) -> None:
        """Live (not yet finalized) transcript while the user speaks."""
        leg = getattr(self._tls, "leg", None) if self._both else None
        with self.lock:
            if self._robots:
                self.robot_user = text
                return
            if self.direction == "both":
                # EN→MY hears English, MY→EN hears Burmese: keep each leg's
                # partial in its own box so they do not overwrite each other.
                if leg == "en2my":
                    self.english = text
                    self.both_en_src = text
                elif leg == "my2en":
                    self.burmese = text
                    self.both_my_src = text
                return
            if not self.custom:
                self.burmese = text
                return
            top, bottom = self.box_langs
            if bottom is None or self.source_lang == top:
                self.english = text
            else:
                self.burmese = text

    def start(
        self,
        source_kind: str,
        mic_device: int | None,
        audio_modes: Any,
        speaker_device: int | None,
        english_only: bool,
        show_window: bool,
        speed: float,
        direction: str = "en2my",
        translate: bool = True,
        models: dict[str, Any] | None = None,
        virtual_device: int | None = None,
        ptt: bool = False,
        write: bool = False,
    ) -> bool:
        if self.running():
            return False
        self.stop_event.clear()
        modes = normalize_audio_modes(audio_modes)
        if "virtual" in modes and virtual_device is None and "speakers" not in modes:
            # Legacy single-mode call: the 4th positional device was the virtual mic.
            virtual_device = speaker_device
            speaker_device = None
        models = dict(models or {})
        custom = direction == "custom"
        robots = direction == "robots"
        if custom:
            models = resolve_custom_models(models)
            translate = models["translator"] != "off"
            english_only = not translate
        if robots:
            # My Robots always runs on the microphone, always translates, and
            # always gates the mic through the PTT / Write-to-talk overlay.
            # It shows its text in the three robot boxes + avatar bubbles, so
            # the floating subtitle window is always off in robot mode.
            models = resolve_robots_models(models)
            source_kind = "mic"
            translate = True
            english_only = False
            show_window = False
        effective = (
            "my2en" if robots else effective_direction(direction, models.get("asr"))
        )
        # Push-to-talk / Write-to-talk: MY→EN (fixed, Customize or Both's
        # MY→EN leg) and any Customize Models run with a mic source
        # (EN→MY-style pipeline too).  Both need the microphone.
        mic_overlay = source_kind == "mic" and (effective == "my2en" or custom)
        # Robots mode: PTT is forced on unless Write-to-talk is the only input.
        use_ptt = (bool(ptt) or (robots and not bool(write))) and mic_overlay
        use_write = bool(write) and mic_overlay
        self._ptt_enabled = use_ptt
        self._write_enabled = use_write
        self._ptt_gate.clear()
        if robots:
            source_lang, target_lang, box_langs = "my", "my", ("my", "my")
        elif custom:
            source_lang, target_lang = models["source"], models["target"]
            box_langs: tuple[str | None, str | None] = custom_box_codes(
                source_lang, target_lang
            )
        elif effective == "my2en":
            source_lang, target_lang, box_langs = "my", "en", ("en", "my")
        else:
            source_lang, target_lang, box_langs = "en", "my", ("en", "my")
        with self.lock:
            self.english = ""
            self.burmese = ""
            self.lines.clear()
            self.web_url = ""
            self.error = ""
            self.direction = effective
            self.custom = custom
            self.source_lang = source_lang
            self.target_lang = target_lang
            self.box_langs = box_langs
            self._robots = robots
            self._robot_busy = False
            self._robot_wait_status = ""
            self.robot_user = ""
            self.robot_en = ""
            self.robot_my = ""
        avatar_state.reset(enabled=robots)
        self.set_status("စတင်နေတယ် …")
        metrics.reset()
        self.thread = threading.Thread(
            target=self._run,
            args=(
                source_kind,
                mic_device,
                modes,
                speaker_device,
                english_only,
                show_window,
                speed,
                direction,
                translate,
                models or None,
                virtual_device,
                None,  # window_offset (Both mode passes it directly)
                use_ptt,
                use_write,
            ),
            daemon=True,
            name="myanmar-live-translator-session",
        )
        self.thread.start()
        return True

    def start_both(
        self,
        models: dict[str, Any] | None = None,
        mic_device: int | None = None,
        speaker_device: int | None = None,
        virtual_device: int | None = None,
        show_window: bool = True,
        speed: float = 1.25,
        ptt: bool = False,
        write: bool = False,
    ) -> bool:
        """Run EN→MY and MY→EN at the same time in one Session.

        Each leg owns its translator/TTS instances, queues and input device;
        both share only the stop event and the displayed history.  With
        ``ptt=True`` the MY→EN mic is gated by the hold-to-talk overlay; with
        ``write=True`` the Write-to-talk window sends typed text to that leg.
        """
        if self.running():
            return False
        self.stop_event.clear()
        self._ptt_enabled = bool(ptt)
        self._write_enabled = bool(write)
        self._ptt_gate.clear()
        resolved = resolve_both_models(models)
        with self.lock:
            self.english = ""
            self.burmese = ""
            self.lines.clear()
            self.web_url = ""
            self.error = ""
            self.direction = "both"
            self.custom = False
            self._robots = False
            self._robot_busy = False
            self.source_lang = "en"
            self.target_lang = "my"
            self.box_langs = ("en", "my")
            self._leg_status = {}
            self.both_en_src = ""
            self.both_my_out = ""
            self.both_my_src = ""
            self.both_en_out = ""
        avatar_state.reset(enabled=False)
        self._both = True
        self.set_status("စတင်နေတယ် …")
        metrics.reset()
        self.thread = threading.Thread(
            target=self._run_both,
            args=(
                resolved,
                mic_device,
                speaker_device,
                virtual_device,
                show_window,
                speed,
                bool(ptt),
                bool(write),
            ),
            daemon=True,
            name="myanmar-live-translator-both",
        )
        self.thread.start()
        return True

    def _run_both(
        self,
        models: dict[str, dict[str, str]],
        mic_device: int | None,
        speaker_device: int | None,
        virtual_device: int | None,
        show_window: bool,
        speed: float,
        ptt: bool = False,
        write: bool = False,
    ) -> None:
        errors: list[str] = []
        system_input = find_system_audio_input()
        if system_input is None:
            self._both = False
            self.error = "BlackHole 2ch input မတွေ့ပါ — BlackHole 2ch install လုပ်ပါ"
            self.set_status(f"error: {self.error}")
            return
        if virtual_device is None:
            virtual_device = find_virtual_output(exclude=system_input)
        if virtual_device is None or virtual_device == system_input:
            self._both = False
            self.error = (
                "Both mode အတွက် BlackHole 16ch (သို့) system input မဟုတ်တဲ့ "
                "virtual mic device တစ်ခု လိုတယ် — `brew install --cask blackhole-16ch`"
            )
            self.set_status(f"error: {self.error}")
            return
        if speaker_device is None:
            speaker_device = local_output_device()

        def run_en() -> None:
            self._tls.leg = "en2my"
            try:
                self._run(
                    "blackhole",
                    None,
                    ["speakers"],
                    speaker_device,
                    False,
                    show_window,
                    speed,
                    direction="en2my",
                    translate=True,
                    models=models["en2my"],
                    virtual_device=None,
                )
            except Exception as exc:  # defensive: _run already catches
                errors.append(f"EN→MY: {exc}")
                with self.lock:
                    self.error = errors[-1]
                self.set_status(f"error: {exc}")
            finally:
                self._tls.leg = None

        def run_my() -> None:
            self._tls.leg = "my2en"
            try:
                self._run_my2en(
                    "mic",
                    mic_device,
                    ["virtual"],
                    None,
                    show_window,
                    speed,
                    True,
                    models=models["my2en"],
                    virtual_device=virtual_device,
                    window_offset=BOTH_MY2EN_WINDOW_OFFSET,
                    ptt=ptt,
                    write=write,
                )
            except Exception as exc:  # defensive: _run_my2en already catches
                errors.append(f"MY→EN: {exc}")
                with self.lock:
                    self.error = errors[-1]
                self.set_status(f"error: {exc}")
            finally:
                self._tls.leg = None

        t_en = threading.Thread(target=run_en, daemon=True, name="both-en2my")
        t_my = threading.Thread(target=run_my, daemon=True, name="both-my2en")
        t_en.start()
        t_my.start()
        t_en.join()
        t_my.join()
        self._both = False
        if self.stop_event.is_set():
            self.set_status("ရပ်ထားတယ်")
        elif errors:
            self.set_status(f"error: {' | '.join(errors)}")
        elif not self.error:
            self.set_status("ပြီးသွားပြီ")

    def stop(self) -> None:
        self.stop_event.set()
        if self.running():
            self.set_status("ရပ်နေတယ် …")

    def _run(
        self,
        source_kind: str,
        mic_device: int | None,
        audio_modes: Any,
        speaker_device: int | None,
        english_only: bool,
        show_window: bool,
        speed: float,
        direction: str = "en2my",
        translate: bool = True,
        models: dict[str, Any] | None = None,
        virtual_device: int | None = None,
        window_offset: tuple[int, int] | None = None,
        ptt: bool = False,
        write: bool = False,
    ) -> None:
        modes = normalize_audio_modes(audio_modes)
        models = dict(models or {})
        leg = getattr(self._tls, "leg", None) if self._both else None
        custom = direction == "custom"
        robots = direction == "robots"
        if custom:
            models = resolve_custom_models(models)
            translate = models["translator"] != "off"
            english_only = not translate
        if robots or effective_direction(direction, models.get("asr")) == "my2en":
            self._run_my2en(
                source_kind,
                mic_device,
                modes,
                speaker_device,
                show_window,
                speed,
                translate,
                models=models,
                virtual_device=virtual_device,
                ptt=ptt,
                write=write,
                robots=robots,
            )
            return
        if custom:
            source_lang = models["source"]
            target_lang = models["target"]
            translator_choice = models["translator"]
            tts_choice = models["tts"]
            speak_source = translator_choice == "none"
            source_code, target_code = source_lang.upper(), target_lang.upper()
            source_info = LANGUAGES[source_lang]
            target_info = LANGUAGES[target_lang]
        else:
            source_lang, target_lang = "en", "my"
            translator_choice = str(models.get("translator") or "voxnexus")
            tts_choice = str(models.get("tts") or default_tts_for("my"))
            speak_source = False
            source_code, target_code = "EN", "MY"
            source_info = LANGUAGES["en"]
            target_info = LANGUAGES["my"]
        if tts_choice == "off":
            modes = []
        # Push-to-talk / Write-to-talk: only Customize Models with a mic
        # source (the fixed EN→MY mode stays always-listening).  MY→EN-style
        # custom runs were forwarded to _run_my2en above, which owns its own
        # overlay.
        use_ptt = bool(ptt) and source_kind == "mic" and custom
        use_write = bool(write) and source_kind == "mic" and custom
        translator: Any | None = None
        window: Any | None = None
        overlay: Any | None = None
        typed_queue: Any | None = None
        tts_worker: Any | None = None
        server: Any | None = None
        hub: StreamHub | None = None
        awake: Any | None = None
        try:
            awake = start_keep_awake()
            # Pick up AirPods / Bluetooth devices connected after the app started.
            reload_devices()
            system_input: int | None = None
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
                device = find_system_audio_input()
                if device is None:
                    raise RuntimeError(
                        "System-audio input မတွေ့ပါ — " + system_audio_help()
                    )
                system_input = device
                source = SoundDeviceSource(device=device)
                source_label = f"System audio ({SYSTEM_AUDIO_LABEL})"
                self.set_status("မော်ဒယ် တင်နေတယ် …")

            # Push-to-talk only listens while the button is held, so short
            # words (<0.5 s) should still produce a chunk on release.
            chunker = UtteranceChunker(min_seconds=0.2 if use_ptt else 0.5)
            transcriber = make_transcriber(language=str(source_info["qwen"] or "English"))
            if not english_only and translator_choice != "none":
                if translator_choice == "myanmar":
                    # MyanmarTranslator-210M-Pro is bidirectional: its
                    # direction token picks <2my> or <2en>.
                    from .my_translator import MyanmarTranslator

                    direction_arg = (
                        "my2en"
                        if (source_lang, target_lang) == ("my", "en")
                        else "en2my"
                    )
                    self.set_status("မော်ဒယ် တင်နေတယ် — Translator (MyanmarTranslator) …")
                    translator = MyanmarTranslator(direction=direction_arg)
                    translator.load()
                elif translator_choice == "mytranslation":
                    # MyTranslation-300M-Base: bidirectional EN <-> MY with
                    # <2my> / <2en> direction tokens (runs on MPS).
                    from .mytranslation import MyTranslationTranslator

                    direction_arg = (
                        "my2en"
                        if (source_lang, target_lang) == ("my", "en")
                        else "en2my"
                    )
                    self.set_status(
                        "မော်ဒယ် တင်နေတယ် — Translator (MyTranslation-300M) …"
                    )
                    translator = MyTranslationTranslator(direction=direction_arg)
                    translator.load()
                elif custom:
                    from .my_translator import VoxNexusMyTranslator

                    self.set_status(
                        f"မော်ဒယ် တင်နေတယ် — Translator ({language_label(source_lang)}→{language_label(target_lang)} · VoxNexus) …"
                    )
                    translator = VoxNexusMyTranslator(
                        source=str(source_info["flores"]),
                        target=str(target_info["flores"]),
                    )
                    translator.load()
                else:
                    self.set_status("မော်ဒယ် တင်နေတယ် — Translator (VoxNexus) …")
                    translator = Translator()
                    translator.start()
            if not self.stop_event.is_set():
                self.set_status("မော်ဒယ် တင်နေတယ် — ASR (Qwen3-ASR) …")
                transcriber.load()
            if show_window:
                try:
                    window = SubtitleWindow(offset=window_offset)
                    window.start()
                except SubtitleWindowError:
                    window = None

            audio_labels: list[str] = []
            sinks: list[Any] = []
            if "stream" in modes:
                hub = StreamHub()
                server = start_server(
                    hub, host="0.0.0.0", port=STREAM_PORT, speed=speed
                )
                with self.lock:
                    self.web_url = f"http://{lan_ip()}:{STREAM_PORT}/"
                audio_labels.append("Stream")
            if "speakers" in modes:
                speaker_name = "Speakers"
                if speaker_device is not None:
                    try:
                        speaker_name = f"Speakers: {list_devices()[speaker_device].get('name', speaker_device)}"
                    except Exception:
                        speaker_name = f"Speakers #{speaker_device}"
                sinks.append(LocalSpeakerSink(device=speaker_device))
                audio_labels.append(speaker_name)
            if "virtual" in modes:
                sink_device = resolve_virtual_sink(virtual_device, system_input)
                speaker_name = f"Virtual mic #{sink_device}"
                try:
                    speaker_name = f"Virtual mic: {list_devices()[sink_device].get('name', speaker_name)}"
                except Exception:
                    pass
                sinks.append(
                    LocalSpeakerSink(
                        device=sink_device, channels=_sink_channels(sink_device)
                    )
                )
                audio_labels.append(speaker_name)
            local_sink = combine_sinks(sinks)
            if modes:
                # One speaker feeds every checked output (stream + local sinks).
                if tts_choice == "kokoro":
                    from .kokoro import KokoroStreamSpeaker

                    speaker_obj: Any = KokoroStreamSpeaker()
                    tts_label = "Kokoro am_liam"
                elif tts_choice == "nara":
                    from .nara import NaraStreamSpeaker

                    speaker_obj = NaraStreamSpeaker()
                    tts_label = "Nara Mini v1 (shoon)"
                else:
                    speaker_obj = HowardSpeaker(device=None)
                    tts_label = "Howard"
                tts_worker = StreamTTSWorker(hub, speaker_obj, local=local_sink)
                if not self.stop_event.is_set():
                    # Preload TTS now (after ASR finished loading, to avoid the
                    # concurrent tokenizer crash) so the first sentences are
                    # translated and spoken immediately when capture starts.
                    self.set_status(f"မော်ဒယ် တင်နေတယ် — TTS ({tts_label}) …")
                    tts_worker.speaker.load()
                    tts_worker.start()

            suffix = f" · 🔊 {' + '.join(audio_labels)}" if audio_labels else ""
            arrow = (
                f" → {language_label(target_lang)}"
                if translate and not speak_source
                else ""
            )
            ptt_label = f"{source_label}{arrow}"
            ptt_active = False
            write_active = False
            if (use_ptt or use_write) and not self.stop_event.is_set():
                overlay_mode = (
                    "both" if (use_ptt and use_write) else ("ptt" if use_ptt else "write")
                )
                if use_write:
                    typed_queue = queue.Queue(maxsize=8)
                    self._typed_queue = typed_queue
                try:
                    overlay = PTTOverlay(
                        on_press=(lambda: self._ptt_press(leg, ptt_label))
                        if use_ptt
                        else None,
                        on_release=(lambda: self._ptt_release(leg, ptt_label))
                        if use_ptt
                        else None,
                        on_text=(
                            lambda text, translate: self._write_submit(
                                leg, ptt_label, text, translate
                            )
                        )
                        if use_write
                        else None,
                        mode=overlay_mode,
                    )
                    overlay.start()
                    self._ptt_overlay = overlay
                    self._ptt_gate.clear()
                    ptt_active = use_ptt
                    write_active = use_write
                except PTTOverlayError:
                    overlay = None
                    self._ptt_overlay = None
                    self._ptt_gate.clear()
                    ptt_active = False
                    write_active = False
                    if typed_queue is not None and self._typed_queue is typed_queue:
                        self._typed_queue = None
                    typed_queue = None
            if not self.stop_event.is_set():
                if ptt_active:
                    self.set_status(f"🎤 PTT — ဖိထားပြီး ပြောပါ · {ptt_label}{suffix}")
                elif write_active:
                    self.set_status(
                        f"⌨️ Write — စာသားရိုက်ပြီး ပို့ · {ptt_label}{suffix}"
                    )
                else:
                    self.set_status(f"နားထောင်နေတယ် — {source_label}{suffix}")
            run_pipeline(
                source,
                chunker,
                transcriber,
                emit=self._leg_emit(leg),
                on_level=lambda level: metrics.set_audio_level(
                    level, chunker.detector.noise
                ),
                translator=translator,
                window=window,
                stream_worker=tts_worker,
                should_stop=self.stop_event.is_set,
                source_code=source_code,
                target_code=target_code,
                speak_source=speak_source,
                gate=self._ptt_gate if (ptt_active or write_active) else None,
                typed_queue=typed_queue,
            )
        except Exception as exc:  # surfaced in the UI status box
            with self.lock:
                self.error = str(exc)
            self.set_status(f"error: {exc}")
        finally:
            if overlay is not None:
                self._ptt_gate.clear()
                try:
                    overlay.close()
                except Exception:
                    pass
                if self._ptt_overlay is overlay:
                    self._ptt_overlay = None
            if typed_queue is not None and self._typed_queue is typed_queue:
                self._typed_queue = None
            if translator is not None:
                translator.close()
            if window is not None:
                window.close()
            if tts_worker is not None:
                tts_worker.stop(wait=False, drain=False)
                close_speaker = getattr(tts_worker.speaker, "close", None)
                if callable(close_speaker):
                    try:
                        close_speaker()
                    except Exception:
                        pass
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

    def _run_my2en(
        self,
        source_kind: str,
        mic_device: int | None,
        audio_modes: Any,
        speaker_device: int | None,
        show_window: bool,
        speed: float,
        translate: bool,
        models: dict[str, Any] | None = None,
        virtual_device: int | None = None,
        window_offset: tuple[int, int] | None = None,
        ptt: bool = False,
        write: bool = False,
        robots: bool = False,
    ) -> None:
        """Myanmar speech (mic or system audio) -> ASR (MY) -> translator -> Kokoro -> checked outputs."""
        from .kokoro import KokoroSpeaker
        from .my_asr import make_my_asr
        from .my_pipeline import run_my_to_en
        from .my_translator import make_my_translator

        modes = normalize_audio_modes(audio_modes)
        models = dict(models or {})
        robots = bool(robots)
        leg = getattr(self._tls, "leg", None) if self._both else None
        custom = bool(models.get("source") and models.get("target")) and not robots
        if robots:
            # My Robots: mic only, PTT / Write-to-talk overlay always on;
            # no floating subtitle window (boxes + avatar bubbles show text).
            models = resolve_robots_models(models)
            source_kind = "mic"
            source_lang, target_lang = "my", "my"
            show_window = False
            asr_choice = models.get("asr") or None
            translator_choice = None
            tts_choice = models.get("tts", default_tts_for("my"))
            source_code, target_code = "MY", "ROBOT-MY"
            speak_source = False
            translate = True
            if not ptt and not write:
                ptt = True
        elif custom:
            source_lang = str(models["source"])
            target_lang = str(models["target"])
            asr_choice = models.get("asr") or None
            translator_choice = models.get("translator") or None
            tts_choice = models.get("tts", "off")
            source_code, target_code = source_lang.upper(), target_lang.upper()
            speak_source = translator_choice == "none"
        else:
            source_lang, target_lang = "my", "en"
            asr_choice = models.get("asr") or None
            translator_choice = models.get("translator") or None
            tts_choice = models.get("tts", default_tts_for("en"))
            source_code, target_code = "MY", "EN"
            speak_source = False
        if tts_choice == "off":
            modes = []

        asr: Any | None = None
        translator: Any | None = None
        tts: Any | None = None
        window: Any | None = None
        overlay: Any | None = None
        typed_queue: Any | None = None
        awake: Any | None = None
        hub: StreamHub | None = None
        server: Any | None = None
        sink: LocalSpeakerSink | None = None
        try:
            awake = start_keep_awake()
            reload_devices()
            input_device: int | None = None
            if source_kind == "mic":
                source: Any = SoundDeviceSource(device=mic_device)
                source_label = "Microphone"
                if mic_device is not None:
                    try:
                        source_label = f"Mic: {list_devices()[mic_device].get('name', mic_device)}"
                    except Exception:
                        source_label = f"Mic #{mic_device}"
            else:
                input_device = find_system_audio_input()
                if input_device is None:
                    raise RuntimeError(
                        "System-audio input မတွေ့ပါ — " + system_audio_help()
                    )
                source = SoundDeviceSource(device=input_device)
                source_label = f"System audio ({SYSTEM_AUDIO_LABEL})"

            audio_labels: list[str] = []
            sinks: list[Any] = []
            if "stream" in modes or robots:
                # My Robots always runs the HTTP hub on :8765 so the 3D avatar
                # viewer (/avatar/, /events, /pcm) is reachable even when the
                # "Browser Stream" output is not checked.
                hub = StreamHub(mode="my2en")
                try:
                    server = start_server(
                        hub,
                        host="0.0.0.0",
                        port=STREAM_PORT,
                        speed=speed,
                        mode="my2en",
                    )
                except OSError as exc:
                    hub.close()
                    hub = None
                    self.add_line(
                        f"⚠️ Avatar/stream server မဖွင့်နိုင်ပါ (port {STREAM_PORT}: {exc})"
                    )
                if server is not None:
                    with self.lock:
                        self.web_url = (
                            f"http://127.0.0.1:{STREAM_PORT}/avatar/"
                            if robots
                            else f"http://{lan_ip()}:{STREAM_PORT}/"
                        )
                    if "stream" in modes:
                        audio_labels.append("Stream")
            if "speakers" in modes:
                sink_device = speaker_device
                if sink_device is None:
                    sink_device = local_output_device()
                speaker_name = f"Speakers #{sink_device}"
                try:
                    speaker_name = str(
                        list_devices()[sink_device].get("name", speaker_name)
                    )
                except Exception:
                    pass
                sinks.append(
                    LocalSpeakerSink(
                        device=sink_device, channels=_sink_channels(sink_device)
                    )
                )
                audio_labels.append(speaker_name)
            if "virtual" in modes:
                sink_device = resolve_virtual_sink(virtual_device, input_device)
                speaker_name = f"Virtual mic #{sink_device}"
                try:
                    speaker_name = str(
                        list_devices()[sink_device].get("name", speaker_name)
                    )
                except Exception:
                    pass
                sinks.append(
                    LocalSpeakerSink(
                        device=sink_device, channels=_sink_channels(sink_device)
                    )
                )
                audio_labels.append(speaker_name)
            sink = combine_sinks(sinks)

            self.set_status("မော်ဒယ် တင်နေတယ် — ASR (MY) …")
            asr = make_my_asr(asr_choice)
            asr_label = "Raj" if asr.__class__.__name__ == "RajStreamingASR" else "freococo"
            self.set_status(f"မော်ဒယ် တင်နေတယ် — ASR (MY · {asr_label}) …")
            asr.load()
            if robots and not self.stop_event.is_set():
                from .robots import RobotTranslator

                self.set_status(
                    "မော်ဒယ် တင်နေတယ် — Robot translators (MY→EN · EN→MY) …"
                )
                translator = RobotTranslator(
                    translator_in=models["translator_in"],
                    translator_out=models["translator_out"],
                    url=models["url"],
                    model=models["model"],
                    prompt=models["prompt"],
                    roleplay=models.get("roleplay", ""),
                    memory_turns=models["memory"],
                    emit=self._leg_emit(leg),
                    on_status=self.set_status,
                    on_mood=self._robot_mood,
                )
                self._robot_translator = translator
                translator.load()
            elif translate and not speak_source and not self.stop_event.is_set():
                translator_label = {
                    "myanmar": "MyanmarTranslator",
                    "mytranslation": "MyTranslation-300M",
                }.get(str(translator_choice or "").strip().lower(), "VoxNexus")
                if custom:
                    self.set_status(
                        f"မော်ဒယ် တင်နေတယ် — Translator ({language_label(source_lang)}→{language_label(target_lang)} · {translator_label}) …"
                    )
                    translator = make_my_translator(
                        translator_choice,
                        source=str(LANGUAGES[source_lang]["flores"]),
                        target=str(LANGUAGES[target_lang]["flores"]),
                    )
                else:
                    self.set_status(f"မော်ဒယ် တင်နေတယ် — Translator (MY→EN · {translator_label}) …")
                    translator = make_my_translator(translator_choice)
                translator.load()
            if translate and modes and not self.stop_event.is_set():
                if tts_choice == "howard":
                    from .tts import HowardFloatSpeaker

                    self.set_status("မော်ဒယ် တင်နေတယ် — TTS (Howard · မြန်မာအသံ) …")
                    tts = HowardFloatSpeaker()
                elif tts_choice == "nara":
                    from .nara import NaraSpeaker

                    self.set_status("မော်ဒယ် တင်နေတယ် — TTS (Nara Mini v1 · shoon) …")
                    tts = NaraSpeaker()
                else:
                    self.set_status("မော်ဒယ် တင်နေတယ် — TTS (Kokoro am_liam) …")
                    tts = KokoroSpeaker()
                tts.load()
            if show_window:
                try:
                    window = SubtitleWindow(
                        primary="en" if (translate and target_lang == "en") else "my",
                        offset=window_offset,
                    )
                    window.start()
                except SubtitleWindowError:
                    window = None
            suffix = f" · 🔊 {' + '.join(audio_labels)}" if audio_labels else ""
            arrow = (
                f" → {language_label(target_lang)}" if translate and not speak_source else ""
            )
            ptt_label = f"{source_label}{arrow}"
            ptt_active = False
            write_active = False
            if (ptt or write) and source_kind == "mic":
                overlay_mode = "both" if (ptt and write) else ("ptt" if ptt else "write")
                if write:
                    typed_queue = queue.Queue(maxsize=8)
                    self._typed_queue = typed_queue
                try:
                    overlay = PTTOverlay(
                        on_press=(lambda: self._ptt_press(leg, ptt_label))
                        if ptt
                        else None,
                        on_release=(lambda: self._ptt_release(leg, ptt_label))
                        if ptt
                        else None,
                        on_text=(
                            lambda text, translate: self._write_submit(
                                leg, ptt_label, text, translate
                            )
                        )
                        if write
                        else None,
                        mode=overlay_mode,
                    )
                    if robots:
                        overlay.lock_busy = True
                    overlay.start()
                    self._ptt_overlay = overlay
                    self._ptt_gate.clear()
                    ptt_active = bool(ptt)
                    write_active = bool(write)
                except PTTOverlayError:
                    overlay = None
                    self._ptt_overlay = None
                    self._ptt_gate.clear()
                    ptt_active = False
                    write_active = False
                    if typed_queue is not None and self._typed_queue is typed_queue:
                        self._typed_queue = None
                    typed_queue = None
                    if robots:
                        raise RuntimeError(
                            "PTT / Write-to-talk overlay ဖွင့်မရပါ — My Robots ကို "
                            "overlay မပါဘဲ မသုံးနိုင်ပါ (mic ကို ခလုတ်နဲ့ပဲ ဖွင့်တာမို့ပါ)။"
                        )
            if robots and not ptt_active and not write_active:
                raise RuntimeError(
                    "PTT / Write-to-talk overlay မဖွင့်ရပါ — My Robots ကို overlay နဲ့ပဲ သုံးနိုင်ပါ။"
                )
            if not self.stop_event.is_set():
                if robots:
                    if ptt_active and write_active:
                        waiting = (
                            f"🤖 Robot — 🎤 ဖိထားပြီးပြောပါ / ⌨️ စာရိုက်ပြီးပို့ပါ · "
                            f"{ptt_label}{suffix}"
                        )
                    elif ptt_active:
                        waiting = f"🤖 Robot — 🎤 ဖိထားပြီး ပြောပါ · {ptt_label}{suffix}"
                    else:
                        waiting = f"🤖 Robot — ⌨️ စာသားရိုက်ပြီး ပို့ပါ · {ptt_label}{suffix}"
                    self._robot_wait_status = waiting
                    self.set_status(waiting)
                elif ptt_active:
                    self.set_status(f"🎤 PTT — ဖိထားပြီး ပြောပါ · {ptt_label}{suffix}")
                elif write_active:
                    self.set_status(
                        f"⌨️ Write — စာသားရိုက်ပြီး ပို့ · {ptt_label}{suffix}"
                    )
                else:
                    self.set_status(f"နားထောင်နေတယ် — {source_label}{arrow}{suffix}")

            def on_partial(text: str) -> None:
                self.set_partial(text)
                if window is not None:
                    try:
                        window.show("", text)
                    except Exception:
                        pass

            run_my_to_en(
                source,
                asr,
                translator,
                tts,
                sink,
                emit=self._leg_emit(leg),
                should_stop=self.stop_event.is_set,
                on_partial=on_partial,
                window=window,
                hub=hub,
                translate=translate,
                source_code=source_code,
                target_code=target_code,
                speak_source=speak_source,
                gate=self._ptt_gate if (ptt_active or write_active) else None,
                typed_queue=typed_queue,
                on_job_start=self._robot_started if robots else None,
                on_job_end=self._robot_finished if robots else None,
            )
        except Exception as exc:  # surfaced in the UI status box
            with self.lock:
                self.error = str(exc)
            self.set_status(f"error: {exc}")
        finally:
            self._ptt_gate.clear()
            self._robot_busy = False
            avatar_state.reset(enabled=False)
            if self._robot_translator is translator:
                self._robot_translator = None
            if typed_queue is not None and self._typed_queue is typed_queue:
                self._typed_queue = None
            if self._ptt_overlay is not None:
                try:
                    self._ptt_overlay.close()
                except Exception:
                    pass
                self._ptt_overlay = None
            if asr is not None:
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
            stop_keep_awake(awake)
            if self.stop_event.is_set():
                self.set_status("ရပ်ထားတယ်")
            elif not self.error:
                self.set_status("ပြီးသွားပြီ")


def _web_markdown(url: str) -> str:
    if not url:
        return ""
    if url.rstrip("/").endswith("/avatar"):
        return (
            "### 🎭 3D Avatar — My Robots\n"
            f"Browser မှာ ဖွင့်ပါ: [{url}]({url})\n\n"
            "My Robots Start လုပ်ထားရင် avatar က အလိုလို ချိတ်ထားတယ် — "
            "PTT ဖိစဉ် နားထောင်၊ စဉ်းစားနေချိန် ခေါင်းငြမ်း၊ အသံထွက်နေချိန် နှုတ်ခမ်းလှုပ်ရှား (lip-sync) ကို ကြည့်ရန်။"
        )
    return (
        "### 🔊 ဖုန်း/တခြားစက်နဲ့ နားထောင်ရန်\n"
        f"Browser မှာ ဖွင့်ပါ: [{url}]({url})\n\n"
        "Mac ရဲ့ browser နဲ့ဖွင့်ရင် အသံပြန်ဖမ်းမိနိုင်တာမို့ LAN device က ပိုကောင်းပါတယ်။"
    )


MODE_NOTES = {
    "en2my": (
        "### English → မြန်မာ\n"
        "System audio (BlackHole 2ch) သို့ Microphone ကနေ English အသံ ယူပြီး မြန်မာစာသား + Howard အသံ ထုတ်မယ်။ "
        "Audio output က checkbox ဖြစ်လို့ လိုချင်တာ အားလုံး အမှန်ခြစ်နိုင်တယ် — Browser Stream (LAN page) / Speakers (Mac speaker, AirPods) / Virtual mic (BlackHole — TTS ကို OmeTV/OBS စတဲ့ app ရဲ့ mic အဖြစ်)။ ဘာမှ မခြစ်ရင် စာသားပဲ (အသံမထုတ်)။ ရွေးထားတာကို သိမ်းထားမယ်။ "
        "English only ခြစ်ရင် ဘာသာပြန်မလုပ်ဘူး။ Models: Qwen3-ASR → VoxNexus-MT → Howard။"
    ),
    "my2en": (
        "### မြန်မာ → English\n"
        "1. **YouTube မြန်မာ ဗီဒီယိုကို English စာသား + English အသံနဲ့ ကြည့်ရန်**: System output = **Multi-Output Device** (Speakers/AirPods + BlackHole 2ch) ထားပါ → Source = **System audio (BlackHole)**, Audio output မှာ **Speakers / Device** ကို အမှန်ခြစ်ပြီး Speaker device မှာ **MacBook Air Speakers / AirPods** ရွေး → Start။ (Stream ပါ လိုချင်ရင် Browser Stream ကိုပါ ခြစ်။)\n"
        "2. **OmeTV / OBS ရဲ့ virtual mic အဖြစ် သုံးရန်**: Audio output မှာ **🎙 Virtual mic (BlackHole)** ကို အမှန်ခြစ်ပြီး Virtual mic device = **BlackHole 16ch** (သို့ BlackHole 2ch) ရွေးပါ။ Speakers နဲ့ Virtual mic ကို တစ်ခါတည်း နှစ်ခုလုံး ခြစ်ထားလည်း ရတယ်။ OmeTV/OBS ရဲ့ Microphone ကို အဲဒီ device ရွေးပါ။\n"
        "3. **Browser Stream (LAN page)**: English အသံ + စာသားကို ဖုန်း/တခြားစက်ရဲ့ browser မှာ နားထောင်နိုင်တယ် (အောက်က link)။\n"
        "4. System audio source အတွက် Multi-Output ထဲမှာ **BlackHole 2ch** ကိုပဲ ခြစ်ပါ (BlackHole 16ch မခြစ်ပါနဲ့); Output ကို BlackHole ရွေးရင် input (2ch) နဲ့ မတူတဲ့ device (16ch) ဖြစ်ရမယ်။\n"
        "5. **မြန်မာစာသားပဲ ပြ** ခြစ်ရင် English မပြန်ဘူး၊ မပြောဘူး (transcript ပဲ)။ Models: ASR (MY) freococo/myanmar_asr (default; `MY_ASR=raj` → Raj MLX, `MY_ASR=nara_sar` → Nara SAR ONNX) → VoxNexus-MT (my→en) → Kokoro am_liam။\n"
        "6. **🎤 Push-to-talk overlay** — Options က checkbox ဖွင့်ထားရင် ညာဘက်အပေါ်ထောင့်မှာ hold-to-talk ခလုတ်လေး ပေါ်လာမယ်: ဖိထားစဉ် mic ကိုပဲ နားထောင်ပြီး လွှတ်လိုက်တာနဲ့ ချက်ချင်း English ပြန်ပို့မယ် — အပြင်သံ/တခြားလူစကား လုံးဝ မဝင်တော့ဘူး။"
    ),
    "both": (
        "### 🔀 Both Customize — EN→MY + MY→EN တပြိုင်တည်း\n"
        "နှစ်ဖက်လုံးကို စက်တစ်လုံးတည်းမှာ တပြိုင်တည်း run မယ် (translator/TTS instance နှစ်ခု သီးခြား၊ တစ်ဖက်ကို တစ်ဖက် စောင့်မနေရ)။\n"
        "- **EN→MY**: System audio (**BlackHole 2ch** — Multi-Output Device ကနေ ယူ) → `Qwen3-ASR` → Translator → TTS → **Speaker / Output device** (AirPods/Headphones ရွေးပါ)။\n"
        "- **MY→EN**: **Microphone** (ရွေးထားတဲ့ mic) → ASR → Translator → TTS → **Virtual mic** (BlackHole 16ch — OmeTV/Meet/Facebook ရဲ့ Microphone ကို ဒီ device ရွေးပါ)။\n\n"
        "⚠️ **နားကြပ်သုံးပါ (AirPods)** — EN→MY မြန်မာအသံကို speaker ကနေ ထုတ်ပြီး mic ထဲ ပြန်ဝင်ရင် echo ဖြစ်မယ်။ "
        "AirPods (သို့) headphone ကို Speaker device မှာ ရွေးပါ။ BlackHole 2ch (system input) နဲ့ BlackHole 16ch (virtual mic) က မတူတဲ့ device ဖြစ်ရမယ်။ "
        "ရွေးထားတဲ့ model နဲ့ device တွေကို `.cache/both_models.json` / `.cache/both_routing.json` မှာ သိမ်းထားမယ်။\n"
        "**🎤 Push-to-talk overlay** (Options က checkbox) ဖွင့်ထားရင် ညာဘက်အပေါ်ထောင့်မှာ ခလုတ်လေး ပေါ်လာမယ် — ဖိထားစဉ်ပဲ mic ကို နားထောင်ပြီး လွှတ်လိုက်တာနဲ့ ချက်ချင်း English ပြန်ပို့မယ် (အပြင်သံတွေ မဝင်တော့ဘူး)။"
    ),
    "custom": (
        "### 🧩 Customize Models\n"
        "**Input language** (အသံ/မူရင်း) နဲ့ **Output language** (ထွက်လာမယ့် စာသား/အသံ) ကို အရင်ရွေးပါ — "
        "ပြီးရင် အဲ့ဒီဘာသာစကားတွေကို လုပ်နိုင်တဲ့ ASR · Translator · TTS တွေကို ရွေးပါ။ "
        "**ဘာသာစကားတူရွေးရင်** (ဥပမာ English → English / မြန်မာ → မြန်မာ) Translator မလိုဘဲ TTS က မူရင်းစာသားကို ဖတ်မယ်။ "
        "ASR = Input language ကို လုပ်နိုင်တာ (Qwen3 = ဘာသာစကား ၃၀ · freococo = မြန်မာ · Raj = မြန်မာ + English · Nara SAR = မြန်မာ + English, ONNX CPU); "
        "Translator = Input → Output pair ကို လုပ်နိုင်တာ (VoxNexus = ဘာသာစကား ၃၃ မျိုး · MyanmarTranslator = EN ↔ MY သာ · MyTranslation-300M = EN ↔ MY သာ, MPS); "
        "TTS — Howard = မြန်မာအသံ, Kokoro am_liam = English အသံ, Nara Mini v1 shoon = မြန်မာ + English အသံ (local ONNX, CPU) (ဘာသာစကားနဲ့ မကိုက်ရင် သတိပေးချက် ပြမယ်)။ "
        "Translator = Off ရွေးရင် ဘာသာမပြန်ဘဲ စာသားပဲ ပြမယ် (အသံမထုတ်)။\n"
        "**🎤 Push-to-talk overlay** (Options က checkbox — default ပိတ်) ဖွင့်ထားပြီး Source = **Microphone** ရွေးထားရင် ညာဘက်အပေါ်ထောင့်မှာ hold-to-talk ခလုတ်လေး ပေါ်လာမယ်: ဖိထားစဉ်ပဲ mic ကို နားထောင်ပြီး လွှတ်လိုက်တာနဲ့ ချက်ချင်း ဘာသာပြန်မယ် (အပြင်သံတွေ မဝင်တော့ဘူး) — Customize Models ရဲ့ ဘယ် input/output language နဲ့မဆို ရတယ်။ "
        "**⌨️ Write-to-talk window** (Options က checkbox — default ပိတ်) ဖွင့်ထားရင်လည်း Source = **Microphone** မှာ သီးခြား text field window ပေါ်လာမယ် — စာသားရိုက်ပြီး Enter နှိပ်ရင် ASR မသုံးဘဲ တိုက်ရိုက် ဘာသာပြန် + TTS ပို့မယ်။ Window ထဲက **✓ ဘာသာပြန်** (default ON) ကို OFF လုပ်ရင် ရိုက်တဲ့စာသားကို ဘာသာမပြန်ဘဲ တိုက်ရိုက်ဖတ်မယ်။"
    ),
    "robots": (
        "### 🤖 My Robots — မြန်မာပြော → AI (Ollama) ဖြေ → မြန်မာအသံ\n"
        "**🎤 Push-to-talk** (ဖိထားပြီးပြော၊ လွှတ်ရင် ပို့) သို့မဟုတ် **⌨️ Write-to-talk** (စာရိုက်ပြီး Enter) နဲ့ပဲ ပြောပါ — "
        "Robot စဉ်းစားနေ/ပြောနေချိန်မှာ mic ကို လုံးဝ မဖမ်းဘူး (echo မဝင်၊ AirPods မလိုဘဲ speaker နဲ့တောင် ရ)။\n"
        "- **လမ်းကြောင်း**: မြန်မာ ASR → Translator (MY→EN) → **Ollama LLM** (URL ထဲက server, `think=false`) → Translator (EN→MY) → မြန်မာ TTS။\n"
        "- Translator နှစ်ခုကို အမျိုးအစား တူတူ (ဥပမာ VoxNexus ချင်း) ဒါမှမဟုတ် မတူတာ ရွေးနိုင်တယ်။ "
        "Ollama ကို local (`http://127.0.0.1:11434`) ဒါမှမဟုတ် LAN/အခြား machine ကနေလည်း ခေါ်နိုင်တယ်။ "
        "URL ဘေးက **🔄 စစ်ဆေး** နှိပ်ရင် server မှာ ရှိတဲ့ model စာရင်း ထုတ်ပြမယ်။\n"
        "- Write window ရဲ့ **✓ ဘာသာပြန်** = ဘာသာပြန်ပြီး LLM ဆီပို့ · **✗ ဘာသာပြန်** = ရိုက်တဲ့စာသားအတိုင်း LLM ဆီ တိုက်ရိုက်ပို့။ "
        "Robot ဖြေနေချိန် ထပ်ပို့ရင် ignore ဖြစ်မယ် — ပြီးမှ ပြန်ပို့ပါ။\n"
        "- 🎭 **Role-play** text field — ဇာတ်ကောင် / အခြေအနေကို ကြိုရေးထားပါ (ဥပမာ \"You are a pirate captain…\") — "
        "**Start တိုင်း System prompt နောက်မှာ အလိုလို ပေါင်းထည့်ပြီး LLM ဆီ ပို့မယ်**; ရေးထားတာ auto-save ဖြစ်တယ် "
        "(session run နေစဉ်ပြောင်းလည်း နောက်အလှည့်ကစပြီး သုံးမယ်)။\n"
        "- 🔇 အသံမထွက်စေချင်ရင် Audio output အကုန် မခြစ်ပါနဲ့ — စာသားပဲ ပြမယ် (သို့) Stream ခြစ်ပြီး နားကပ်နဲ့ နားထောင်ပါ။"
    ),
}

TRANSLATE_OFF_LABELS = {
    "en2my": "English only (မြန်မာ မပြန်)",
    "my2en": "မြန်မာစာသားပဲ ပြ (English မပြန် / မပြောနဲ့)",
}


USE_CASES_MD = """
- **ဘာသာစကား လေ့လာသူများ** — မြန်မာလိုပြောပြီး English စာသား + အသံ ချက်ချင်းထွက် (speaking / pronunciation practice); English YouTube, podcast, movie ကို မြန်မာစာသား + မြန်မာအသံနဲ့ နားထောင် (listening); **Both Customize** နဲ့ တစ်ဖက်က English ပြော၊ ကိုယ်က မြန်မာလိုပြန်ပြီး စကားပြောလေ့ကျင့်; **Write-to-talk** နဲ့ မသိတဲ့ စာသားကို ရိုက်ထည့်ပြီး ဘာသာပြန်/အသံထွက် နားထောင် (mic မလို)
- **Video creator / content creator များ** — မြန်မာ voice-over ကို English အသံ + စာသားနဲ့ နိုင်ငံတကာ audience ဆီ ပို့ (BlackHole virtual mic → OBS/recording); TikTok Live / YouTube Live / OmeTV မှာ မြန်မာလိုပြောရင် နိုင်ငံခြားကြည့်သူတွေ English အသံနဲ့ ကြား; English video/lecture ကို မြန်မာအသံနဲ့ ပြန်ပြော (dubbing); ညဘက်/တိတ်ဆိတ်ချိန် Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်
- **နိုင်ငံတကာနဲ့ ဆက်ဆံရေး** — Zoom / Google Meet / Discord ခေါ်ဆိုမှုမှာ virtual mic ကနေ မြန်မာလိုပြောရင် ဟိုဘက်က English ကြား; OmeTV / video chat / client call / interview practice; freelancer နဲ့ online seller; ခရီးသွားစဉ် interpreter
- **ပညာရေး / မိသားစု / ကလေးသူငယ်များ** — ဆရာ/ကျူရှင် မြန်မာလိုရှင်းပြပြီး English စာသား/အသံ ထုတ်; နိုင်ငံခြားမှာ နေတဲ့ မြန်မာ / မြန်မာမှာ နေတဲ့ နိုင်ငံခြားသားနဲ့ နှစ်ဘက်သုံးဘာသာပြော; **ကလေးသူငယ်များ** — နိုင်ငံတကာ video (သီချင်း၊ ကာတွန်း၊ ပညာပေး channel၊ English ပုံပြင်) ကို EN→MY နဲ့ မြန်မာစာသား + မြန်မာအသံနဲ့ ကြည့်နိုင်တာမို့ အင်္ဂလိပ်စာ မတတ်သေးတဲ့ ကလေးတွေလည်း နားလည်နိုင်မယ်; ဖတ်တတ်ပြီးသား ကလေးအတွက် floating subtitle window နဲ့ စာဖတ်လေ့ကျင့်နိုင်; account မလို၊ cloud မတက်၊ ကလေးရဲ့ အသံ/ကြည့်တဲ့အကြောင်းအရာ ဘယ်မှ မပို့ — မိဘတွေ စိတ်ချရ
- **Accessibility / နေ့စဉ်ဘဝ** — နားမကြားသူများအတွက် တိုက်ရိုက်စာတန်း (floating subtitle window); စကားပြောရခက်သူ / အသံမထွက်ချင်သူ Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်စေ; အင်္ဂလိပ်စာ မတတ်သူ မြန်မာလိုပြောပြီး English စာသား/အသံ ရ
- **အလုပ် / သတင်းအချက်အလက်** — English lecture / webinar / meeting ကို မြန်မာစာသားနဲ့ လိုက်နာ; မြန်မာ news / YouTube ကို English အသံနဲ့ နားထောင် (MY→EN); တွေ့ဆုံမေးမြန်းမှု မှတ်တမ်း (ခွင့်ပြုချက်ရှိရင်)
- **ကိုယ်ပိုင်လုံခြုံမှု / offline** — audio နဲ့ စာသား cloud မတက် (local ပဲ) → အလုပ်၊ ဆေးဘက်ဆိုင်ရာ၊ ဥပဒေရေးရာ စကားဝိုင်းတွေအတွက် စိတ်ချရ; model download ပြီးရင် internet မလိုဘဲ run; LAN stream (`:8765`) နဲ့ ဖုန်း/တခြားစက်က နားထောင်
"""


MODELS_CREDIT_MD = """
ဒီ app မှာ သုံးထားတဲ့ AI model တစ်ခုချင်းစီရဲ့ ဖန်တီးသူ (creator) နဲ့ မူရင်း reference link များ။
Model weight ဖိုင်တွေကို repo ထဲ မထည့်ထားဘဲ Hugging Face ကနေ ကိုယ်တိုင် download လုပ်သုံးတာပါ —
license အားလုံးက သက်ဆိုင်ရာ ဖန်တီးသူတွေရဲ့ ပိုင်ဆိုင်မှုပါ။

| Model | အသုံးပြုပုံ | Creator / Reference | License |
|---|---|---|---|
| Qwen3-ASR-0.6B-8bit | EN→MY ASR (default) · Customize ၃၀ ဘာသာစကား | [mlx-community/Qwen3-ASR-0.6B-8bit](https://huggingface.co/mlx-community/Qwen3-ASR-0.6B-8bit) | Apache-2.0 |
| VoxNexus-MT-0.6B-GGUF | EN→MY translator (default) · MY→EN option | [voxnexusai/VoxNexus-MT-0.6B-GGUF](https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF) | VoxNexus Community License 1.0 + Gemma Terms (gated — weight မပြန်ဖြန့်ရ) |
| VoxNexus-MT CLI engine | translator runtime | [VoxNexusAI/voxnexus-mt.cpp](https://github.com/VoxNexusAI/voxnexus-mt.cpp) | MIT |
| Howard-0.6B | EN→MY မြန်မာ TTS (default) | [aungzaythant/Howard-0.6B](https://huggingface.co/aungzaythant/Howard-0.6B) | Apache-2.0 |
| Kokoro-82M | MY→EN English TTS (default) | [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) · [mlx-community/Kokoro-82M-4bit](https://huggingface.co/mlx-community/Kokoro-82M-4bit) | Apache-2.0 |
| Nara Mini v1 | TTS option (မြန်မာ + English) | [YeeNyunn/nara-mini-v1](https://huggingface.co/YeeNyunn/nara-mini-v1) | Apache-2.0 |
| freococo/myanmar_asr | MY→EN ASR (default) | [freococo/myanmar_asr](https://huggingface.co/freococo/myanmar_asr) | Apache-2.0 |
| Raj-0.6B | MY→EN streaming ASR option | [aungzaythant/Raj-0.6B](https://huggingface.co/aungzaythant/Raj-0.6B) | Apache-2.0 |
| Nara SAR | MY→EN ASR option (မြန်မာ + English) | [YeeNyunn/nara-sar](https://huggingface.co/YeeNyunn/nara-sar) | Apache-2.0 |
| MyanmarTranslator-210M-Pro | MY→EN translator (GUI / Both default) | [freococo/MyanmarTranslator-210M-Pro](https://huggingface.co/freococo/MyanmarTranslator-210M-Pro) | Apache-2.0 |
| MyTranslation_300M_Base | EN↔MY translator option · Both EN→MY default | [freococo/MyTranslation_300M_Base](https://huggingface.co/freococo/MyTranslation_300M_Base) | Apache-2.0 |

**Built with:** Gradio · MLX · mlx-audio · mlx_qwen3_asr · PyTorch · ONNX Runtime · pyidaungsu · misaki · spaCy · ffmpeg · BlackHole 2ch/16ch

**Author & Maintainer:** Win Htike · Code written with AI assistance (WorkBuddy AI — mainly DeepSeek-V4.1-Flash-1214, ~80%, and Hy4 Flash) — idea, design decisions, testing and maintenance by Win Htike · built over 4 days.
"""


SETUP_GUIDE = """
### Setup (တစ်ခါပဲ လုပ်ရမယ်)
1. **BlackHole 2ch** install လုပ်ပါ (system audio loopback)။
2. **Audio MIDI Setup** → `+` → **Create Multi-Output Device** → `MacBook Air Speakers` + `BlackHole 2ch` ကို အမှန်ခြစ်ပါ။
3. System Settings → Sound → Output ကို အဲဒီ **Multi-Output Device** ရွေးပါ။
4. Terminal (ဒါမှမဟုတ် ဒီ app ကို run နေတဲ့ app) ကို **Microphone permission** ပေးပါ။
5. Chrome (သို့) စက်ထဲက မည်သည့် player မဆို English video/audio ဖွင့်ပြီး **Start** နှိပ်ပါ — မြန်မာစာသားက floating window နဲ့ ဒီ page မှာ ပေါ်လာမယ်။
6. **Audio output (checkbox — လိုချင်သလောက် ရွေး)** — EN→MY / Customize / MY→EN အားလုံးမှာ **Browser Stream**, **Speakers / Device**, **🎙 Virtual mic (BlackHole)** ကို လိုချင်တာ အားလုံး အမှန်ခြစ်နိုင်တယ် (ဘာမှ မခြစ်ရင် စာသားပဲ၊ အသံမထုတ်)။ Virtual mic ခြစ်ရင် BlackHole device ရွေးလို့ရတယ် (TTS အသံကို OmeTV/OBS/Zoom စတဲ့ app ရဲ့ mic အဖြစ် သုံး)။ System audio source အတွက် input (BlackHole 2ch) နဲ့ output က မတူတဲ့ device ဖြစ်ရမယ် — **BlackHole 16ch** ထပ်တင်ပါ (`brew install --cask blackhole-16ch`)။ ရွေးထားတဲ့ checkbox နဲ့ device တွေကို `.cache/output_settings.json` မှာ သိမ်းထားလို့ page ပြန် reload / app ပြန် restart လုပ်လည်း အတိုင်း ပြန်ပေါ်တယ်။
7. **🎤 Push-to-talk overlay** (Options checkbox, default ပိတ်; `.cache/ui_settings.json` မှာ သိမ်း) — ဖွင့်ထားရင် session စတဲ့အခါ ညာဘက်အပေါ်ထောင့်မှာ hold-to-talk ခလုတ်လေး ပေါ်လာမယ်။ MY→EN leg နဲ့ **Customize Models (Source = Microphone)** တို့က ခလုတ်ကို ဖိထားစဉ်ပဲ mic နားထောင်ပြီး လွှတ်လိုက်တာနဲ့ ချက်ချင်း အတည်ယူ (translate + TTS) မယ် — အပြင်သံ မဝင်။
8. **⌨️ Write-to-talk window** (Options checkbox, default ပိတ်; `.cache/ui_settings.json` မှာ သိမ်း) — ဖွင့်ထားရင် session စတဲ့အခါ သီးခြား text-field window တစ်ခု ပေါ်လာမယ်။ စာသားရိုက်ပြီး **Enter** နှိပ်ရင် ASR/mic ကို မထိဘဲ တိုက်ရိုက် ဘာသာပြန် + TTS (virtual mic/speakers/stream) ကို ပို့မယ်။ Window ထဲက **✓ ဘာသာပြန်** checkbox က default ON — OFF ဆိုရင် ရိုက်တဲ့စာသားကို ဘာသာမပြန်ဘဲ target voice နဲ့ တိုက်ရိုက်ဖတ်မယ်။ Enter ပြီးရင် focus က field ထဲမှာပဲ ဆက်ရှိမယ် (Esc / အပြင်နှိပ်မှ လွှတ်)။ Write-to-talk ခြစ်ထားပြီး PTT မခြစ်ထားရင် mic ကို လုံးဝ မဖမ်းဘူး (စာသားပဲ ပို့)။
"""


def build_ui() -> Any:
    import gradio as gr

    session = Session()
    saved_models = load_custom_models()
    saved_custom = custom_selection(
        saved_models["source"],
        saved_models["target"],
        saved_models["asr"],
        saved_models["translator"],
        saved_models["tts"],
    )
    saved_output = load_output_settings()
    initial_modes: list[str] = saved_output["modes"]
    initial_speaker_choices = output_devices()
    _, initial_speaker = merge_choices(
        initial_speaker_choices, saved_output["speaker_device"], "auto"
    )
    initial_virtual_choices = virtual_output_choices(
        exclude=find_system_audio_input()
    )
    _, initial_virtual = merge_choices(
        initial_virtual_choices,
        saved_output["virtual_device"],
        initial_virtual_choices[0][1] if initial_virtual_choices else None,
    )
    saved_both = load_both_models()
    saved_both_routing = load_both_routing()
    saved_robots = load_robots_models()
    saved_robots_routing = load_robots_routing()
    saved_ui = load_ui_settings()
    both_choices = both_model_choices()
    robot_choices = robots_model_choices()
    initial_avatar_names = avatar_model_names()
    initial_avatar_model = avatar_config()["name"] or ""
    initial_mic_choices = input_devices()
    _, initial_mic = merge_choices(
        initial_mic_choices, saved_both_routing["mic"], "default"
    )

    def refresh() -> tuple[Any, ...]:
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
            f"**{state['top_label']}**",
            f"**{state['bottom_label']}**",
            state["both_en_src"],
            state["both_my_out"],
            state["both_my_src"],
            state["both_en_out"],
            state["robot_user"],
            state["robot_en"],
            state["robot_my"],
            metrics.format_text(),
            metrics.format_advanced_text(),
        )

    def on_advanced_toggle(enabled: Any) -> Any:
        return gr.update(visible=bool(enabled), value=metrics.format_advanced_text())

    def on_help_toggle(opened: Any) -> tuple[Any, Any, Any]:
        """Show/hide the usage instructions (hidden by default)."""
        show = not bool(opened)
        return (
            show,
            gr.update(visible=show),
            gr.update(
                value="✖ အသုံးပြုနည်း ပိတ်ရန်" if show else "📖 အသုံးပြုနည်း / Help ပြရန်"
            ),
        )

    def _selection_updates(
        source_choice: Any,
        target_choice: Any,
        asr_choice: Any,
        translator_choice: Any,
        tts_choice: Any,
    ) -> tuple[Any, Any, Any]:
        state = custom_selection(
            source_choice,
            target_choice,
            asr_choice,
            translator_choice,
            tts_choice,
        )
        return (
            gr.update(choices=state["asr_choices"], value=state["asr_value"]),
            gr.update(
                choices=state["translator_choices"],
                value=state["translator_value"],
                interactive=True,
            ),
            gr.update(
                choices=state["tts_choices"],
                value=state["tts_value"],
                interactive=state["tts_interactive"],
            ),
        )

    def _note(
        source_choice: Any,
        target_choice: Any,
        asr_choice: Any,
        translator_choice: Any,
        tts_choice: Any,
    ) -> Any:
        resolved = save_custom_models(
            {
                "source": source_choice,
                "target": target_choice,
                "asr": asr_choice,
                "translator": translator_choice,
                "tts": tts_choice,
            }
        )
        return gr.update(
            value=custom_note_markdown(
                resolved["source"],
                resolved["target"],
                resolved["asr"],
                resolved["translator"],
                resolved["tts"],
            )
        )

    def on_toggle(
        direction: str,
        source_kind: str,
        mic_choice: Any,
        audio_modes: Any,
        speaker_choice: Any,
        virtual_choice: Any,
        translate_off: bool,
        show_window: bool,
        speed: float,
        asr_choice: Any = None,
        translator_choice: Any = None,
        tts_choice: Any = None,
        source_choice: Any = None,
        target_choice: Any = None,
        both_en_translator: Any = None,
        both_en_tts: Any = None,
        both_my_asr: Any = None,
        both_my_translator: Any = None,
        both_my_tts: Any = None,
        both_en_asr: Any = None,
        ptt: bool = False,
        write: bool = False,
        robots_asr: Any = None,
        robots_translator_in: Any = None,
        robots_translator_out: Any = None,
        robots_tts: Any = None,
        robots_url: Any = None,
        robots_model: Any = None,
        robots_prompt: Any = None,
        robots_roleplay: Any = None,
        robots_memory: Any = None,
    ) -> tuple[Any, ...]:
        if session.running():
            session.stop()
            return refresh()
        save_ui_settings({"ptt": bool(ptt), "write": bool(write)})
        if direction == "both":
            # Both mode: EN→MY always plays to the speaker/headphone device,
            # MY→EN always feeds the virtual mic (BlackHole 16ch); the audio
            # output checkboxes and source radio are hidden in this mode.
            models = save_both_models(
                {
                    "en2my": {
                        "asr": both_en_asr,
                        "translator": both_en_translator,
                        "tts": both_en_tts,
                    },
                    "my2en": {
                        "asr": both_my_asr,
                        "translator": both_my_translator,
                        "tts": both_my_tts,
                    },
                }
            )
            save_both_routing(
                {
                    "mic": mic_choice,
                    "speaker": speaker_choice,
                    "virtual": virtual_choice,
                }
            )
            auto_speaker, speaker_index = parse_speaker_choice(speaker_choice)
            both_speaker = local_output_device() if auto_speaker else speaker_index
            session.start_both(
                models=models,
                mic_device=parse_mic_choice(mic_choice),
                speaker_device=both_speaker,
                virtual_device=parse_device_choice(virtual_choice),
                show_window=bool(show_window),
                speed=float(speed),
                ptt=bool(ptt),
                write=bool(write),
            )
            return refresh()
        modes = normalize_audio_modes(audio_modes)
        save_output_settings(
            {
                "modes": modes,
                "speaker_device": speaker_choice,
                "virtual_device": virtual_choice,
            }
        )
        mic_device = parse_mic_choice(mic_choice) if source_kind == "mic" else None
        speaker_device: int | None = None
        if "speakers" in modes:
            auto, index = parse_speaker_choice(speaker_choice)
            speaker_device = local_output_device() if auto else index
        virtual_device: int | None = None
        if "virtual" in modes:
            virtual_device = parse_device_choice(virtual_choice)
        if direction == "robots":
            # My Robots: microphone only, PTT / Write-to-talk overlay always
            # on (Session.start forces PTT on when neither box is checked).
            robots_models = save_robots_models(
                {
                    "asr": robots_asr,
                    "translator_in": robots_translator_in,
                    "translator_out": robots_translator_out,
                    "tts": robots_tts,
                    "url": robots_url,
                    "model": robots_model,
                    "prompt": robots_prompt,
                    "roleplay": robots_roleplay,
                    "memory": robots_memory,
                }
            )
            save_robots_routing(
                {
                    "mic": mic_choice,
                    "speaker": speaker_choice,
                    "virtual": virtual_choice,
                }
            )
            session.start(
                "mic",
                parse_mic_choice(mic_choice),
                modes,
                speaker_device,
                False,
                False,  # robots: no floating subtitle window
                float(speed),
                direction="robots",
                translate=True,
                models=robots_models,
                virtual_device=virtual_device,
                ptt=bool(ptt),
                write=bool(write),
            )
            return refresh()
        if direction == "custom":
            models = save_custom_models(
                {
                    "source": source_choice,
                    "target": target_choice,
                    "asr": asr_choice,
                    "translator": translator_choice,
                    "tts": tts_choice,
                }
            )
            session.start(
                source_kind,
                mic_device,
                modes,
                speaker_device,
                False,
                bool(show_window),
                float(speed),
                direction="custom",
                translate=True,
                models=models,
                virtual_device=virtual_device,
                ptt=bool(ptt),
                write=bool(write),
            )
            return refresh()
        if effective_direction(direction, asr_choice) == "my2en":
            session.start(
                source_kind,
                mic_device,
                modes,
                speaker_device,
                False,
                bool(show_window),
                float(speed),
                direction="my2en",
                translate=not bool(translate_off),
                virtual_device=virtual_device,
                ptt=bool(ptt),
                write=bool(write),
            )
            return refresh()
        session.start(
            source_kind,
            mic_device,
            modes,
            speaker_device,
            bool(translate_off),
            bool(show_window),
            float(speed),
            direction="en2my",
            virtual_device=virtual_device,
        )
        return refresh()

    def can_refresh() -> bool:
        return not session.running()

    def speaker_exclude(direction: str, source_kind: str) -> int | None:
        if direction == "both" or source_kind != "mic":
            return find_system_audio_input()
        return None

    def on_direction_change(
        direction: str,
        audio_modes: Any,
        current_speaker: Any,
        asr_choice: Any = None,
        translator_choice: Any = None,
        tts_choice: Any = None,
        source_choice: Any = None,
        target_choice: Any = None,
        source_kind: str = "blackhole",
        current_virtual: Any = None,
    ) -> tuple[Any, ...]:
        custom = direction == "custom"
        both = direction == "both"
        robots = direction == "robots"
        effective = "my2en" if robots else effective_direction(direction, asr_choice)
        modes = normalize_audio_modes(audio_modes)
        show_mic = both or robots or source_kind == "mic"
        show_speaker = both or robots or "speakers" in modes
        show_virtual = both or robots or "virtual" in modes
        choices, value = _merge_speaker(
            effective, current_speaker, refresh=can_refresh()
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            current_virtual,
            refresh=can_refresh(),
            exclude=speaker_exclude(
                "both" if both else effective, "mic" if robots else source_kind
            ),
            virtual_only=True,
        )
        robots_note_update = gr.update()
        if both:
            routing = load_both_routing()
            mic_choices, mic_value = merge_choices(
                input_devices(refresh=can_refresh()), routing["mic"], "default"
            )
            mic_update = gr.update(
                visible=True, choices=mic_choices, value=mic_value
            )
            resolved_both = load_both_models()
            asr_update = translator_update = tts_update = gr.update()
            note = ""
            both_note_update = gr.update(value=both_note_markdown(resolved_both))
        elif robots:
            routing = load_robots_routing()
            mic_choices, mic_value = merge_choices(
                input_devices(refresh=can_refresh()), routing["mic"], "default"
            )
            mic_update = gr.update(
                visible=True, choices=mic_choices, value=mic_value
            )
            asr_update = translator_update = tts_update = gr.update()
            note = ""
            both_note_update = gr.update()
            robots_note_update = gr.update(value=robots_note_markdown(load_robots_models()))
        else:
            mic_update = gr.update(visible=show_mic)
            both_note_update = gr.update()
        if custom:
            resolved = resolve_custom_models(
                {
                    "source": source_choice,
                    "target": target_choice,
                    "asr": asr_choice,
                    "translator": translator_choice,
                    "tts": tts_choice,
                }
            )
            # Entering Customize Models keeps the current selection on disk.
            save_custom_models(resolved)
            state = custom_selection(
                resolved["source"],
                resolved["target"],
                resolved["asr"],
                resolved["translator"],
                resolved["tts"],
            )
            asr_update = gr.update(
                choices=state["asr_choices"], value=state["asr_value"]
            )
            translator_update = gr.update(
                choices=state["translator_choices"],
                value=state["translator_value"],
            )
            tts_update = gr.update(
                choices=state["tts_choices"],
                value=state["tts_value"],
                interactive=state["tts_interactive"],
            )
            note = custom_note_markdown(
                resolved["source"],
                resolved["target"],
                resolved["asr"],
                resolved["translator"],
                resolved["tts"],
            )
        elif not both and not robots:
            asr_update = translator_update = tts_update = gr.update()
            note = ""
        return (
            gr.update(value=MODE_NOTES.get(direction, MODE_NOTES["en2my"]), visible=True),
            gr.update(
                label=TRANSLATE_OFF_LABELS.get(direction, TRANSLATE_OFF_LABELS["en2my"]),
                value=False,
                visible=not custom and not both and not robots,
            ),
            gr.update(visible=show_speaker, choices=choices, value=value),
            gr.update(visible=show_speaker),
            gr.update(visible=show_virtual, choices=vchoices, value=vvalue),
            gr.update(visible=show_virtual),
            gr.update(visible=custom),
            asr_update,
            translator_update,
            tts_update,
            gr.update(value=note) if custom else gr.update(),
            gr.update(visible=both),
            both_note_update,
            gr.update(visible=not both and not robots),
            gr.update(visible=not both),
            mic_update,
            gr.update(visible=show_mic),
            gr.update(visible=not both and not robots),
            gr.update(visible=both),
            gr.update(visible=robots),
            robots_note_update,
            gr.update(visible=robots),
            gr.update(visible=not robots),
        )

    def on_language_change(
        source_choice: Any,
        target_choice: Any,
        asr_choice: Any,
        translator_choice: Any,
        tts_choice: Any,
    ) -> tuple[Any, Any, Any, Any]:
        resolved = resolve_custom_models(
            {
                "source": source_choice,
                "target": target_choice,
                "asr": asr_choice,
                "translator": translator_choice,
                "tts": tts_choice,
            }
        )
        # A voice that does not match the new output language follows the
        # language's default voice (an explicit "off" stays off).
        tts_next = tts_after_target_change(tts_choice, resolved["target"])
        # Every change to the custom selection is saved immediately (no need
        # to press Start), so reopening the page restores the same models.
        save_custom_models(
            {
                "source": resolved["source"],
                "target": resolved["target"],
                "asr": resolved["asr"],
                "translator": resolved["translator"],
                "tts": tts_next,
            }
        )
        asr_update, translator_update, tts_update = _selection_updates(
            resolved["source"],
            resolved["target"],
            resolved["asr"],
            resolved["translator"],
            tts_next,
        )
        note = _note(
            resolved["source"],
            resolved["target"],
            resolved["asr"],
            resolved["translator"],
            tts_next,
        )
        return asr_update, translator_update, tts_update, note

    def on_asr_model_change(
        asr_choice: Any,
        source_choice: Any,
        target_choice: Any,
        translator_choice: Any,
        tts_choice: Any,
    ) -> Any:
        save_custom_models(
            {
                "source": source_choice,
                "target": target_choice,
                "asr": asr_choice,
                "translator": translator_choice,
                "tts": tts_choice,
            }
        )
        return _note(
            source_choice, target_choice, asr_choice, translator_choice, tts_choice
        )

    def on_translator_model_change(
        translator_choice: Any,
        tts_choice: Any,
        source_choice: Any,
        target_choice: Any,
        asr_choice: Any,
    ) -> tuple[Any, Any]:
        state = custom_selection(
            source_choice, target_choice, asr_choice, translator_choice, tts_choice
        )
        save_custom_models(
            {
                "source": source_choice,
                "target": target_choice,
                "asr": asr_choice,
                "translator": translator_choice,
                "tts": state["tts_value"],
            }
        )
        return (
            gr.update(
                choices=state["tts_choices"],
                value=state["tts_value"],
                interactive=state["tts_interactive"],
            ),
            _note(
                source_choice,
                target_choice,
                asr_choice,
                translator_choice,
                state["tts_value"],
            ),
        )

    def on_tts_model_change(
        tts_choice: Any,
        source_choice: Any,
        target_choice: Any,
        asr_choice: Any,
        translator_choice: Any,
    ) -> Any:
        save_custom_models(
            {
                "source": source_choice,
                "target": target_choice,
                "asr": asr_choice,
                "translator": translator_choice,
                "tts": tts_choice,
            }
        )
        return _note(
            source_choice, target_choice, asr_choice, translator_choice, tts_choice
        )

    def on_source_change(
        kind: str,
        current_mic: Any,
        direction: str,
        current_speaker: Any,
        audio_modes: Any,
        asr_choice: Any = None,
        current_virtual: Any = None,
    ) -> tuple[Any, Any, Any, Any, Any, Any]:
        if kind == "mic":
            choices, value = merge_choices(input_devices(refresh=can_refresh()), current_mic, "default")
            mic_update = gr.update(visible=True, choices=choices, value=value)
            mic_refresh = gr.update(visible=True)
        else:
            mic_update = gr.update(visible=direction == "both")
            mic_refresh = gr.update(visible=direction == "both")
        modes = normalize_audio_modes(audio_modes)
        show_speaker = direction == "both" or "speakers" in modes
        show_virtual = direction == "both" or "virtual" in modes
        effective = effective_direction(direction, asr_choice)
        choices, value = _merge_speaker(
            effective, current_speaker, refresh=can_refresh()
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            current_virtual,
            refresh=can_refresh(),
            exclude=speaker_exclude("both" if direction == "both" else effective, kind),
            virtual_only=True,
        )
        return (
            mic_update,
            mic_refresh,
            gr.update(visible=show_speaker, choices=choices, value=value),
            gr.update(visible=show_speaker),
            gr.update(visible=show_virtual, choices=vchoices, value=vvalue),
            gr.update(visible=show_virtual),
        )

    def on_refresh_devices(current: Any) -> Any:
        choices, value = merge_choices(input_devices(refresh=can_refresh()), current, "default")
        return gr.update(choices=choices, value=value)

    def on_audio_mode_change(
        audio_modes: Any,
        direction: str,
        current_speaker: Any,
        source_kind: str,
        asr_choice: Any = None,
        current_virtual: Any = None,
    ) -> tuple[Any, Any, Any, Any]:
        modes = normalize_audio_modes(audio_modes)
        effective = effective_direction(direction, asr_choice)
        if direction == "both":
            return (
                gr.update(visible=True),
                gr.update(visible=True),
                gr.update(visible=True),
                gr.update(visible=True),
            )
        if "speakers" in modes:
            choices, value = _merge_speaker(
                effective, current_speaker, refresh=can_refresh()
            )
            speaker_update = gr.update(visible=True, choices=choices, value=value)
            speaker_refresh = gr.update(visible=True)
        else:
            value = current_speaker
            speaker_update = gr.update(visible=False)
            speaker_refresh = gr.update(visible=False)
        if "virtual" in modes:
            vchoices, vvalue = _merge_speaker(
                effective,
                current_virtual,
                refresh=can_refresh(),
                exclude=speaker_exclude("both" if direction == "both" else effective, source_kind),
                virtual_only=True,
            )
            virtual_update = gr.update(visible=True, choices=vchoices, value=vvalue)
            virtual_refresh = gr.update(visible=True)
        else:
            vvalue = current_virtual
            virtual_update = gr.update(visible=False)
            virtual_refresh = gr.update(visible=False)
        save_output_settings(
            {"modes": modes, "speaker_device": value, "virtual_device": vvalue}
        )
        return speaker_update, speaker_refresh, virtual_update, virtual_refresh

    def on_speaker_device_change(
        audio_modes: Any, speaker_choice: Any, virtual_choice: Any
    ) -> None:
        save_output_settings(
            {
                "modes": normalize_audio_modes(audio_modes),
                "speaker_device": speaker_choice,
                "virtual_device": virtual_choice,
            }
        )

    def on_virtual_device_change(
        audio_modes: Any, speaker_choice: Any, virtual_choice: Any
    ) -> None:
        save_output_settings(
            {
                "modes": normalize_audio_modes(audio_modes),
                "speaker_device": speaker_choice,
                "virtual_device": virtual_choice,
            }
        )

    def on_refresh_speakers(
        direction: str,
        current: Any,
        source_kind: str,
        asr_choice: Any = None,
    ) -> Any:
        effective = effective_direction(direction, asr_choice)
        choices, value = _merge_speaker(effective, current, refresh=can_refresh())
        return gr.update(choices=choices, value=value)

    def on_refresh_virtual(
        direction: str,
        current: Any,
        source_kind: str,
        asr_choice: Any = None,
    ) -> Any:
        effective = effective_direction(direction, asr_choice)
        choices, value = _merge_speaker(
            effective,
            current,
            refresh=can_refresh(),
            exclude=speaker_exclude("both" if direction == "both" else effective, source_kind),
            virtual_only=True,
        )
        return gr.update(choices=choices, value=value)

    def on_refresh_all(
        current_mic: Any,
        current_speaker: Any,
        direction: str,
        source_kind: str,
        asr_choice: Any = None,
        current_virtual: Any = None,
    ) -> tuple[Any, Any, Any]:
        mic_choices, mic_value = merge_choices(
            input_devices(refresh=can_refresh()), current_mic, "default"
        )
        effective = effective_direction(direction, asr_choice)
        speaker_choices, speaker_value = _merge_speaker(
            effective, current_speaker, refresh=can_refresh()
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            current_virtual,
            refresh=can_refresh(),
            exclude=speaker_exclude("both" if direction == "both" else effective, source_kind),
            virtual_only=True,
        )
        return (
            gr.update(choices=mic_choices, value=mic_value),
            gr.update(choices=speaker_choices, value=speaker_value),
            gr.update(choices=vchoices, value=vvalue),
        )

    def on_load_output(
        source_kind: str,
        direction: str,
        asr_choice: Any = None,
    ) -> tuple[Any, Any, Any, Any, Any]:
        """Reload the saved Audio output selection from disk when a page opens."""
        saved = load_output_settings()
        modes = saved["modes"]
        effective = effective_direction(direction, asr_choice)
        speaker_choices, speaker_value = _merge_speaker(
            effective, saved["speaker_device"], refresh=False
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            saved["virtual_device"],
            refresh=False,
            exclude=speaker_exclude("both" if direction == "both" else effective, source_kind),
            virtual_only=True,
        )
        show_speaker = "speakers" in modes
        show_virtual = "virtual" in modes
        return (
            gr.update(value=modes),
            gr.update(visible=show_speaker, choices=speaker_choices, value=speaker_value),
            gr.update(visible=show_speaker),
            gr.update(visible=show_virtual, choices=vchoices, value=vvalue),
            gr.update(visible=show_virtual),
        )

    def on_load_custom() -> tuple[Any, Any, Any, Any, Any, Any]:
        """Reload the saved custom selection from disk when a page opens."""
        saved = load_custom_models()
        state = custom_selection(
            saved["source"],
            saved["target"],
            saved["asr"],
            saved["translator"],
            saved["tts"],
        )
        return (
            gr.update(value=saved["source"]),
            gr.update(value=saved["target"]),
            gr.update(choices=state["asr_choices"], value=state["asr_value"]),
            gr.update(
                choices=state["translator_choices"],
                value=state["translator_value"],
                interactive=True,
            ),
            gr.update(
                choices=state["tts_choices"],
                value=state["tts_value"],
                interactive=state["tts_interactive"],
            ),
            gr.update(
                value=custom_note_markdown(
                    saved["source"],
                    saved["target"],
                    saved["asr"],
                    saved["translator"],
                    saved["tts"],
                )
            ),
        )

    def on_both_model_change(
        en_asr: Any,
        en_translator: Any,
        en_tts: Any,
        my_asr: Any,
        my_translator: Any,
        my_tts: Any,
    ) -> Any:
        """Save the Both-mode model selection on every change."""
        resolved = save_both_models(
            {
                "en2my": {
                    "asr": en_asr,
                    "translator": en_translator,
                    "tts": en_tts,
                },
                "my2en": {
                    "asr": my_asr,
                    "translator": my_translator,
                    "tts": my_tts,
                },
            }
        )
        return gr.update(value=both_note_markdown(resolved))

    def on_both_routing_change(
        direction: str,
        mic_choice: Any,
        speaker_choice: Any,
        virtual_choice: Any,
    ) -> None:
        """Remember the Both-mode / My Robots mic / speaker / virtual-mic routing."""
        if direction == "robots":
            save_robots_routing(
                {"mic": mic_choice, "speaker": speaker_choice, "virtual": virtual_choice}
            )
            return
        if direction != "both":
            return
        save_both_routing(
            {"mic": mic_choice, "speaker": speaker_choice, "virtual": virtual_choice}
        )

    def on_load_both() -> tuple[Any, ...]:
        """Reload the saved Both-mode models from disk when a page opens."""
        saved = load_both_models()
        choices = both_model_choices()
        return (
            gr.update(choices=choices["en_asr"], value=saved["en2my"]["asr"]),
            gr.update(
                choices=choices["en_translator"],
                value=saved["en2my"]["translator"],
            ),
            gr.update(choices=choices["en_tts"], value=saved["en2my"]["tts"]),
            gr.update(choices=choices["my_asr"], value=saved["my2en"]["asr"]),
            gr.update(
                choices=choices["my_translator"],
                value=saved["my2en"]["translator"],
            ),
            gr.update(choices=choices["my_tts"], value=saved["my2en"]["tts"]),
            gr.update(value=both_note_markdown(saved)),
        )

    def on_robots_change(
        asr_choice: Any,
        translator_in: Any,
        translator_out: Any,
        tts_choice: Any,
        url: Any,
        model: Any,
        prompt: Any,
        roleplay: Any,
        memory: Any,
    ) -> Any:
        """Save the My Robots selection (incl. System prompt / Role-play) on every change."""
        resolved = save_robots_models(
            {
                "asr": asr_choice,
                "translator_in": translator_in,
                "translator_out": translator_out,
                "tts": tts_choice,
                "url": url,
                "model": model,
                "prompt": prompt,
                "roleplay": roleplay,
                "memory": memory,
            }
        )
        session.update_robot_prompt(resolved["prompt"], resolved["roleplay"])
        return gr.update(value=robots_note_markdown(resolved))

    def on_robots_check(url_choice: Any, model_choice: Any) -> tuple[Any, Any]:
        """🔄 button: ask the Ollama server for its installed models."""
        base = normalize_url(url_choice)
        note = robots_note_markdown(load_robots_models())
        try:
            names = fetch_ollama_models(base)
        except OllamaError as exc:
            return gr.update(), gr.update(value=f"{note}\n\n⚠️ {exc}")
        if not names:
            return (
                gr.update(),
                gr.update(
                    value=f"{note}\n\n⚠️ Ollama server (`{base}`) မှာ model မရှိပါ — "
                    "`ollama pull <model>` လုပ်ပါ။"
                ),
            )
        current = str(model_choice or "").strip()
        value = current if current in names else names[0]
        return (
            gr.update(choices=[(name, name) for name in names], value=value),
            gr.update(
                value=f"{note}\n\n✅ Ollama ချိတ်ရပြီ — model {len(names)} ခု: "
                + ", ".join(f"`{name}`" for name in names)
            ),
        )

    def on_load_robots() -> tuple[Any, ...]:
        """Reload the saved My Robots selection from disk when a page opens."""
        saved = load_robots_models()
        choices = robots_model_choices()
        avatar_names = avatar_model_names()
        avatar_chosen = avatar_config()["name"] or ""
        return (
            gr.update(choices=choices["asr"], value=saved["asr"]),
            gr.update(choices=choices["translator"], value=saved["translator_in"]),
            gr.update(choices=choices["translator"], value=saved["translator_out"]),
            gr.update(choices=choices["tts"], value=saved["tts"]),
            gr.update(value=saved["url"]),
            gr.update(choices=[(saved["model"], saved["model"])], value=saved["model"]),
            gr.update(value=saved["prompt"]),
            gr.update(value=saved["roleplay"]),
            gr.update(value=saved["memory"]),
            gr.update(value=robots_note_markdown(saved)),
            gr.update(choices=avatar_names, value=avatar_chosen or None),
        )

    def on_avatar_model_change(name: Any) -> None:
        """🎭 Avatar model dropdown: remember the default for the 3D viewer."""
        save_avatar_model_choice(str(name or ""))

    def on_refresh_avatar_models(current: Any) -> Any:
        """🔄 rescan ``.cache/avatar`` for ``.vrm`` files (e.g. after upload)."""
        names = avatar_model_names()
        chosen = avatar_config()["name"] or ""
        value = str(current or "") if str(current or "") in names else (chosen or None)
        return gr.update(choices=names, value=value)

    def on_delete_avatar_model(name: Any, confirmed: Any) -> tuple[Any, Any, Any]:
        """🗑 delete the selected ``.vrm`` (only when the confirm box is ticked)."""
        names = avatar_model_names()
        chosen = avatar_config()["name"] or ""
        selected = str(name or "")
        value = selected if selected in names else (chosen or None)
        if not confirmed:
            return (
                gr.update(choices=names, value=value),
                gr.update(),
                gr.update(
                    value="⚠️ ဖျက်ဖို့ **အတည်ပြု checkbox** ကို အရင်ခြစ်ပါ (ဖိုင်ကို အပြီးဖျက်မယ်)"
                ),
            )
        try:
            removed = delete_avatar_model(selected)
        except AvatarUploadError as exc:
            return (
                gr.update(choices=names, value=value),
                gr.update(value=False),
                gr.update(value=f"⚠️ {exc.message}"),
            )
        fresh_names = avatar_model_names()
        fresh_chosen = avatar_config()["name"] or ""
        return (
            gr.update(choices=fresh_names, value=fresh_chosen or None),
            gr.update(value=False),
            gr.update(value=f"🗑 `{removed}` ဖျက်ပြီး"),
        )

    def on_clear_robot() -> tuple[Any, ...]:
        """🧹 button: clear the conversation history and robot boxes."""
        session.clear_robot_history()
        return refresh()

    with gr.Blocks(title="Myanmar Live Translator — English ⇄ မြန်မာ") as demo:
        gr.Markdown("# Myanmar Live Translator — English ⇄ မြန်မာ")
        gr.Markdown(
            "☕ **လက်ဖက်ရည်တိုက်ရန် / Support:** "
            "[donate-win.netlify.app](https://donate-win.netlify.app/) — "
            "ကြိုက်တိုင်း ပံ့ပိုးနိုင်ပါတယ် (လုံးဝ ဆန္ဒအလျောက်; မပံ့ပိုးလည်း app နဲ့ feature အားလုံး အခမဲ့ပဲ)။ "
            "ဆိုက်ကို ဝင်ဖို့ VPN လိုနိုင်ပါတယ်။ · Developer: **Win Htike**"
        )
        gr.Markdown(
            "🔗 **Win Htike:** "
            "[GitHub](https://github.com/kowinhtike) · "
            "[TikTok](https://www.tiktok.com/@itbywinhtikeofficial) · "
            "[YouTube](https://www.youtube.com/@itbywinhtikeofficial) · "
            "[Facebook](https://www.facebook.com/share/19mqnRka3D/) · "
            "[Telegram](https://t.me/winailab)"
        )
        with gr.Accordion("🎯 ဘယ်လိုနေရာတွေမှာ သုံးလို့ရလဲ — Use cases", open=False):
            gr.Markdown(USE_CASES_MD)
        help_btn = gr.Button("📖 အသုံးပြုနည်း / Help ပြရန်", size="sm")
        help_open = gr.Checkbox(value=False, visible=False)
        with gr.Column(visible=False) as help_group:
            gr.Markdown(
                "**EN → MY**: Chrome/player ရဲ့ English အသံကို မြန်မာစာသားနဲ့ အသံအဖြစ် ပြမယ်။  \n"
                "**MY → EN**: မြန်မာစကား (mic / system audio) ကို English စာသားနဲ့ English အသံအဖြစ် ပြမယ်။  \n"
                "**🧩 Customize Models**: Input/Output ဘာသာစကား + ASR · Translator · TTS ကို ကိုယ်တိုင် ရွေး။  \n"
                "**🔀 Both Customize**: EN→MY နဲ့ MY→EN ကို စက်တစ်လုံးတည်းမှာ တပြိုင်တည်း — ကိုယ်က မြန်မာလိုပြောရင် ဟိုဘက်က English ကြားမယ်၊ ဟိုဘက်က English ပြောရင် ကိုယ် မြန်မာလို ကြားမယ် (AirPods/Headphone နဲ့)။  \n"
                "**🤖 My Robots**: မြန်မာလိုပြောပြီး Ollama LLM ကို မေး — ဖြေချက်ကို မြန်မာလို ပြန်ဖတ်တယ် (PTT / Write-to-talk နဲ့ပဲ; echo မဝင်)။"
            )
            mode_note = gr.Markdown(MODE_NOTES["en2my"])
            with gr.Accordion("Setup guide / ပြင်ဆင်နည်း", open=True):
                gr.Markdown(SETUP_GUIDE)
        direction = gr.Radio(
            choices=[
                ("English → မြန်မာ", "en2my"),
                ("မြန်မာ → English", "my2en"),
                ("🧩 Customize Models", "custom"),
                ("🔀 Both Customize (EN→MY + MY→EN)", "both"),
                ("🤖 My Robots (မြန်မာပြော → AI ဖြေ)", "robots"),
            ],
            value="en2my",
            label="Direction",
        )
        with gr.Accordion(
            "🧩 Customize Models — Language · ASR · Translator · TTS", open=True, visible=False
        ) as custom_group:
            with gr.Row():
                source_lang = gr.Dropdown(
                    choices=[(LANGUAGES[c]["label"], c) for c in INPUT_LANGUAGES],
                    value=saved_models["source"],
                    label="Input language",
                    allow_custom_value=True,
                )
                target_lang = gr.Dropdown(
                    choices=[(LANGUAGES[c]["label"], c) for c in OUTPUT_LANGUAGES],
                    value=saved_models["target"],
                    label="Output language",
                    allow_custom_value=True,
                )
            with gr.Row():
                asr_model = gr.Dropdown(
                    choices=saved_custom["asr_choices"],
                    value=saved_custom["asr_value"],
                    label="ASR",
                    allow_custom_value=True,
                )
                translator_model = gr.Dropdown(
                    choices=saved_custom["translator_choices"],
                    value=saved_custom["translator_value"],
                    label="Translator",
                    allow_custom_value=True,
                )
                tts_model = gr.Dropdown(
                    choices=saved_custom["tts_choices"],
                    value=saved_custom["tts_value"],
                    interactive=bool(saved_custom["tts_interactive"]),
                    label="TTS",
                    allow_custom_value=True,
                )
            custom_note = gr.Markdown(
                custom_note_markdown(
                    saved_models["source"],
                    saved_models["target"],
                    saved_models["asr"],
                    saved_models["translator"],
                    saved_models["tts"],
                )
            )
        with gr.Accordion(
            "🔀 Both Customize Models — EN→MY + MY→EN တပြိုင်တည်း (AirPods နဲ့)",
            open=True,
            visible=False,
        ) as both_group:
            both_note = gr.Markdown(both_note_markdown(saved_both))
            with gr.Row():
                both_en_asr = gr.Dropdown(
                    choices=both_choices["en_asr"],
                    value=saved_both["en2my"]["asr"],
                    label="Both · EN→MY ASR",
                    allow_custom_value=True,
                )
                both_en_translator = gr.Dropdown(
                    choices=both_choices["en_translator"],
                    value=saved_both["en2my"]["translator"],
                    label="Both · EN→MY Translator",
                    allow_custom_value=True,
                )
                both_en_tts = gr.Dropdown(
                    choices=both_choices["en_tts"],
                    value=saved_both["en2my"]["tts"],
                    label="Both · EN→MY TTS",
                    allow_custom_value=True,
                )
            with gr.Row():
                both_my_asr = gr.Dropdown(
                    choices=both_choices["my_asr"],
                    value=saved_both["my2en"]["asr"],
                    label="Both · MY→EN ASR",
                    allow_custom_value=True,
                )
                both_my_translator = gr.Dropdown(
                    choices=both_choices["my_translator"],
                    value=saved_both["my2en"]["translator"],
                    label="Both · MY→EN Translator",
                    allow_custom_value=True,
                )
                both_my_tts = gr.Dropdown(
                    choices=both_choices["my_tts"],
                    value=saved_both["my2en"]["tts"],
                    label="Both · MY→EN TTS",
                    allow_custom_value=True,
                )
        with gr.Accordion(
            "🤖 My Robots — မြန်မာပြော → Ollama LLM → မြန်မာအသံ (PTT / Write-to-talk)",
            open=True,
            visible=False,
        ) as robots_group:
            robots_note = gr.Markdown(robots_note_markdown(saved_robots))
            with gr.Row():
                robots_asr = gr.Dropdown(
                    choices=robot_choices["asr"],
                    value=saved_robots["asr"],
                    label="Robot · ASR (MY)",
                    allow_custom_value=True,
                )
                robots_translator_in = gr.Dropdown(
                    choices=robot_choices["translator"],
                    value=saved_robots["translator_in"],
                    label="Robot · Translator MY→EN (LLM ဆီဝင်)",
                    allow_custom_value=True,
                )
                robots_translator_out = gr.Dropdown(
                    choices=robot_choices["translator"],
                    value=saved_robots["translator_out"],
                    label="Robot · Translator EN→MY (LLM ထွက်)",
                    allow_custom_value=True,
                )
                robots_tts = gr.Dropdown(
                    choices=robot_choices["tts"],
                    value=saved_robots["tts"],
                    label="Robot · TTS (MY)",
                    allow_custom_value=True,
                )
            with gr.Row():
                robots_url = gr.Textbox(
                    value=saved_robots["url"],
                    label="Ollama URL",
                    placeholder="http://127.0.0.1:11434",
                )
                robots_model = gr.Dropdown(
                    choices=[(saved_robots["model"], saved_robots["model"])],
                    value=saved_robots["model"],
                    label="Ollama model (think=false)",
                    allow_custom_value=True,
                )
                robots_check_btn = gr.Button("🔄 စစ်ဆေး / မော်ဒယ်စာရင်း", size="sm")
            with gr.Row():
                robots_prompt = gr.Textbox(
                    value=saved_robots["prompt"],
                    label="System prompt — အခြေခံ ညွှန်ကြားချက် (Robot ကို ညွှန်ကြားချက် · Start တိုင်း LLM ဆီ ပါမယ်)",
                    lines=3,
                    max_lines=6,
                )
                robots_memory = gr.Slider(
                    minimum=0,
                    maximum=12,
                    value=int(saved_robots["memory"]),
                    step=1,
                    label="မှတ်မိမယ့် စကားအလှည့် (turns)",
                )
            robots_roleplay = gr.Textbox(
                value=saved_robots["roleplay"],
                label="🎭 Role-play — ဇာတ်ကောင် / အခြေအနေ (ကြိုရေးထားပြီး Start တိုင်း System prompt နောက်မှာ အလိုလို ပေါင်းထည့်မယ် · auto-save)",
                placeholder=ROBOTS_ROLEPLAY_PLACEHOLDER,
                lines=3,
                max_lines=8,
            )
            with gr.Row():
                robots_avatar = gr.Dropdown(
                    choices=initial_avatar_names,
                    value=initial_avatar_model or None,
                    label="🎭 Avatar model — 3D viewer မှာ ပြမယ့် VRM (`.cache/avatar/*.vrm`)",
                    allow_custom_value=False,
                )
                robots_avatar_refresh_btn = gr.Button("🔄 ဖိုင်စာရင်း ပြန်စစ်", size="sm")
            with gr.Row():
                robots_avatar_confirm = gr.Checkbox(
                    value=False,
                    label="🗑 ရွေးထားတဲ့ model ဖိုင်ကို အပြီးဖျက်မှာ သေချာပါတယ်",
                )
                robots_avatar_delete_btn = gr.Button("🗑 ရွေးထားတဲ့ model ဖျက်", size="sm")
            robots_avatar_note = gr.Markdown("")
            gr.Markdown(
                "🎭 **Avatar model:** `.cache/avatar/` ထဲက `.vrm` ဖိုင်တွေပါ — "
                "မရှိသေးရင် (repo အသစ်မှာ model မပါဘူး) browser ရဲ့ "
                "**⚙️ Settings → 🎭 Avatar model** ကနေ `.vrm` ဖိုင် upload "
                "လုပ်နိုင်တယ် (သို့ `.cache/avatar/` ထဲ ကိုယ်တိုင်ထည့်ပါ)။ "
                "ဒီမှာ ရွေးထားတာကို default အဖြစ် သိမ်းထားမယ်; "
                "viewer ထဲက ⚙️ Settings မှာလည်း ကိုယ်တိုင်ပြောင်းလို့ရတယ်။"
            )
        with gr.Row() as source_kind_row:
            source_kind = gr.Radio(
                choices=[
                    (f"System audio ({SYSTEM_AUDIO_LABEL})", "blackhole"),
                    ("Microphone", "mic"),
                ],
                value="blackhole",
                label="Source",
            )
        with gr.Row():
            mic_device = gr.Dropdown(
                choices=initial_mic_choices,
                value=initial_mic,
                label="Microphone input",
                visible=False,
                allow_custom_value=False,
            )
            mic_refresh = gr.Button("🔄 Refresh mic list", visible=False)
        audio_mode = gr.CheckboxGroup(
            choices=AUDIO_OUTPUT_CHOICES,
            value=list(initial_modes),
            label="Audio output",
        )
        with gr.Row():
            speaker_device = gr.Dropdown(
                choices=initial_speaker_choices,
                value=initial_speaker,
                label="Speaker / Output device",
                visible="speakers" in initial_modes,
                allow_custom_value=False,
            )
            speaker_refresh = gr.Button(
                "🔄 Refresh output devices", visible="speakers" in initial_modes
            )
        with gr.Row():
            virtual_device = gr.Dropdown(
                choices=initial_virtual_choices,
                value=initial_virtual,
                label="Virtual mic device (BlackHole)",
                visible="virtual" in initial_modes,
                allow_custom_value=False,
            )
            virtual_refresh = gr.Button(
                "🔄 Refresh virtual devices", visible="virtual" in initial_modes
            )
        with gr.Row():
            toggle_btn = gr.Button("▶ Start", variant="primary")
            refresh_all_btn = gr.Button("🔄 Refresh device list (mic + output)")
        status_box = gr.Textbox(
            label="Status / အခြေအနေ", interactive=False, lines=1
        )
        with gr.Row(visible=True) as single_boxes_row:
            with gr.Column():
                top_label_md = gr.Markdown("**English**")
                english_box = gr.Textbox(
                    label="", show_label=False, interactive=False, lines=2
                )
            with gr.Column():
                bottom_label_md = gr.Markdown("**မြန်မာ**")
                burmese_box = gr.Textbox(
                    label="", show_label=False, interactive=False, lines=2
                )
        with gr.Group(visible=False) as both_boxes_row:
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**🔊 သူများပြောတာ — EN→MY · English (မူရင်း)**")
                    both_en_src_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
                with gr.Column():
                    gr.Markdown("**မြန်မာ (ဘာသာပြန်)**")
                    both_my_out_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**🎤 ကိုယ်ပြောတာ — MY→EN · မြန်မာ (မူရင်း)**")
                    both_my_src_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
                with gr.Column():
                    gr.Markdown("**English (ဘာသာပြန်)**")
                    both_en_out_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
        with gr.Group(visible=False) as robots_boxes_row:
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**🎤 ကိုယ်ပြောတာ (မြန်မာ)**")
                    robots_user_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
                with gr.Column():
                    gr.Markdown("**🤖 Robot — English**")
                    robots_en_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
                with gr.Column():
                    gr.Markdown("**🤖 Robot — မြန်မာ (အသံဖတ်မယ့်စာသား)**")
                    robots_my_box = gr.Textbox(
                        label="", show_label=False, interactive=False, lines=2
                    )
            robots_clear_btn = gr.Button("🧹 Robot မှတ်တမ်း ရှင်းရန်", size="sm")
        with gr.Accordion("Options / ရွေးချယ်စရာများ", open=True):
            with gr.Row():
                translate_off = gr.Checkbox(
                    label=TRANSLATE_OFF_LABELS["en2my"], value=False
                )
                show_window = gr.Checkbox(
                    label="Floating subtitle window", value=True
                )
                ptt_overlay = gr.Checkbox(
                    label="🎤 Push-to-talk overlay (MY→EN / Customize / 🤖 Robots — ဖိထားမှ ဖမ်း)",
                    value=bool(saved_ui["ptt"]),
                )
                write_talk = gr.Checkbox(
                    label="⌨️ Write-to-talk window (MY→EN / Customize / 🤖 Robots — စာသားရိုက်ပြီး ပို့)",
                    value=bool(saved_ui["write"]),
                )
                advanced_diag = gr.Checkbox(
                    label="Advanced diagnostics / အဆင့်မြင့် တိုင်းတာချက် (ဖွင့်မှ ပြမယ်)",
                    value=False,
                )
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
        diagnostics = gr.Textbox(
            label="Diagnostics / အခြေအနေ တိုင်းတာချက်",
            value=metrics.format_text(),
            interactive=False,
            lines=4,
        )
        advanced_box = gr.Textbox(
            label="Advanced diagnostics / အဆင့်မြင့် တိုင်းတာချက်",
            value=metrics.format_advanced_text(),
            interactive=False,
            lines=4,
            visible=False,
        )
        with gr.Accordion("📚 Models & Credits — ကိုးကားချက်များ", open=True):
            gr.Markdown(MODELS_CREDIT_MD)
        inputs = [
            direction,
            source_kind,
            mic_device,
            audio_mode,
            speaker_device,
            virtual_device,
            translate_off,
            show_window,
            speed,
            asr_model,
            translator_model,
            tts_model,
            source_lang,
            target_lang,
            both_en_translator,
            both_en_tts,
            both_my_asr,
            both_my_translator,
            both_my_tts,
            both_en_asr,
            ptt_overlay,
            write_talk,
            robots_asr,
            robots_translator_in,
            robots_translator_out,
            robots_tts,
            robots_url,
            robots_model,
            robots_prompt,
            robots_roleplay,
            robots_memory,
        ]
        outputs = [
            status_box,
            english_box,
            burmese_box,
            history,
            web_link,
            toggle_btn,
            top_label_md,
            bottom_label_md,
            both_en_src_box,
            both_my_out_box,
            both_my_src_box,
            both_en_out_box,
            robots_user_box,
            robots_en_box,
            robots_my_box,
            diagnostics,
            advanced_box,
        ]
        direction.change(
            on_direction_change,
            inputs=[
                direction,
                audio_mode,
                speaker_device,
                asr_model,
                translator_model,
                tts_model,
                source_lang,
                target_lang,
                source_kind,
                virtual_device,
            ],
            outputs=[
                mode_note,
                translate_off,
                speaker_device,
                speaker_refresh,
                virtual_device,
                virtual_refresh,
                custom_group,
                asr_model,
                translator_model,
                tts_model,
                custom_note,
                both_group,
                both_note,
                source_kind_row,
                audio_mode,
                mic_device,
                mic_refresh,
                single_boxes_row,
                both_boxes_row,
                robots_group,
                robots_note,
                robots_boxes_row,
                show_window,
            ],
        )
        source_lang.change(
            on_language_change,
            inputs=[source_lang, target_lang, asr_model, translator_model, tts_model],
            outputs=[asr_model, translator_model, tts_model, custom_note],
        )
        target_lang.change(
            on_language_change,
            inputs=[source_lang, target_lang, asr_model, translator_model, tts_model],
            outputs=[asr_model, translator_model, tts_model, custom_note],
        )
        asr_model.change(
            on_asr_model_change,
            inputs=[asr_model, source_lang, target_lang, translator_model, tts_model],
            outputs=[custom_note],
        )
        translator_model.change(
            on_translator_model_change,
            inputs=[translator_model, tts_model, source_lang, target_lang, asr_model],
            outputs=[tts_model, custom_note],
        )
        tts_model.change(
            on_tts_model_change,
            inputs=[tts_model, source_lang, target_lang, asr_model, translator_model],
            outputs=[custom_note],
        )
        both_model_inputs = [
            both_en_asr,
            both_en_translator,
            both_en_tts,
            both_my_asr,
            both_my_translator,
            both_my_tts,
        ]
        for both_picker in both_model_inputs:
            both_picker.change(
                on_both_model_change,
                inputs=both_model_inputs,
                outputs=[both_note],
            )
        robot_pickers = [
            robots_asr,
            robots_translator_in,
            robots_translator_out,
            robots_tts,
            robots_url,
            robots_model,
            robots_prompt,
            robots_roleplay,
            robots_memory,
        ]
        robots_avatar.change(
            on_avatar_model_change,
            inputs=[robots_avatar],
            outputs=None,
        )
        robots_avatar_refresh_btn.click(
            on_refresh_avatar_models,
            inputs=[robots_avatar],
            outputs=[robots_avatar],
        )
        robots_avatar_delete_btn.click(
            on_delete_avatar_model,
            inputs=[robots_avatar, robots_avatar_confirm],
            outputs=[robots_avatar, robots_avatar_confirm, robots_avatar_note],
        )
        for robot_picker in robot_pickers:
            robot_picker.change(
                on_robots_change,
                inputs=robot_pickers,
                outputs=[robots_note],
            )
        for robot_text in (robots_prompt, robots_roleplay):
            # Save when leaving the field too (covers browsers where .change
            # only fires on blur) — same handler, same auto-save.
            robot_text.blur(
                on_robots_change,
                inputs=robot_pickers,
                outputs=[robots_note],
            )
        robots_check_btn.click(
            on_robots_check,
            inputs=[robots_url, robots_model],
            outputs=[robots_model, robots_note],
        )
        robots_clear_btn.click(on_clear_robot, inputs=None, outputs=outputs)
        for routing_picker in (mic_device, speaker_device, virtual_device):
            routing_picker.change(
                on_both_routing_change,
                inputs=[direction, mic_device, speaker_device, virtual_device],
                outputs=None,
            )
        source_kind.change(
            on_source_change,
            inputs=[source_kind, mic_device, direction, speaker_device, audio_mode, asr_model, virtual_device],
            outputs=[mic_device, mic_refresh, speaker_device, speaker_refresh, virtual_device, virtual_refresh],
        )
        mic_refresh.click(on_refresh_devices, inputs=mic_device, outputs=mic_device)
        audio_mode.change(
            on_audio_mode_change,
            inputs=[audio_mode, direction, speaker_device, source_kind, asr_model, virtual_device],
            outputs=[speaker_device, speaker_refresh, virtual_device, virtual_refresh],
        )
        speaker_device.change(
            on_speaker_device_change,
            inputs=[audio_mode, speaker_device, virtual_device],
            outputs=None,
        )
        virtual_device.change(
            on_virtual_device_change,
            inputs=[audio_mode, speaker_device, virtual_device],
            outputs=None,
        )
        speaker_refresh.click(
            on_refresh_speakers,
            inputs=[direction, speaker_device, source_kind, asr_model],
            outputs=speaker_device,
        )
        virtual_refresh.click(
            on_refresh_virtual,
            inputs=[direction, virtual_device, source_kind, asr_model],
            outputs=virtual_device,
        )
        refresh_all_btn.click(
            on_refresh_all,
            inputs=[mic_device, speaker_device, direction, source_kind, asr_model, virtual_device],
            outputs=[mic_device, speaker_device, virtual_device],
        )
        demo.load(
            on_load_custom,
            inputs=None,
            outputs=[
                source_lang,
                target_lang,
                asr_model,
                translator_model,
                tts_model,
                custom_note,
            ],
        )
        demo.load(
            on_load_both,
            inputs=None,
            outputs=[
                both_en_asr,
                both_en_translator,
                both_en_tts,
                both_my_asr,
                both_my_translator,
                both_my_tts,
                both_note,
            ],
        )
        demo.load(
            on_load_robots,
            inputs=None,
            outputs=[
                robots_asr,
                robots_translator_in,
                robots_translator_out,
                robots_tts,
                robots_url,
                robots_model,
                robots_prompt,
                robots_roleplay,
                robots_memory,
                robots_note,
                robots_avatar,
            ],
        )
        demo.load(
            on_load_output,
            inputs=[source_kind, direction, asr_model],
            outputs=[
                audio_mode,
                speaker_device,
                speaker_refresh,
                virtual_device,
                virtual_refresh,
            ],
        )
        toggle_btn.click(on_toggle, inputs=inputs, outputs=outputs)
        help_btn.click(
            on_help_toggle,
            inputs=[help_open],
            outputs=[help_open, help_group, help_btn],
        )
        advanced_diag.change(
            on_advanced_toggle, inputs=[advanced_diag], outputs=[advanced_box]
        )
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
