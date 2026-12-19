"""Burmese speech recognition with freococo/myanmar_asr (23.8M Conformer).

https://huggingface.co/freococo/myanmar_asr — a small end-to-end Conformer
(CTC greedy decode, 80-dim log-mel, 16 kHz mono) that outputs Burmese
syllables.  It is an utterance-level model and extremely fast on CPU (~10–30
ms for a 3 s utterance), so streaming is done here by re-decoding the growing
utterance audio every ``decode_interval`` seconds.

The raw output is one token per syllable ("မြန် မာ ဘာ သာ စ ကား"); the
translator and human readers need normal Burmese word spacing, so
``format_text()`` re-segments each emitted chunk with ``pyidaungsu`` (when
installed) before it is translated.  Without ``pyidaungsu`` the syllables are
simply joined ("မြန်မာဘာသာစကား"), which the translator also handles well.
Word segmentation is deliberately NOT applied to the streaming text: adding
words can change how earlier words are segmented, which would break the
monotonic prefix the segmenter relies on (and duplicate audio).
"""

from __future__ import annotations

import gc
import importlib.util
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/myanmar-asr-freococo"
SAMPLE_RATE = 16_000
N_FFT = 400
WIN_LENGTH = 400
HOP_LENGTH = 160
N_MELS = 80
BLANK_ID = 0

_PUNCT_FIXES = ((" ။", "။"), (" ၊", "၊"), (" ၌", "၌"), (" ၍", "၍"), (" ၏", "၏"))
_BETWEEN_BURMESE = re.compile(r"(?<=[^\x00-\x7f])\s+(?=[^\x00-\x7f])")
_segmenter: Any | None = None
_segmenter_checked = False


def model_path() -> Path:
    return Path(os.environ.get("FREOCOCO_ASR_MODEL", str(DEFAULT_MODEL)))


def _load_segmenter() -> Any | None:
    global _segmenter, _segmenter_checked
    if not _segmenter_checked:
        _segmenter_checked = True
        try:
            import pyidaungsu  # type: ignore[import-not-found]

            _segmenter = pyidaungsu
        except Exception:
            _segmenter = None
    return _segmenter


def segment_burmese(text: str) -> str:
    """Turn syllable-spaced ASR output into normally spaced Burmese words."""
    text = (text or "").strip()
    if not text:
        return ""
    # Drop the spaces between Burmese syllables/punctuation, keep Latin words
    # separated ("AI ပြော" stays "AI ပြော").
    joined = _BETWEEN_BURMESE.sub("", text)
    segmenter = _load_segmenter()
    if segmenter is None:
        return joined
    try:
        words = segmenter.tokenize(joined, form="word")
    except Exception:
        return joined
    if not isinstance(words, str):
        words = " ".join(str(word) for word in words)
    for before, after in _PUNCT_FIXES:
        words = words.replace(before, after)
    return words.strip()


def _hz_to_mel(freq: Any) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + np.asarray(freq, dtype=np.float64) / 700.0)


def _mel_to_hz(mel: Any) -> np.ndarray:
    return 700.0 * (10.0 ** (np.asarray(mel, dtype=np.float64) / 2595.0) - 1.0)


def mel_filterbank() -> np.ndarray:
    """HTK mel filterbank matching torchaudio's MelSpectrogram defaults."""
    n_freqs = N_FFT // 2 + 1
    all_freqs = np.linspace(0.0, SAMPLE_RATE / 2, n_freqs)
    m_pts = np.linspace(_hz_to_mel(0.0), _hz_to_mel(SAMPLE_RATE / 2), N_MELS + 2)
    f_pts = _mel_to_hz(m_pts)
    banks = np.zeros((N_MELS, n_freqs), dtype=np.float32)
    for index in range(N_MELS):
        lower, center, upper = f_pts[index], f_pts[index + 1], f_pts[index + 2]
        down = (all_freqs - lower) / max(center - lower, 1e-9)
        up = (upper - all_freqs) / max(upper - center, 1e-9)
        banks[index] = np.clip(np.minimum(down, up), 0.0, None)
    return banks


