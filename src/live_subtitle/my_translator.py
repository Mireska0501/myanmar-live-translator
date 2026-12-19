"""Burmese -> English translation with MyanmarTranslator-210M-Pro.

Custom PyTorch encoder-decoder (8+8 layers, d_model 768, 210.9M params,
bf16 safetensors, SentencePiece 65,664 vocab).  The implementation below is
the model card's standalone ``FastKVTranslator`` (pre-allocated KV cache +
active-sequence pruning) adapted into a class that can run on the MPS GPU.
"""

from __future__ import annotations

import gc
import math
import os
import re
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL = PROJECT_ROOT / ".cache/models/myanmar-translator-210m"

VOCAB_SIZE, UNK_ID, BOS_ID, EOS_ID, PAD_ID = 65664, 0, 1, 2, 3
TOK_2MY, TOK_2EN = 65536, 65537

_WS_RE = re.compile(r"[ \t]+")


def model_path() -> Path:
    return Path(os.environ.get("MY_TRANSLATOR_MODEL", str(DEFAULT_MODEL)))


def normalize_myanmar(text: str) -> str:
    return _WS_RE.sub(
        " ",
        text.replace("\u103a\u1037", "\u1037\u103a").replace("\u1036\u102f", "\u102f\u1036"),
    ).strip()


