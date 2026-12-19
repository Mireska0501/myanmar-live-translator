"""English <-> Burmese translation with freococo/MyTranslation_300M_Base.

MyTranslation_300M_Base is a 298.76M-parameter bidirectional English <-> Burmese
encoder-decoder (12-layer encoder / 6-layer decoder, SentencePiece 65k vocab,
``<2my>`` / ``<2en>`` / ``<formal>`` / ``<spoken>`` control tokens).  The
checkpoint ships Hugging Face ``trust_remote_code`` files (``modeling_mytranslation.py``
with a ``translate(text, sp, direction=..., style=..., num_beams=...)`` method)
so it is loaded with ``AutoModelForSeq2SeqLM.from_pretrained(..., trust_remote_code=True)``
and runs on the MPS GPU (float16) or CPU (float32).
"""

from __future__ import annotations

import gc
import os
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/mytranslation-300m"


def model_path() -> Path:
    return Path(os.environ.get("MYTRANSLATION_MODEL", str(DEFAULT_MODEL)))


class MyTranslationTranslator:
    """Lazy-loaded bidirectional English <-> Burmese translator.

    ``direction="my2en"`` translates Burmese -> English and
    ``direction="en2my"`` translates English -> Burmese (the direction token
    ``<2en>`` / ``<2my>`` is prepended by the model).  ``num_beams`` defaults
    to 1 (greedy — ~0.1 s per sentence on MPS, same output as beam 4 on the
    sentences tried) and can be raised with ``MYTRANSLATION_BEAMS=4`` for
    the model card's benchmark setting.  ``style`` is ``"auto"``,
    ``"formal"`` or ``"spoken"`` (``MYTRANSLATION_STYLE``).
    """

    def __init__(
        self,
        model_dir: str | Path | None = None,
        direction: str = "my2en",
        device: str | None = None,
        dtype: str | None = None,
        num_beams: int | None = None,
        style: str | None = None,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.direction = "en2my" if direction == "en2my" else "my2en"
        self.device_name = device or os.environ.get("MYTRANSLATION_DEVICE", "auto")
        self.dtype_name = dtype or os.environ.get("MYTRANSLATION_DTYPE", "auto")
        if num_beams is None:
            num_beams = int(os.environ.get("MYTRANSLATION_BEAMS", "1") or 1)
        self.num_beams = max(1, int(num_beams))
        self.style = style or os.environ.get("MYTRANSLATION_STYLE", "auto")
        self._model: Any | None = None
        self._sp: Any | None = None
        self.last_latency = 0.0

    def _resolve_device(self) -> tuple[Any, Any]:
        import torch

        device = self.device_name
        if device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        if self.dtype_name == "auto":
            dtype = torch.float16 if device == "mps" else torch.float32
        else:
            dtype = {
                "bf16": torch.bfloat16,
                "fp16": torch.float16,
                "fp32": torch.float32,
            }[self.dtype_name]
        return torch.device(device), dtype

    def load(self) -> MyTranslationTranslator:
        if self._model is not None:
            return self
        import sentencepiece as spm
        from transformers import AutoModelForSeq2SeqLM

        weights = self.model_dir / "model.safetensors"
        tokenizer = self.model_dir / "tokenizer.model"
        config = self.model_dir / "config.json"
        if not (weights.exists() and tokenizer.exists() and config.exists()):
            raise FileNotFoundError(
                f"MyTranslation-300M model not found in {self.model_dir} "
                "(need model.safetensors, tokenizer.model, config.json)"
            )
        os.environ.setdefault("HF_HOME", str(PROJECT_ROOT / ".cache/huggingface"))
        device, dtype = self._resolve_device()
        model = AutoModelForSeq2SeqLM.from_pretrained(
            str(self.model_dir), trust_remote_code=True, dtype=dtype
        )
        model = model.to(device).eval()
        sp = spm.SentencePieceProcessor()
        sp.load(str(tokenizer))
        self._model = model
        self._sp = sp
        return self

    def translate(self, text: str, direction: str | None = None) -> str:
        if not text or not text.strip():
            return ""
        self.load()
        assert self._model is not None and self._sp is not None
        direction = "en2my" if direction == "en2my" else (
            "my2en" if direction == "my2en" else self.direction
        )
        started = time.monotonic()
        result = self._model.translate(
            text.strip(),
            self._sp,
            direction=direction,
            style=self.style,
            num_beams=self.num_beams,
        )
        self.last_latency = time.monotonic() - started
        return str(result or "").strip()

    def close(self) -> None:
        self._model = None
        self._sp = None
        try:
            import torch

            if torch.backends.mps.is_available() and hasattr(torch, "mps"):
                torch.mps.empty_cache()
        except Exception:
            pass
        gc.collect()
