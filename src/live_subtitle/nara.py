"""Burmese + English text-to-speech with Nara Mini v1 (voice ``shoon``).

Nara Mini v1 (YeeNyunn/nara-mini-v1, Apache-2.0) is a Kokoro-based TTS
adapted for Burmese and English.  The released ONNX voice
(``onnx/shoon/encoder.onnx`` + ``decoder.onnx`` + ``voice.json``) runs on the
CPU with ``onnxruntime``; the text frontend (Burmese G2P + number
verbalization + English espeak phonemization) ships inside the model folder
under ``frontend/``.  Output is 24 kHz mono float32 audio.
"""

from __future__ import annotations

import gc
import importlib
import importlib.util
import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/nara-mini-v1"
DEFAULT_VOICE = "shoon"
SAMPLE_RATE = 24_000
_PIECE_SILENCE = np.zeros(4800, dtype=np.float32)  # 0.2 s between pieces

_FRONTEND_PKG = "_nara_frontend"
_frontend_cache: dict[str, dict[str, Any]] = {}


def model_path() -> Path:
    return Path(os.environ.get("NARA_MODEL", str(DEFAULT_MODEL)))


def voice_name() -> str:
    return os.environ.get("NARA_VOICE", DEFAULT_VOICE)


def split_units(text: str, limit: int = 200) -> list[str]:
    """Split text into sentence/clause units short enough for one pass."""
    units: list[str] = []
    for sentence in re.split(r"(?<=[။!?…\n])\s*", text or ""):
        for clause in re.split(r"(?<=၊)\s*", sentence):
            while len(clause) > limit:
                cut = clause.rfind(" ", 0, limit)
                if cut <= 0:
                    cut = limit
                units.append(clause[:cut])
                clause = clause[cut:].strip()
            if clause.strip():
                units.append(clause.strip())
    return units


def split_speech(text: str, limit: int = 200) -> list[str]:
    """Split text into passages the model can synthesize in one pass."""
    pieces: list[str] = []
    current = ""
    for unit in split_units(text, limit=limit):
        if current and len(current) + 1 + len(unit) > limit:
            pieces.append(current)
            current = unit
        else:
            current = f"{current} {unit}".strip()
    if current:
        pieces.append(current)
    return pieces


def _load_frontend(base: Path) -> dict[str, Any]:
    """Import the model's own ``frontend`` package (Burmese G2P etc.)."""
    key = str(base)
    if key in _frontend_cache:
        return _frontend_cache[key]
    pkg_dir = base / "frontend"
    init = pkg_dir / "__init__.py"
    if not init.exists():
        raise FileNotFoundError(
            f"Nara frontend not found in {base} (need frontend/ from the model repo)"
        )
    if _FRONTEND_PKG not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            _FRONTEND_PKG, init, submodule_search_locations=[str(pkg_dir)]
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load Nara frontend from {pkg_dir}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[_FRONTEND_PKG] = module
        spec.loader.exec_module(module)
    g2p_my = importlib.import_module(f"{_FRONTEND_PKG}.g2p_my")
    char_map = importlib.import_module(f"{_FRONTEND_PKG}.char_map")
    nara_names = importlib.import_module(f"{_FRONTEND_PKG}.nara_names")
    my_numbers = importlib.import_module(f"{_FRONTEND_PKG}.my_numbers")
    frontend = {
        "g2p": g2p_my.g2p,
        "lex": g2p_my.load_lexicon(),
        "mined": g2p_my.load_mined(),
        "syl_to_chars": char_map.syl_to_chars,
        "rhyme_split": char_map.RHYME_SPLIT,
        "prepare_names": nara_names.replace_names,
        "verbalize": my_numbers.verbalize,
    }
    _frontend_cache[key] = frontend
    return frontend


# --- English phonemization (mirrors frontend/english.py) -------------------
_LATIN = re.compile("[A-Za-z]")
_LATIN_RUN = re.compile("[A-Za-z][A-Za-z'\\-. ]*[A-Za-z]|[A-Za-z]")
_PHONEME_RE = re.compile("[A-Za-zæðθŋʒɐ-ʯᵻˈˌː]")
_en_g2p: Any | None = None


def _english_g2p() -> Any:
    global _en_g2p
    if _en_g2p is None:
        # The bundled espeak-ng library (espeakng-loader) is shared with Kokoro.
        from .kokoro import prepare_espeak

        prepare_espeak()
        from misaki import espeak

        _en_g2p = espeak.EspeakG2P(language="en-us")
    return _en_g2p


def english_to_tokens(text: str) -> str:
    """Replace Latin runs with espeak IPA (works with misaki 0.7 and 0.9)."""
    if not _LATIN.search(text):
        return text
    g2p = _english_g2p()
    out: list[str] = []
    last = 0
    for match in _LATIN_RUN.finditer(text):
        out.append(text[last : match.start()])
        result = g2p(match.group(0))
        phonemes = result[0] if isinstance(result, (tuple, list)) else result
        phonemes = str(phonemes).replace("̩", "")
        out.append(phonemes.strip())
        last = match.end()
    out.append(text[last:])
    return re.sub("  +", " ", "".join(out)).strip()


def phonemize(text: str, frontend: dict[str, Any]) -> str:
    """Turn mixed Burmese/English text into the model's phoneme tokens."""
    phon, _errors = frontend["g2p"](text, frontend["lex"], frontend["mined"])
    out: list[str] = []
    for tok in str(phon).split():
        try:
            if tok in (",", ".", "?", "!"):
                out.append(tok)
            elif "-" in tok or tok in frontend["rhyme_split"]:
                out.append(frontend["syl_to_chars"](tok) if "-" in tok else tok)
            elif _PHONEME_RE.search(tok):
                out.append(tok)
            elif re.match("^[^\\W\\d]", tok):
                out.append(frontend["syl_to_chars"](tok))
        except KeyError:
            continue
    return " ".join(out)


