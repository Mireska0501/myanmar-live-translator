"""Gradio web UI for live English -> Burmese subtitles.

Run with:  ./run.sh --gui   (opens http://127.0.0.1:7860/)
The pipeline runs in a background thread; the page polls its state with gr.Timer.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import threading
from collections import deque
from pathlib import Path
from typing import Any

from .asr import Transcriber
from .capture import (
    VIRTUAL_OUTPUT_KEYWORDS,
    SoundDeviceSource,
    find_system_audio_input,
    find_virtual_output,
    list_devices,
    reload_devices,
)
from .cli import run as run_pipeline
from .translator import Translator
from .tts import HowardSpeaker, LocalSpeakerSink, local_output_device
from .ui import SubtitleWindow, SubtitleWindowError
from .vad import UtteranceChunker
from .web import StreamHub, StreamTTSWorker, start_server

PROJECT_ROOT = Path(__file__).resolve().parents[3]
# Last "Customize Models" selection, remembered across page reloads / restarts.
CUSTOM_MODELS_PATH = PROJECT_ROOT / ".cache/custom_models.json"
# Last "Audio output" checkbox + device selection, remembered across reloads.
OUTPUT_SETTINGS_PATH = PROJECT_ROOT / ".cache/output_settings.json"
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
    ("🎙 Virtual mic (BlackHole) — TTS ကို sound device / mic အဖြစ် သုံး", "virtual"),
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
    ("freococo/myanmar_asr — မြန်မာ (အမြန်, CPU)", "frecoco"),
    ("Raj-0.6B — မြန်မာ + English (streaming, MLX)", "raj"),
]
ASR_MODEL_IDS = frozenset(value for _, value in ASR_MODEL_CHOICES)
MY_ASR_IDS = frozenset({"frecoco", "raj"})
# Input languages each ASR model can handle.
ASR_MODEL_LANGS: dict[str, frozenset[str]] = {
    "qwen3": frozenset(code for code, info in LANGUAGES.items() if info["qwen"]),
    "frecoco": frozenset({"my"}),
    "raj": frozenset({"my", "en"}),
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
TRANSLATOR_MODEL_IDS = frozenset(value for _, value in TRANSLATOR_MODEL_CHOICES)
TTS_MODEL_IDS = frozenset(value for _, value in TTS_MODEL_CHOICES)

_MODEL_SHORT_NAMES = {
    "qwen3": "Qwen3-ASR-0.6B",
    "frecoco": "freococo/myanmar_asr",
    "raj": "Raj-0.6B (streaming)",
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
        return "qwen3"
    if source in ASR_MODEL_LANGS["raj"]:
        return "raj"
    return "frecoco"


def default_tts_for(target: str | None) -> str:
    voice = LANGUAGES.get(str(target or "").strip().lower(), {}).get("tts")
    return str(voice) if voice else "off"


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
    voice = LANGUAGES.get(target, {}).get("tts")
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
            }

    def set_status(self, status: str) -> None:
        with self.lock:
            self.status = status

    def add_line(self, line: str) -> None:
        with self.lock:
            self.lines.append(line)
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
        with self.lock:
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
        if custom:
            models = resolve_custom_models(models)
            translate = models["translator"] != "off"
            english_only = not translate
        effective = effective_direction(direction, models.get("asr"))
        if custom:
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
        self.set_status("စတင်နေတယ် …")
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
        audio_modes: Any,
        speaker_device: int | None,
        english_only: bool,
        show_window: bool,
        speed: float,
        direction: str = "en2my",
        translate: bool = True,
        models: dict[str, Any] | None = None,
        virtual_device: int | None = None,
    ) -> None:
        modes = normalize_audio_modes(audio_modes)
        models = dict(models or {})
        custom = direction == "custom"
        if custom:
            models = resolve_custom_models(models)
            translate = models["translator"] != "off"
            english_only = not translate
        if effective_direction(direction, models.get("asr")) == "my2en":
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
            tts_choice = str(models.get("tts") or "howard")
            speak_source = False
            source_code, target_code = "EN", "MY"
            source_info = LANGUAGES["en"]
            target_info = LANGUAGES["my"]
        if tts_choice == "off":
            modes = []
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
                        "BlackHole input device မတွေ့ပါ — BlackHole 2ch install လုပ်ပြီး "
                        "Multi-Output Device ချိန်ထားရမယ်"
                    )
                system_input = device
                source = SoundDeviceSource(device=device)
                source_label = "System audio (BlackHole)"
                self.set_status("မော်ဒယ် တင်နေတယ် …")

            chunker = UtteranceChunker()
            transcriber = Transcriber(language=str(source_info["qwen"] or "English"))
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
                    window = SubtitleWindow()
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
                source_code=source_code,
                target_code=target_code,
                speak_source=speak_source,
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
    ) -> None:
        """Myanmar speech (mic or system audio) -> ASR (MY) -> translator -> Kokoro -> checked outputs."""
        from .kokoro import KokoroSpeaker
        from .my_asr import make_my_asr
        from .my_pipeline import run_my_to_en
        from .my_translator import make_my_translator

        modes = normalize_audio_modes(audio_modes)
        models = dict(models or {})
        custom = bool(models.get("source") and models.get("target"))
        if custom:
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
            tts_choice = models.get("tts", "kokoro")
            source_code, target_code = "MY", "EN"
            speak_source = False
        if tts_choice == "off":
            modes = []

        asr: Any | None = None
        translator: Any | None = None
        tts: Any | None = None
        window: Any | None = None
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
                        "BlackHole input device မတွေ့ပါ — BlackHole 2ch install လုပ်ပါ"
                    )
                source = SoundDeviceSource(device=input_device)
                source_label = "System audio (BlackHole)"

            audio_labels: list[str] = []
            sinks: list[Any] = []
            if "stream" in modes:
                hub = StreamHub(mode="my2en")
                server = start_server(
                    hub,
                    host="0.0.0.0",
                    port=STREAM_PORT,
                    speed=speed,
                    mode="my2en",
                )
                with self.lock:
                    self.web_url = f"http://{lan_ip()}:{STREAM_PORT}/"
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
            if translate and not speak_source and not self.stop_event.is_set():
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
                        primary="en" if (translate and target_lang == "en") else "my"
                    )
                    window.start()
                except SubtitleWindowError:
                    window = None
            if not self.stop_event.is_set():
                suffix = f" · 🔊 {' + '.join(audio_labels)}" if audio_labels else ""
                arrow = (
                    f" → {language_label(target_lang)}" if translate and not speak_source else ""
                )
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
                emit=self.add_line,
                should_stop=self.stop_event.is_set,
                on_partial=on_partial,
                window=window,
                hub=hub,
                translate=translate,
                source_code=source_code,
                target_code=target_code,
                speak_source=speak_source,
            )
        except Exception as exc:  # surfaced in the UI status box
            with self.lock:
                self.error = str(exc)
            self.set_status(f"error: {exc}")
        finally:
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
        "5. **မြန်မာစာသားပဲ ပြ** ခြစ်ရင် English မပြန်ဘူး၊ မပြောဘူး (transcript ပဲ)။ Models: ASR (MY) freococo/myanmar_asr (default; `MY_ASR=raj` → Raj MLX) → VoxNexus-MT (my→en) → Kokoro am_liam။"
    ),
    "custom": (
        "### 🧩 Customize Models\n"
        "**Input language** (အသံ/မူရင်း) နဲ့ **Output language** (ထွက်လာမယ့် စာသား/အသံ) ကို အရင်ရွေးပါ — "
        "ပြီးရင် အဲ့ဒီဘာသာစကားတွေကို လုပ်နိုင်တဲ့ ASR · Translator · TTS တွေကို ရွေးပါ။ "
        "**ဘာသာစကားတူရွေးရင်** (ဥပမာ English → English / မြန်မာ → မြန်မာ) Translator မလိုဘဲ TTS က မူရင်းစာသားကို ဖတ်မယ်။ "
        "ASR = Input language ကို လုပ်နိုင်တာ (Qwen3 = ဘာသာစကား ၃၀ · freococo = မြန်မာ · Raj = မြန်မာ + English); "
        "Translator = Input → Output pair ကို လုပ်နိုင်တာ (VoxNexus = ဘာသာစကား ၃၃ မျိုး · MyanmarTranslator = EN ↔ MY သာ · MyTranslation-300M = EN ↔ MY သာ, MPS); "
        "TTS — Howard = မြန်မာအသံ, Kokoro am_liam = English အသံ, Nara Mini v1 shoon = မြန်မာ + English အသံ (local ONNX, CPU) (ဘာသာစကားနဲ့ မကိုက်ရင် သတိပေးချက် ပြမယ်)။ "
        "Translator = Off ရွေးရင် ဘာသာမပြန်ဘဲ စာသားပဲ ပြမယ် (အသံမထုတ်)။"
    ),
}

TRANSLATE_OFF_LABELS = {
    "en2my": "English only (မြန်မာ မပြန်)",
    "my2en": "မြန်မာစာသားပဲ ပြ (English မပြန် / မပြောနဲ့)",
}


SETUP_GUIDE = """
### Setup (တစ်ခါပဲ လုပ်ရမယ်)
1. **BlackHole 2ch** install လုပ်ပါ (system audio loopback)။
2. **Audio MIDI Setup** → `+` → **Create Multi-Output Device** → `MacBook Air Speakers` + `BlackHole 2ch` ကို အမှန်ခြစ်ပါ။
3. System Settings → Sound → Output ကို အဲဒီ **Multi-Output Device** ရွေးပါ။
4. Terminal (ဒါမှမဟုတ် ဒီ app ကို run နေတဲ့ app) ကို **Microphone permission** ပေးပါ။
5. Chrome (သို့) စက်ထဲက မည်သည့် player မဆို English video/audio ဖွင့်ပြီး **Start** နှိပ်ပါ — မြန်မာစာသားက floating window နဲ့ ဒီ page မှာ ပေါ်လာမယ်။
6. **Audio output (checkbox — လိုချင်သလောက် ရွေး)** — EN→MY / Customize / MY→EN အားလုံးမှာ **Browser Stream**, **Speakers / Device**, **🎙 Virtual mic (BlackHole)** ကို လိုချင်တာ အားလုံး အမှန်ခြစ်နိုင်တယ် (ဘာမှ မခြစ်ရင် စာသားပဲ၊ အသံမထုတ်)။ Virtual mic ခြစ်ရင် BlackHole device ရွေးလို့ရတယ် (TTS အသံကို OmeTV/OBS/Zoom စတဲ့ app ရဲ့ mic အဖြစ် သုံး)။ System audio source အတွက် input (BlackHole 2ch) နဲ့ output က မတူတဲ့ device ဖြစ်ရမယ် — **BlackHole 16ch** ထပ်တင်ပါ (`brew install --cask blackhole-16ch`)။ ရွေးထားတဲ့ checkbox နဲ့ device တွေကို `.cache/output_settings.json` မှာ သိမ်းထားလို့ page ပြန် reload / app ပြန် restart လုပ်လည်း အတိုင်း ပြန်ပေါ်တယ်။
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
    ) -> tuple[Any, ...]:
        if session.running():
            session.stop()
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
        if source_kind != "mic":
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
        effective = effective_direction(direction, asr_choice)
        modes = normalize_audio_modes(audio_modes)
        show_speaker = "speakers" in modes
        show_virtual = "virtual" in modes
        choices, value = _merge_speaker(
            effective, current_speaker, refresh=can_refresh()
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            current_virtual,
            refresh=can_refresh(),
            exclude=speaker_exclude(effective, source_kind),
            virtual_only=True,
        )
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
        else:
            asr_update = translator_update = tts_update = gr.update()
            note = ""
        return (
            gr.update(value=MODE_NOTES.get(direction, MODE_NOTES["en2my"]), visible=True),
            gr.update(
                label=TRANSLATE_OFF_LABELS.get(direction, TRANSLATE_OFF_LABELS["en2my"]),
                value=False,
                visible=not custom,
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
            mic_update = gr.update(visible=False)
            mic_refresh = gr.update(visible=False)
        modes = normalize_audio_modes(audio_modes)
        show_speaker = "speakers" in modes
        show_virtual = "virtual" in modes
        effective = effective_direction(direction, asr_choice)
        choices, value = _merge_speaker(
            effective, current_speaker, refresh=can_refresh()
        )
        vchoices, vvalue = _merge_speaker(
            effective,
            current_virtual,
            refresh=can_refresh(),
            exclude=speaker_exclude(effective, kind),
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
                exclude=speaker_exclude(effective, source_kind),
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
            exclude=speaker_exclude(effective, source_kind),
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
            exclude=speaker_exclude(effective, source_kind),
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
            exclude=speaker_exclude(effective, source_kind),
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

    with gr.Blocks(title="Live Subtitle — English ⇄ မြန်မာ") as demo:
        gr.Markdown(
            "# Live Subtitle — English ⇄ မြန်မာ\n"
            "**EN → MY**: Chrome/player ရဲ့ English အသံကို မြန်မာစာသားနဲ့ Howard အသံအဖြစ် ပြမယ်။  \n"
            "**MY → EN**: မြန်မာစကား (mic / system audio) ကို English စာသားနဲ့ English အသံအဖြစ် ပြမယ်။  \n"
            "**🧩 Customize Models**: Input/Output ဘာသာစကား + ASR · Translator · TTS ကို ကိုယ်တိုင် ရွေးပြီး စမ်းလို့ရတယ်။"
        )
        direction = gr.Radio(
            choices=[
                ("English → မြန်မာ (ဗီဒီယို/အသံ နားထောင်ရန်)", "en2my"),
                ("မြန်မာ → English (မြန်မာစကား → English စာသား + အသံ)", "my2en"),
                ("🧩 Customize Models — ASR · Translator · TTS ကိုယ်တိုင်ရွေး", "custom"),
            ],
            value="en2my",
            label="Direction / ဘာသာပြန်ဦးတည်ချက်",
        )
        mode_note = gr.Markdown(MODE_NOTES["en2my"])
        with gr.Accordion(
            "🧩 Customize Models — Language · ASR · Translator · TTS", open=True, visible=False
        ) as custom_group:
            with gr.Row():
                source_lang = gr.Dropdown(
                    choices=[(LANGUAGES[c]["label"], c) for c in INPUT_LANGUAGES],
                    value=saved_models["source"],
                    label="Input language — အသံ/မူရင်း ဘာသာစကား",
                    info="အသံက ဘယ်ဘာသာစကားလဲ — အဲ့ဒါကို လုပ်နိုင်တဲ့ ASR တွေပဲ အောက်မှာ ပေါ်မယ်",
                    allow_custom_value=True,
                )
                target_lang = gr.Dropdown(
                    choices=[(LANGUAGES[c]["label"], c) for c in OUTPUT_LANGUAGES],
                    value=saved_models["target"],
                    label="Output language — ထွက်လာမယ့် ဘာသာစကား",
                    info="ဘာသာပြန်/အသံထွက်မယ့် ဘာသာစကား — Translator နဲ့ TTS choices အလိုက်ပြောင်းမယ်",
                    allow_custom_value=True,
                )
            with gr.Row():
                asr_model = gr.Dropdown(
                    choices=saved_custom["asr_choices"],
                    value=saved_custom["asr_value"],
                    label="ASR — အသံ → စာသား",
                    info="Input language ကို လုပ်နိုင်တဲ့ ASR တွေပဲ ပြမယ် · Qwen3 = ဘာသာစကား ၃၀ · freococo = မြန်မာ · Raj = မြန်မာ + English",
                    allow_custom_value=True,
                )
                translator_model = gr.Dropdown(
                    choices=saved_custom["translator_choices"],
                    value=saved_custom["translator_value"],
                    label="Translator — ဘာသာပြန် (Input → Output)",
                    info="VoxNexus = ဘာသာစကား ၃၃ မျိုး · MyanmarTranslator / MyTranslation-300M = EN ↔ MY သာ · ဘာသာတူရင် မလိုပါ",
                    allow_custom_value=True,
                )
                tts_model = gr.Dropdown(
                    choices=saved_custom["tts_choices"],
                    value=saved_custom["tts_value"],
                    interactive=bool(saved_custom["tts_interactive"]),
                    label="TTS — အသံ",
                    info="Howard = မြန်မာအသံ · Kokoro am_liam = English အသံ · Nara Mini v1 shoon = မြန်မာ + English အသံ · Off = အသံမထုတ်",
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
        audio_mode = gr.CheckboxGroup(
            choices=AUDIO_OUTPUT_CHOICES,
            value=list(initial_modes),
            label="Audio output / အသံထွက်ပေါက် (လိုချင်တာ အားလုံး အမှန်ခြစ်ပါ)",
            info="TTS အသံ ထွက်စေချင်တာ အားလုံး အမှန်ခြစ်ပါ — Browser Stream (LAN page), Speakers / Device (Mac speaker, AirPods), 🎙 Virtual mic (BlackHole — OmeTV/OBS စတဲ့ app ရဲ့ mic အဖြစ်)။ ဘာမှ မခြစ်ရင် စာသားပဲ (အသံမထုတ်)။ ရွေးထားတာကို သိမ်းထားမယ်။",
        )
        with gr.Row():
            speaker_device = gr.Dropdown(
                choices=initial_speaker_choices,
                value=initial_speaker,
                label="Speaker / Output device — အသံထွက်မည့်နေရာ",
                info="Speakers / Device mode: Auto = MacBook Air Speakers · AirPods စသည်",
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
                label="Virtual mic device (BlackHole) — mic အဖြစ် သုံးမည့် device",
                info="🎙 Virtual mic mode: BlackHole 16ch / 2ch ရွေး (OmeTV/OBS ရဲ့ Microphone ကို ဒီ device ရွေးပါ) · System audio source အတွက် input မဟုတ်တဲ့ device ပဲ ပြမယ်",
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
        with gr.Row():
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
        with gr.Accordion("Options / ရွေးချယ်စရာများ", open=True):
            with gr.Row():
                translate_off = gr.Checkbox(
                    label=TRANSLATE_OFF_LABELS["en2my"], value=False
                )
                show_window = gr.Checkbox(
                    label="Floating subtitle window", value=True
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
        with gr.Accordion("Setup guide / ပြင်ဆင်နည်း", open=False):
            gr.Markdown(SETUP_GUIDE)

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