def _modules():
    """Import torch lazily so the module can be imported without torch."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    return torch, nn, F


def _build_classes() -> dict[str, Any]:
    """Define the torch.nn.Module classes on first use (torch import is slow)."""
    torch, nn, F = _modules()

    class RMSNorm(nn.Module):
        def __init__(self, dim: int, eps: float = 1e-6) -> None:
            super().__init__()
            self.dim = (dim,)
            self.eps = eps
            self.weight = nn.Parameter(torch.ones(dim))

        def forward(self, x):
            return F.rms_norm(x, self.dim, self.weight, self.eps)

    class RotaryEmbedding(nn.Module):
        def __init__(self, dim: int, max_seq_len: int = 1024, theta: float = 10000.0) -> None:
            super().__init__()
            inv_freq = 1.0 / (theta ** (torch.arange(0, dim, 2, dtype=torch.float32) / dim))
            t = torch.arange(max_seq_len, dtype=torch.float32)
            freqs = torch.outer(t, inv_freq)
            self.register_buffer("cos_cached", freqs.cos()[None, None, :, :], persistent=False)
            self.register_buffer("sin_cached", freqs.sin()[None, None, :, :], persistent=False)

        def forward(self, x):
            length = x.size(2)
            cos, sin = self.cos_cached[:, :, :length, :], self.sin_cached[:, :, :length, :]
            x1, x2 = x[..., ::2], x[..., 1::2]
            return torch.cat((x1 * cos - x2 * sin, x1 * sin + x2 * cos), dim=-1)

    class SwiGLU(nn.Module):
        def __init__(self, d_model: int, ffn_dim: int) -> None:
            super().__init__()
            self.gate_up = nn.Linear(d_model, 2 * ffn_dim, bias=False)
            self.down = nn.Linear(ffn_dim, d_model, bias=False)

        def forward(self, x):
            gate, up = self.gate_up(x).chunk(2, dim=-1)
            return self.down(F.silu(gate) * up)

    class SelfAttention(nn.Module):
        def __init__(self, d_model: int, n_heads: int, is_causal: bool = False) -> None:
            super().__init__()
            self.n_heads, self.head_dim, self.is_causal = n_heads, d_model // n_heads, is_causal
            self.qkv = nn.Linear(d_model, 3 * d_model, bias=False)
            self.out = nn.Linear(d_model, d_model, bias=False)
            self.q_norm, self.k_norm = RMSNorm(self.head_dim), RMSNorm(self.head_dim)

        def forward(self, x, rope, attn_mask=None):
            b, length, d_model = x.shape
            q, k, v = self.qkv(x).chunk(3, dim=-1)
            q = self.q_norm(q.view(b, length, self.n_heads, self.head_dim).transpose(1, 2))
            k = self.k_norm(k.view(b, length, self.n_heads, self.head_dim).transpose(1, 2))
            v = v.view(b, length, self.n_heads, self.head_dim).transpose(1, 2)
            q, k = rope(q), rope(k)
            y = F.scaled_dot_product_attention(
                q, k, v, attn_mask=None if self.is_causal else attn_mask, is_causal=self.is_causal
            )
            return self.out(y.transpose(1, 2).reshape(b, length, d_model))

        def step_kv(self, x_step, cos_p, sin_p, pos, k_cache, v_cache):
            b, _, d_model = x_step.shape
            q, k, v = self.qkv(x_step).chunk(3, dim=-1)
            q = self.q_norm(q.view(b, 1, self.n_heads, self.head_dim).transpose(1, 2))
            k = self.k_norm(k.view(b, 1, self.n_heads, self.head_dim).transpose(1, 2))
            v = v.view(b, 1, self.n_heads, self.head_dim).transpose(1, 2)
            q1, q2 = q[..., ::2], q[..., 1::2]
            k1, k2 = k[..., ::2], k[..., 1::2]
            q = torch.cat((q1 * cos_p - q2 * sin_p, q1 * sin_p + q2 * cos_p), dim=-1)
            k = torch.cat((k1 * cos_p - k2 * sin_p, k1 * sin_p + k2 * cos_p), dim=-1)
            k_cache[:, :, pos : pos + 1, :] = k
            v_cache[:, :, pos : pos + 1, :] = v
            y = F.scaled_dot_product_attention(
                q, k_cache[:, :, : pos + 1, :], v_cache[:, :, : pos + 1, :], is_causal=False
            )
            return self.out(y.transpose(1, 2).reshape(b, 1, d_model))

    class CrossAttention(nn.Module):
        def __init__(self, d_model: int, n_heads: int) -> None:
            super().__init__()
            self.n_heads, self.head_dim = n_heads, d_model // n_heads
            self.q_proj = nn.Linear(d_model, d_model, bias=False)
            self.kv_proj = nn.Linear(d_model, 2 * d_model, bias=False)
            self.out = nn.Linear(d_model, d_model, bias=False)
            self.q_norm, self.k_norm = RMSNorm(self.head_dim), RMSNorm(self.head_dim)

        def precompute_kv(self, enc_out):
            b, seq_len, _ = enc_out.shape
            k, v = self.kv_proj(enc_out).chunk(2, dim=-1)
            return (
                self.k_norm(k.view(b, seq_len, self.n_heads, self.head_dim).transpose(1, 2)),
                v.view(b, seq_len, self.n_heads, self.head_dim).transpose(1, 2),
            )

        def step_kv(self, x_step, k_cross, v_cross, enc_mask):
            b, steps, d_model = x_step.shape
            q = self.q_norm(
                self.q_proj(x_step).view(b, steps, self.n_heads, self.head_dim).transpose(1, 2)
            )
            y = F.scaled_dot_product_attention(q, k_cross, v_cross, attn_mask=enc_mask, is_causal=False)
            return self.out(y.transpose(1, 2).reshape(b, steps, d_model))

    class EncoderLayer(nn.Module):
        def __init__(self, d_model: int, n_heads: int, ffn_dim: int) -> None:
            super().__init__()
            self.norm1, self.self_attn = RMSNorm(d_model), SelfAttention(d_model, n_heads, is_causal=False)
            self.norm2, self.mlp = RMSNorm(d_model), SwiGLU(d_model, ffn_dim)

        def forward(self, x, rope, enc_mask):
            x = x + self.self_attn(self.norm1(x), rope, enc_mask)
            return x + self.mlp(self.norm2(x))

    class DecoderLayer(nn.Module):
        def __init__(self, d_model: int, n_heads: int, ffn_dim: int) -> None:
            super().__init__()
            self.norm1, self.self_attn = RMSNorm(d_model), SelfAttention(d_model, n_heads, is_causal=True)
            self.norm2, self.cross_attn = RMSNorm(d_model), CrossAttention(d_model, n_heads)
            self.norm3, self.mlp = RMSNorm(d_model), SwiGLU(d_model, ffn_dim)

        def step_kv(self, x_step, cos_p, sin_p, pos, k_self, v_self, k_cross, v_cross, enc_mask):
            x_step = x_step + self.self_attn.step_kv(self.norm1(x_step), cos_p, sin_p, pos, k_self, v_self)
            x_step = x_step + self.cross_attn.step_kv(self.norm2(x_step), k_cross, v_cross, enc_mask)
            return x_step + self.mlp(self.norm3(x_step))

    class FastKVTranslator(nn.Module):
        def __init__(
            self,
            vocab_size: int = VOCAB_SIZE,
            d_model: int = 768,
            n_heads: int = 12,
            enc_layers: int = 8,
            dec_layers: int = 8,
            ffn_dim: int = 2816,
            max_seq_len: int = 1024,
            kv_alloc: int = 16384,
        ) -> None:
            super().__init__()
            self.d_model, self.n_heads, self.head_dim, self.dec_layers = (
                d_model,
                n_heads,
                d_model // n_heads,
                dec_layers,
            )
            self.kv_alloc = kv_alloc
            self.embed_scale = math.sqrt(d_model)
            self.embed_tokens = nn.Embedding(vocab_size, d_model, padding_idx=PAD_ID)
            self.rope = RotaryEmbedding(self.head_dim, max_seq_len=max_seq_len)
            self.encoder = nn.ModuleList(
                [EncoderLayer(d_model, n_heads, ffn_dim) for _ in range(enc_layers)]
            )
            self.enc_norm = RMSNorm(d_model)
            self.decoder = nn.ModuleList(
                [DecoderLayer(d_model, n_heads, ffn_dim) for _ in range(dec_layers)]
            )
            self.dec_norm = RMSNorm(d_model)
            self.lm_head = nn.Linear(d_model, vocab_size, bias=False)
            self._k_pool = self._v_pool = None

        def _get_kv_caches(self, batch: int, max_new_tokens: int, dtype, device):
            needed = self.dec_layers * batch * self.n_heads * max_new_tokens * self.head_dim
            if self._k_pool is None or self._k_pool.numel() < needed:
                self._k_pool = self._v_pool = None
                alloc = max(needed, self.dec_layers * self.kv_alloc * self.n_heads * self.head_dim)
                self._k_pool = torch.empty(alloc, dtype=dtype, device=device)
                self._v_pool = torch.empty(alloc, dtype=dtype, device=device)
            shape = (self.dec_layers, batch, self.n_heads, max_new_tokens, self.head_dim)
            return self._k_pool[:needed].view(shape), self._v_pool[:needed].view(shape)

        @torch.inference_mode()
        def translate_batch_kv(
            self,
            token_id_lists: list,
            direction: str = "my2en",
            max_new_tokens: int = 192,
            rep_penalty: float = 1.12,
        ) -> list:
            batch = len(token_id_lists)
            if batch == 0:
                return []
            device, dtype = self._device, self._dtype
            dir_tok = TOK_2EN if direction == "my2en" else TOK_2MY
            max_len = min(512, max(len(s) for s in token_id_lists) + 2)
            min_len = min(512, min(len(s) for s in token_id_lists) + 2)
            max_s = min(512, ((max_len + 7) // 8) * 8)

            src_np = np.full((batch, max_s), PAD_ID, dtype=np.int64)
            for i, seq in enumerate(token_id_lists):
                trunc = seq[:510]
                length = len(trunc)
                src_np[i, 0] = dir_tok
                src_np[i, 1 : 1 + length] = trunc
                src_np[i, 1 + length] = EOS_ID
            src_ids = torch.from_numpy(src_np).to(device)
            enc_mask = (src_ids != PAD_ID).unsqueeze(1).unsqueeze(2) if (min_len < max_s) else None

            x_enc = self.embed_tokens(src_ids) * self.embed_scale
            for layer in self.encoder:
                x_enc = layer(x_enc, self.rope, enc_mask)
            enc_out = self.enc_norm(x_enc)

            cross_kv = [layer.cross_attn.precompute_kv(enc_out) for layer in self.decoder]
            k_self_cache, v_self_cache = self._get_kv_caches(batch, max_new_tokens, dtype, device)

            lm_w = self.lm_head.weight[:65536]
            cos_all, sin_all = self.rope.cos_cached, self.rope.sin_cached
            eos_tensor = torch.tensor(EOS_ID, dtype=torch.long, device=device)

            active_orig_idx = torch.arange(batch, dtype=torch.long, device=device)
            active_done = torch.zeros(batch, dtype=torch.bool, device=device)
            active_gen = torch.empty((batch, max_new_tokens), dtype=torch.long, device=device)
            finished_gen = torch.full((batch, max_new_tokens), EOS_ID, dtype=torch.long, device=device)
            cur_tok = torch.full((batch, 1), BOS_ID, dtype=torch.long, device=device)
            actual_max_pos = max_new_tokens

            for pos in range(max_new_tokens):
                cos_p, sin_p = cos_all[:, :, pos : pos + 1, :], sin_all[:, :, pos : pos + 1, :]
                x_dec = self.embed_tokens(cur_tok) * self.embed_scale
                for l_idx, layer in enumerate(self.decoder):
                    kc, vc = cross_kv[l_idx]
                    x_dec = layer.step_kv(
                        x_dec, cos_p, sin_p, pos, k_self_cache[l_idx], v_self_cache[l_idx], kc, vc, enc_mask
                    )

                logits = F.linear(self.dec_norm(x_dec)[:, 0, :], lm_w)
                logits[:, :2] = -30000.0
                logits[:, 3] = -30000.0

                if rep_penalty != 1.0 and pos > 0:
                    prev_toks = active_gen[:, :pos]
                    s_logits = torch.gather(logits, 1, prev_toks)
                    s_logits = torch.where(s_logits > 0, s_logits / rep_penalty, s_logits * rep_penalty)
                    logits.scatter_(1, prev_toks, s_logits)

                nxt = torch.where(active_done, eos_tensor, logits.argmax(dim=-1))
                active_gen[:, pos] = nxt
                active_done = active_done | (nxt == EOS_ID)
                cur_tok = nxt.unsqueeze(1)

                if (pos + 1) & 3 == 0:
                    keep_mask = ~active_done
                    n_keep = int(keep_mask.sum().item())
                    if n_keep == 0:
                        finished_gen[active_orig_idx, : pos + 1] = active_gen[:, : pos + 1]
                        actual_max_pos = pos + 1
                        break
                    cur_b = active_orig_idx.size(0)
                    if cur_b - n_keep >= 16 or n_keep * 10 <= cur_b * 8:
                        finished_gen[active_orig_idx[active_done], : pos + 1] = active_gen[active_done, : pos + 1]
                        keep_idx = torch.nonzero(keep_mask, as_tuple=False).squeeze(-1)
                        active_orig_idx = active_orig_idx[keep_idx]
                        active_done = active_done[keep_idx]
                        active_gen = active_gen[keep_idx]
                        cur_tok = cur_tok[keep_idx]
                        if enc_mask is not None:
                            enc_mask = enc_mask[keep_idx]
                        cross_kv = [(kc[keep_idx], vc[keep_idx]) for kc, vc in cross_kv]
                        k_self_cache = k_self_cache[:, keep_idx]
                        v_self_cache = v_self_cache[:, keep_idx]
            else:
                finished_gen[active_orig_idx, :actual_max_pos] = active_gen[:, :actual_max_pos]

            gen_cpu = finished_gen[:, :actual_max_pos].cpu().tolist()
            out_ids = []
            for row in gen_cpu:
                try:
                    out_ids.append(row[: row.index(EOS_ID)])
                except ValueError:
                    out_ids.append(row)
            return out_ids

    return {"FastKVTranslator": FastKVTranslator}


class MyanmarTranslator:
    """Lazy-loaded bidirectional English <-> Burmese translator.

    The model is bidirectional (``<2my>`` / ``<2en>`` control tokens):
    ``direction="my2en"`` (default) translates Burmese -> English and
    ``direction="en2my"`` translates English -> Burmese.
    """

    def __init__(
        self,
        model_dir: str | Path | None = None,
        device: str | None = None,
        dtype: str | None = None,
        direction: str = "my2en",
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else model_path()
        self.device_name = device or os.environ.get("MY_TRANSLATOR_DEVICE", "auto")
        self.dtype_name = dtype or os.environ.get("MY_TRANSLATOR_DTYPE", "auto")
        self.direction = direction
        self._model: Any | None = None
        self._sp: Any | None = None
        self.last_latency = 0.0

    def _resolve_device(self) -> tuple[Any, Any]:
        torch, _, _ = _modules()
        device = self.device_name
        if device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        if self.dtype_name == "auto":
            dtype = torch.bfloat16 if device == "mps" else torch.float32
        else:
            dtype = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[self.dtype_name]
        return torch.device(device), dtype

    def load(self) -> MyanmarTranslator:
        if self._model is not None:
            return self
        import sentencepiece as spm
        from safetensors.torch import load_file

        torch, _, _ = _modules()
        weights = self.model_dir / "model.safetensors"
        tokenizer = self.model_dir / "tokenizer.model"
        if not weights.exists() or not tokenizer.exists():
            raise FileNotFoundError(
                f"MyanmarTranslator model not found in {self.model_dir} (need model.safetensors + tokenizer.model)"
            )
        device, dtype = self._resolve_device()
        classes = _build_classes()
        model = classes["FastKVTranslator"]()
        state = load_file(str(weights))
        model.load_state_dict(state, strict=False)
        model.lm_head.weight = model.embed_tokens.weight
        model = model.to(device=device, dtype=dtype).eval()
        model._device = device  # type: ignore[attr-defined]
        model._dtype = dtype  # type: ignore[attr-defined]
        sp = spm.SentencePieceProcessor()
        sp.load(str(tokenizer))
        self._model = model
        self._sp = sp
        return self

    def translate(self, text: str, direction: str | None = None) -> str:
        if not text or not text.strip():
            return ""
        self.load()
        import time

        assert self._model is not None and self._sp is not None
        direction = direction or self.direction
        cleaned = normalize_myanmar(text) if direction == "my2en" else text.strip()
        if not cleaned:
            return ""
        started = time.monotonic()
        token_ids = self._sp.encode_as_ids(cleaned)
        if not token_ids:
            return ""
        max_src = min(510, len(token_ids))
        max_new = min(256, max(48, int(max_src * 1.4) + 16))
        out_ids = self._model.translate_batch_kv(
            [token_ids], direction=direction, max_new_tokens=max_new
        )
        self.last_latency = time.monotonic() - started
        return self._sp.decode_ids(out_ids[0]).strip()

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


class VoxNexusMyTranslator:
    """Translate any language pair with VoxNexus-MT-0.6B GGUF.

    Runs the persistent ``voxnexus-mt-cli`` process with the given FLORES
    ``source`` -> ``target`` codes (defaults ``mya_Mymr -> eng_Latn``).
    Exposes the same ``load()/translate()/close()`` interface as
    :class:`MyanmarTranslator` so the pipeline can swap backends.
    """

    def __init__(
        self,
        cli: str | Path | None = None,
        model: str | Path | None = None,
        source: str = "mya_Mymr",
        target: str = "eng_Latn",
    ) -> None:
        from .translator import Translator

        self.source = source
        self.target = target
        self._translator = Translator(
            cli=cli, model=model, source=source, target=target
        )
        self.last_latency = 0.0

    def load(self) -> VoxNexusMyTranslator:
        self._translator.start()
        return self

    def translate(self, text: str) -> str:
        if not text or not text.strip():
            return ""
        cleaned = normalize_myanmar(text) if self.source == "mya_Mymr" else text
        result = self._translator.translate(cleaned)
        self.last_latency = self._translator.last_latency
        return result

    def close(self) -> None:
        self._translator.close()


def make_my_translator(
    backend: str | None = None,
    source: str = "mya_Mymr",
    target: str = "eng_Latn",
) -> Any:
    """Create a translator for ``source`` -> ``target`` FLORES codes.

    Default is VoxNexus-MT-0.6B (any of its 33 languages).  Set
    ``MY_TRANSLATOR=myanmar`` (or pass ``backend="myanmar"``) to use
    MyanmarTranslator-210M-Pro instead, or ``backend="mytranslation"`` for
    freococo/MyTranslation_300M_Base (both English <-> Burmese only).
    """
    choice = (backend or os.environ.get("MY_TRANSLATOR", "voxnexus")).strip().lower()
    if choice in {"myanmar", "210m", "myanmar-translator"}:
        direction = "my2en" if source == "mya_Mymr" else "en2my"
        return MyanmarTranslator(direction=direction)
    if choice in {"mytranslation", "mytranslation-300m", "myt300", "mytranslation_300m"}:
        from .mytranslation import MyTranslationTranslator

        direction = "my2en" if source == "mya_Mymr" else "en2my"
        return MyTranslationTranslator(direction=direction)
    return VoxNexusMyTranslator(source=source, target=target)
