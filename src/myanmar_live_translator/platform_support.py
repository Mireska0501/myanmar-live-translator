"""Windows (and Linux) port: platform detection and portable defaults.

The upstream app was written for macOS (Apple Silicon).  The MLX models
(Qwen3-ASR, Raj, Howard, Kokoro) and the BlackHole virtual-audio driver only
exist there.  Everything in this module is import-time safe on every
platform: callers ask it which backend to use instead of importing MLX
unconditionally.

Windows model map (see WINDOWS.md for the full setup):
- EN ASR: Whisper tiny (PyTorch CPU) instead of Qwen3-ASR (MLX).
- MY ASR: freococo (PyTorch CPU, default) or Nara SAR (ONNX CPU); Raj is
  MLX-only and raises a clear error off macOS.
- Translator: VoxNexus GGUF CLI (built from source with CMake/MSVC) or the
  PyTorch MyanmarTranslator / MyTranslation models (CPU).
- TTS: Nara Mini v1 (ONNX CPU) for both languages; Howard and Kokoro are
  MLX-only and raise a clear error off macOS.
- System audio: VB-Audio Cable (``CABLE Output`` input) or Stereo Mix
  instead of BlackHole; virtual mic output is the matching VB-Cable device.
- Overlay windows: Tkinter (this package) instead of the Swift helpers.
"""

from __future__ import annotations

import sys

IS_WINDOWS: bool = sys.platform == "win32"
IS_MAC: bool = sys.platform == "darwin"
IS_LINUX: bool = sys.platform.startswith("linux")

#: True only where Apple's MLX stack can run (Apple Silicon macOS).
MLX_AVAILABLE: bool = IS_MAC


def default_en_asr_id() -> str:
    """ASR model id for non-Burmese input on this platform.

    ``"qwen3"`` (MLX) on macOS, ``"whisper"`` (PyTorch CPU) elsewhere.
    """

    return "qwen3" if IS_MAC else "whisper"


def default_tts_for_target(target: str | None) -> str:
    """TTS voice for the output language on this platform.

    On Windows/Linux the only TTS that runs everywhere is Nara Mini v1
    (ONNX CPU, Burmese + English).  On macOS the original defaults apply:
    Howard for Burmese, Kokoro for English.
    """

    target = str(target or "").strip().lower()
    if target not in ("my", "en"):
        return "off"
    if IS_MAC:
        return "howard" if target == "my" else "kokoro"
    return "nara"


def system_audio_help() -> str:
    """One-line install hint for the system-audio (loopback) input device."""

    if IS_MAC:
        return "Install BlackHole 2ch: brew install --cask blackhole-2ch"
    if IS_WINDOWS:
        return (
            "Install VB-Audio Cable (vb-audio.com/Cable) and set Windows "
            "sound output to CABLE Input, or enable Stereo Mix; then pick "
            "the matching CABLE Output / Stereo Mix input."
        )
    return "Use a loopback input (e.g. PulseAudio monitor source)."


#: Short label for the system-audio source in the GUI / status lines.
SYSTEM_AUDIO_LABEL: str = (
    "BlackHole" if IS_MAC else ("VB-Cable / Stereo Mix" if IS_WINDOWS else "Loopback")
)


def virtual_mic_help() -> str:
    """One-line install hint for a second virtual device (virtual mic out)."""

    if IS_MAC:
        return "Install another one, e.g. `brew install --cask blackhole-16ch`."
    if IS_WINDOWS:
        return (
            "Install a second VB-Audio Cable (Cable A+B) or use a second "
            "virtual device, and pass --virtual-device."
        )
    return "Install a second virtual audio device."