class NaraSpeaker:
    """Lazy-loaded Nara Mini v1 TTS producing float32 mono 24 kHz audio."""

    def __init__(
        self,
        model_dir: str | Path | None = None,
        voice: str = DEFAULT_VOICE,
        threads: int = 4,
        normalize_numbers: bool = True,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.voice = voice
        self.threads = max(1, int(threads))
        self.normalize_numbers = normalize_numbers
        self._encoder: Any | None = None
        self._decoder: Any | None = None
        self._metadata: dict[str, Any] | None = None
        self._frontend: dict[str, Any] | None = None
        self._lock = threading.Lock()

    @property
    def voice_dir(self) -> Path:
        return self.model_dir / "onnx" / self.voice

    def load(self) -> NaraSpeaker:
        if self._encoder is not None:
            return self
        import onnxruntime as ort

        voice_dir = self.voice_dir
        encoder_path = voice_dir / "encoder.onnx"
        decoder_path = voice_dir / "decoder.onnx"
        metadata_path = voice_dir / "voice.json"
        if not (encoder_path.exists() and decoder_path.exists() and metadata_path.exists()):
            raise FileNotFoundError(
                f"Nara voice '{self.voice}' not found in {voice_dir} "
                "(need encoder.onnx, decoder.onnx, voice.json)"
            )
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = self.threads
        options.inter_op_num_threads = 1
        encoder = ort.InferenceSession(
            str(encoder_path), options, providers=["CPUExecutionProvider"]
        )
        decoder = ort.InferenceSession(
            str(decoder_path), options, providers=["CPUExecutionProvider"]
        )
        frontend = _load_frontend(self.model_dir)
        self._metadata = metadata
        self._frontend = frontend
        self._encoder = encoder
        self._decoder = decoder
        return self

    def _synthesize_piece(self, piece: str) -> np.ndarray:
        self.load()
        assert self._encoder is not None and self._decoder is not None
        assert self._metadata is not None and self._frontend is not None
        text = piece
        if self.normalize_numbers:
            text = self._frontend["verbalize"](text)
        chars = phonemize(
            english_to_tokens(self._frontend["prepare_names"](text)),
            self._frontend,
        )
        vocab = self._metadata["vocab"]
        tokens = [vocab[char] for char in chars if char in vocab]
        if not tokens:
            raise ValueError("A passage produced no phonemes")
        if len(tokens) > 508:
            tokens = tokens[:508]
        centers = np.asarray(self._metadata["centers"])
        index = int(np.argmin(np.abs(centers - len(tokens))))
        style = np.asarray([self._metadata["styles"][index]], dtype=np.float32)
        durations, prosody, encoded_text = self._encoder.run(
            ["durations", "prosody", "text"],
            {
                "tokens": np.asarray([[0, *tokens, 0]], dtype=np.int64),
                "style": style,
            },
        )
        if durations.min() < 1 or not 1 <= durations.sum() <= 20000:
            raise ValueError("Invalid predicted duration")
        samples = self._decoder.run(
            None,
            {
                "prosody": np.repeat(prosody, durations[0], axis=2),
                "text": np.repeat(encoded_text, durations[0], axis=2),
                "style": style,
            },
        )[0].reshape(-1)
        if samples.size < 2400 or not np.isfinite(samples).all():
            raise ValueError("The model produced invalid audio")
        return np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Return (float32 mono samples, sample_rate) for the whole text."""
        if not text or not text.strip():
            return np.zeros(0, dtype=np.float32), SAMPLE_RATE
        self.load()
        chunks: list[np.ndarray] = []
        with self._lock:
            for piece in split_speech(text):
                try:
                    audio = self._synthesize_piece(piece)
                except ValueError:
                    continue
                if chunks:
                    chunks.append(_PIECE_SILENCE)
                chunks.append(audio)
        if not chunks:
            return np.zeros(0, dtype=np.float32), SAMPLE_RATE
        return np.concatenate(chunks).astype(np.float32), SAMPLE_RATE

    def synthesize_stream(self, text: str) -> Any:
        """Yield (float32 mono samples, sample_rate) per sentence/clause."""
        if not text or not text.strip():
            return
        self.load()
        with self._lock:
            for piece in split_units(text):
                try:
                    audio = self._synthesize_piece(piece)
                except ValueError:
                    continue
                if audio.size == 0:
                    continue
                yield audio, SAMPLE_RATE

    def close(self) -> None:
        self._encoder = None
        self._decoder = None
        self._metadata = None
        gc.collect()


class NaraStreamSpeaker:
    """Nara as a PCM-bytes streaming speaker for the EN -> MY stream worker.

    ``StreamTTSWorker`` expects ``load()`` and ``synthesize_stream(text)``
    yielding ``(int16 PCM bytes, rate)`` — the same interface as
    :class:`tts.HowardSpeaker` / :class:`kokoro.KokoroStreamSpeaker`.
    """

    def __init__(self, speaker: NaraSpeaker | None = None) -> None:
        self.speaker = speaker or NaraSpeaker()

    def load(self) -> Any:
        return self.speaker.load()

    def synthesize_stream(self, text: str) -> Any:
        for audio, rate in self.speaker.synthesize_stream(text):
            values = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
            if values.size == 0:
                continue
            yield (values * 32767.0).astype("<i2").tobytes(), int(rate)

    def close(self) -> None:
        self.speaker.close()