def _load_architecture(model_dir: Path) -> Any:
    """Import the ``model.py`` shipped inside the model directory."""
    path = model_dir / "model.py"
    if not path.exists():
        raise FileNotFoundError(f"freococo/myanmar_asr model.py not found: {path}")
    spec = importlib.util.spec_from_file_location("freococo_myanmar_asr_model", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _word_prefix(previous: str, current: str) -> str:
    """Longest common prefix of two transcripts that ends on a word boundary."""
    common = 0
    for left, right in zip(previous, current):
        if left != right:
            break
        common += 1
    if common == 0:
        return ""
    prefix = current[:common]
    if (
        common < len(current)
        and not current[common].isspace()
        and not prefix[-1].isspace()
    ):
        # The two decodes disagree inside a word: only trust complete words.
        space = prefix.rfind(" ")
        prefix = prefix[:space] if space > 0 else ""
    return prefix.rstrip()


class FrecocoASR:
    """Streaming-style wrapper around freococo/myanmar_asr.

    ``feed()`` appends 16 kHz mono float32 audio to the current utterance and
    re-decodes the whole utterance every ``decode_interval`` seconds.
    ``stable_text`` is the word-aligned common prefix of the last two decodes,
    so :class:`StreamingSegmenter` only emits words that will not be revised.
    ``finish_utterance()`` decodes the complete utterance and resets for the
    next one.

    ``decoder`` (optional) replaces the neural model with any callable
    ``samples -> raw syllable text``; used by the unit tests.
    """

    # Utterance-level emission: partial decodes of a growing buffer can
    # re-tokenize earlier syllables (e.g. "အေ" -> "ဧ", a stray "။"), so text
    # is only handed to the translator when the utterance is finalized at a
    # pause.  finish_utterance() decodes the complete buffer, so no settle
    # time is needed after the pause (Raj needed ~1.5 s).
    settle_sec = 0.0
    emit_while_speaking = False

    def __init__(
        self,
        model_dir: str | Path | None = None,
        device: str = "cpu",
        decode_interval: float = 0.4,
        min_audio_sec: float = 0.4,
        max_buffer_sec: float = 30.0,
        decoder: Callable[[np.ndarray], str] | None = None,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.device = device
        self.decode_interval = float(decode_interval)
        self.min_audio_sec = float(min_audio_sec)
        self.max_buffer_sec = float(max_buffer_sec)
        self._decoder = decoder
        self._owns_decoder = decoder is None
        self._device = "cpu"
        self._buffer = np.zeros(0, dtype=np.float32)
        self._text = ""
        self._stable = ""
        self._previous = ""
        self._last_decoded = 0

    # ------------------------------------------------------------------ load
    def load(self) -> FrecocoASR:
        if self._decoder is not None:
            return self
        import torch

        model_dir = self.model_dir
        weights = model_dir / "model.safetensors"
        if not weights.exists():
            raise FileNotFoundError(f"freococo/myanmar_asr weights not found: {weights}")
        module = _load_architecture(model_dir)
        device = (self.device or "cpu").strip().lower()
        if device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        if device not in {"cpu", "mps", "cuda"}:
            device = "cpu"
        with open(model_dir / "vocab.json", encoding="utf-8") as handle:
            token2id = json.load(handle)
        id2token = {index: token for token, index in token2id.items()}
        model = module.load_model(
            weights_path=str(weights),
            vocab_size=len(token2id),
            device=device,
        )
        model.eval()
        cmvn = json.loads((model_dir / "cmvn.json").read_text(encoding="utf-8"))
        mean = torch.tensor(cmvn["mean"], dtype=torch.float32)
        std = torch.tensor(cmvn["std"], dtype=torch.float32)
        fbanks = torch.from_numpy(mel_filterbank())
        window = torch.hann_window(WIN_LENGTH)
        min_samples = int(self.min_audio_sec * SAMPLE_RATE)

        def decode(samples: np.ndarray) -> str:
            if samples.size < min_samples:
                return ""
            wav = torch.from_numpy(np.ascontiguousarray(samples, dtype=np.float32))
            spectrum = torch.stft(
                wav,
                n_fft=N_FFT,
                hop_length=HOP_LENGTH,
                win_length=WIN_LENGTH,
                window=window,
                center=True,
                pad_mode="reflect",
                normalized=False,
                return_complex=True,
            )
            power = spectrum.real.pow(2) + spectrum.imag.pow(2)
            mel = fbanks @ power
            log_mel = torch.log(mel.clamp(min=1e-5))
            norm = (log_mel - mean.unsqueeze(-1)) / (std.unsqueeze(-1) + 1e-9)
            features = norm.transpose(0, 1).unsqueeze(0).to(device)
            with torch.inference_mode():
                logits, enc_lens = model(features)
                best = torch.argmax(logits, dim=-1)
            ids = best[0, : int(enc_lens[0])].cpu().tolist()
            tokens: list[str] = []
            previous = -1
            for token_id in ids:
                if token_id != previous and token_id != BLANK_ID:
                    token = id2token.get(token_id)
                    if token:
                        tokens.append(token)
                previous = token_id
            return " ".join(tokens)

        self._device = device
        self._decoder = decode
        return self

    # -------------------------------------------------------------- streaming
    def start(self) -> FrecocoASR:
        self.load()
        self._reset()
        return self

    @property
    def text(self) -> str:
        return self._text

    @property
    def stable_text(self) -> str:
        return self._stable

    def _reset(self) -> None:
        self._buffer = np.zeros(0, dtype=np.float32)
        self._text = ""
        self._stable = ""
        self._previous = ""
        self._last_decoded = 0

    def _decode(self, samples: np.ndarray) -> str:
        if self._decoder is None:
            raise RuntimeError("FrecocoASR.start() must be called before feed()")
        # Raw syllable-spaced text: it grows monotonically with the audio, so
        # the streaming segmenter can rely on its prefix.  Word spacing is
        # applied per emitted chunk by :meth:`format_text`.
        return " ".join(str(self._decoder(samples) or "").split())

    def format_text(self, text: str) -> str:
        """Word-segment a chunk of raw ASR syllables (used by the pipeline)."""
        return segment_burmese(text)

    def _decode_step(self) -> str:
        text = self._decode(self._buffer)
        self._stable = _word_prefix(self._previous, text) if self._previous else ""
        self._previous = text
        self._text = text
        self._last_decoded = self._buffer.size
        return text

    def feed(self, samples: np.ndarray) -> str:
        """Feed float32 mono 16 kHz samples; returns the transcript so far."""
        if self._decoder is None:
            raise RuntimeError("FrecocoASR.start() must be called before feed()")
        chunk = np.asarray(samples, dtype=np.float32).reshape(-1)
        if chunk.size:
            self._buffer = (
                np.concatenate([self._buffer, chunk]) if self._buffer.size else chunk.copy()
            )
            limit = int(self.max_buffer_sec * SAMPLE_RATE)
            if self._buffer.size > limit:
                dropped = self._buffer.size - limit
                self._buffer = self._buffer[dropped:]
                self._last_decoded = max(0, self._last_decoded - dropped)
        step = max(1, int(self.decode_interval * SAMPLE_RATE))
        if self._buffer.size - self._last_decoded >= step:
            self._decode_step()
        return self._text

    def finish_utterance(self) -> str:
        """Decode the complete utterance and reset for the next one."""
        if self._decoder is None:
            self._reset()
            return ""
        if self._buffer.size == 0:
            text = ""
        elif self._buffer.size == self._last_decoded and self._text:
            text = self._text
        else:
            text = self._decode(self._buffer)
        self._reset()
        return text

    def finish(self) -> str:
        """Flush the last words and return the final transcript."""
        return self.finish_utterance()

    def close(self) -> None:
        self._reset()
        if self._owns_decoder:
            self._decoder = None
        if self._device == "mps":
            try:
                import torch

                torch.mps.empty_cache()
            except Exception:
                pass
        gc.collect()
