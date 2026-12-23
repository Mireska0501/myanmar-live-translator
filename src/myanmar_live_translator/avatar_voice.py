"""Generate the short reaction voice clips for the 3D avatar viewer.

The viewer's poke reactions (head / face / body) show a short Burmese line in
a speech bubble; when a matching clip exists in ``.cache/avatar/voice`` it is
also played in the browser (with lip-sync).  Clips are generated locally with
the project's own Burmese TTS so nothing is bundled with the repo.

Usage::

    PYTHONPATH=src python -m myanmar_live_translator.avatar_voice --tts nara
    PYTHONPATH=src python -m myanmar_live_translator.avatar_voice --tts howard --force
"""

from __future__ import annotations

import argparse
import wave
from pathlib import Path

from . import avatar


def _write_wav(path: Path, pcm: bytes, rate: int) -> None:
    """Write 16-bit mono PCM as WAV atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with wave.open(str(tmp), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(int(rate))
        out.writeframes(pcm)
    tmp.replace(path)


def _synth_nara(text: str) -> tuple[bytes, int]:
    import numpy as np

    from .nara import NaraSpeaker

    audio, rate = NaraSpeaker().load().synthesize(text)
    samples = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    pcm = (samples * 32767).astype("<i2")
    return pcm.tobytes(), int(rate)


def _synth_howard(text: str) -> tuple[bytes, int]:
    from .tts import HowardSpeaker

    pcm, rate = HowardSpeaker().synthesize(text)
    return pcm, int(rate)


def generate_voice_pack(
    tts: str = "nara", force: bool = False, log=print
) -> list[Path]:
    """Synthesize every reaction line that is missing (or all with ``force``)."""
    engine = str(tts or "nara").strip().lower()
    if engine not in {"nara", "howard"}:
        raise ValueError("tts must be 'nara' or 'howard'")
    synth = _synth_nara if engine == "nara" else _synth_howard
    directory = avatar.avatar_voice_dir()
    written: list[Path] = []
    for kind, lines in avatar.AVATAR_REACTION_LINES.items():
        for line in lines:
            target = directory / avatar.voice_clip_name(line["id"])
            if target.is_file() and not force:
                log(f"skip {target.name} (exists)")
                continue
            log(f"synth {kind}/{line['id']}: {line['text']}")
            pcm, rate = synth(line["text"])
            if not pcm:
                log(f"  ⚠️ empty audio for {line['id']}")
                continue
            _write_wav(target, pcm, rate)
            written.append(target)
            log(f"  wrote {target} ({target.stat().st_size} bytes)")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate reaction voice clips for the 3D avatar viewer."
    )
    parser.add_argument(
        "--tts",
        default="nara",
        choices=["nara", "howard"],
        help="which Burmese TTS to use (default: nara)",
    )
    parser.add_argument(
        "--force", action="store_true", help="re-synthesize clips that already exist"
    )
    args = parser.parse_args(argv)
    written = generate_voice_pack(args.tts, force=args.force)
    print(f"done: {len(written)} clip(s) -> {avatar.avatar_voice_dir()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
