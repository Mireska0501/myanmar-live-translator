# MODELS.md — AI models သွင်းနည်း (AI agents အတွက် runbook)

ဒီ repo ထဲမှာ **AI model ဖိုင်တွေ မပါဘူး** (`.cache/`, `third_party/`, `.venv/` အားလုံး `.gitignore` ထဲမှာ)။ Code က [MIT License](LICENSE) အောက်မှာ ရှိပြီး model weights တွေက သီးခြား license တွေအောက်မှာ ရှိတယ် — `MODELS_USAGE.md` §၆ ကို ကြည့်ပါ။ ဒီဖိုင်က အခြား Mac ပေါ်မှာ project ကို clone ပြီး model တွေ အလွယ်တကူ သွင်းဖို့ AI agent တစ်ယောက် run ရုံနဲ့ ရအောင် command အားလုံးကို စုထားတာပါ။

> Model တစ်ခုချင်းစီကို **ဘယ် mode / ဘယ် pipeline အဆင့် / ဘယ် code ဖိုင်**မှာ ဘယ်လိုသုံးထားသလဲ ဆိုတာကို **`MODELS_USAGE.md`** မှာ သီးသန့် ပြထားတယ်။

## ၁။ လိုအပ်တဲ့ Models များ (ASR ၄ + Translator ၃ + TTS ၃ + engine ၁)

| ဘာအတွက်လဲ | Model | Source | သိမ်းရမယ့် နေရာ | အရွယ် | License |
|---|---|---|---|---|---|
| English → စာသား (ASR) | `mlx-community/Qwen3-ASR-0.6B-8bit` | https://huggingface.co/mlx-community/Qwen3-ASR-0.6B-8bit | `../.cache/huggingface/` (HF cache) | ~1.0 GB | Apache-2.0 |
| မြန်မာအသံ (TTS) | `aungzaythant/Howard-0.6B` (`mlx/*` + `assets/voice-reference.wav`) | https://huggingface.co/aungzaythant/Howard-0.6B | `../.cache/models/mlx/` + `../.cache/models/assets/voice-reference.wav` | ~1.9 GB | Apache-2.0 |
| English → မြန်မာ ဘာသာပြန် | `voxnexusai/VoxNexus-MT-0.6B-GGUF` → `VoxNexus-MT-0.6B-Q4_0.gguf` | https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF (**gated**) | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` | ~346 MB | VoxNexus Community License 1.0 + Gemma terms |
| ဘာသာပြန် engine (CLI) | `voxnexus-mt.cpp` → `voxnexus-mt-cli` | https://github.com/VoxNexusAI/voxnexus-mt.cpp | `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` | source+build ~255 MB | MIT (repo ရဲ့ license ကြည့်ပါ) |
| MY→EN ASR (default) | `freococo/myanmar_asr` (`model.py` + weights; 23.8M Conformer CTC) | https://huggingface.co/freococo/myanmar_asr | `../.cache/models/myanmar-asr-freococo/` | ~95 MB | Apache-2.0 |
| MY→EN ASR (streaming, ရွေးချယ်) | `aungzaythant/Raj-0.6B` (`mlx/*`) | https://huggingface.co/aungzaythant/Raj-0.6B | `../.cache/models/raj-0.6b-mlx/mlx/` | ~1.02 GB | Apache-2.0 |
| MY→EN ASR (ရွေးချယ် — မြန်မာ + English, ONNX CPU) | `YeeNyunn/nara-sar` (`onnx/acoustic.onnx` INT8, `language.lm`, `sar.json`, `sar_decoder.py`, `sar_syllables.py`, `tokenizer.model`, `config.json` — `model.safetensors`/fp32 ONNX မလိုဘူး) | https://huggingface.co/YeeNyunn/nara-sar | `../.cache/models/nara-sar/` | ~450 MB (INT8) | Apache-2.0 |
| MY→EN ဘာသာပြန် | `freococo/MyanmarTranslator-210M-Pro` | https://huggingface.co/freococo/MyanmarTranslator-210M-Pro | `../.cache/models/myanmar-translator-210m/` | ~424 MB | Apache-2.0 |
| MY→EN English TTS | `mlx-community/Kokoro-82M-4bit` + `voices/am_liam.safetensors` | https://huggingface.co/hexgrad/Kokoro-82M | `../.cache/models/kokoro-82m/` | ~283 MB | Apache-2.0 |
| Customize Models — ဘာသာပြန် အသစ် (EN ↔ MY) | `freococo/MyTranslation_300M_Base` (root files ပဲ: `model.safetensors`, `tokenizer.model`, `config.json`, `modeling_mytranslation.py`, `configuration_mytranslation.py`, …) | https://huggingface.co/freococo/MyTranslation_300M_Base | `../.cache/models/mytranslation-300m/` | ~600 MB | Apache-2.0 |
| Customize Models — TTS အသစ် (မြန်မာ + English, voice `shoon`) | `YeeNyunn/nara-mini-v1` (`onnx/shoon/*`, `frontend/*`, `config.json`, `synthesize.py` — voice တစ်မျိုးပဲ သုံးတယ်) | https://huggingface.co/YeeNyunn/nara-mini-v1 | `../.cache/models/nara-mini-v1/` | ~190 MB (shoon only) | Apache-2.0 |

MY→EN အတွက် ထပ်လိုတဲ့ Python packages (parent venv): `mlx-qwen3-asr==0.4.4`, `torch` (MPS), `misaki`, `num2words`, `spacy` + `en_core_web_sm`, `phonemizer-fork`, `espeakng-loader`, `onnxruntime` (Nara TTS)။ (ဒါတွေကို `pip install torch mlx-qwen3-asr==0.4.4 misaki num2words spacy phonemizer-fork espeakng-loader onnxruntime` နဲ့ ထည့်ပါ; `misaki[en]` က py3.13 မှာ build fail ဖြစ်တယ်။)

> `Qwen3-ForcedAligner-0.6B` က ဒီ project မှာ **မသုံးဘူး** (ymdub ဟောင်းအတွက်ပဲ) — မဒေါင်းပါနဲ့။

> **🤖 My Robots အတွက် (optional)** — Ollama server ကို user ကိုယ်တိုင်
> တင်ထားရမယ် ([ollama.com](https://ollama.com)); model ကို
> `ollama pull bonsai-2:4b` (သို့ ကြိုက်တဲ့ chat model) နဲ့ ဆွဲထားပါ။
> Ollama model တွေက Ollama ရဲ့ ကိုယ်ပိုင် storage ထဲမှာ သိမ်းတယ် —
> `../.cache/` ထဲ မဟုတ်ဘူး; GUI ရဲ့ **Ollama URL / Ollama model** မှာ
> ရွေးထားတာ `.cache/robots_models.json` မှာ save ဖြစ်တယ်။ My Robots
> မသုံးရင် Ollama မလိုဘူး။

**လိုအပ်ချက်**: macOS 13.5+ Apple Silicon (arm64), RAM 16 GB အကြံပြု, disk လွတ် ~6 GB, Python 3.11+, `swiftc` (Xcode CLT), `git`, `ffmpeg` (Homebrew), Hugging Face account (gated VoxNexus အတွက်)။

## ၂။ Workspace ဖွဲ့စည်းပုံ (အတိအကျ လိုက်နာပါ)

Project က parent folder ထဲက shared assets တွေကို relative path နဲ့ ရှာတယ် (`PROJECT_ROOT = myanmar-live-translator/..`)။ ဒါကြောင့် repo ကို workspace folder တစ်ခုအောက်မှာ `myanmar-live-translator` နာမည်နဲ့ clone ပါ —

```
<workspace>/                      # ဥပမာ ~/myanmar-live-translator-workspace
├── .venv/                        # Python venv (run.sh က ../.venv/bin/python ကို သုံးတယ်)
├── .cache/
│   ├── huggingface/              # Qwen3-ASR-0.6B-8bit (HF cache, HF_HOME)
│   ├── models/
│   │   ├── mlx/                  # Howard-0.6B MLX weights
│   │   ├── assets/voice-reference.wav
│   │   └── VoxNexus-MT-0.6B-Q4_0.gguf
│   └── bin/SubtitleWindow        # auto-compile (swiftc) — ကိုယ်တိုင် မလုပ်ရ
├── third_party/
│   └── voxnexus-mt.cpp/          # clone + cmake build
└── myanmar-live-translator/                # ဒီ repo
```

## ၃။ AI Agent အတွက် တစ်ဆင့်ချင်း runbook

`<workspace>` ကို repo ရဲ့ parent folder အဖြစ် သတ်မှတ်ပြီး run ပါ။ (`cd myanmar-live-translator` ပြီးရင် `WORKSPACE="$(cd .. && pwd)"`)

### Step 1 — Platform & tools စစ်

```bash
uname -s   # Darwin ဖြစ်ရမယ်
uname -m   # arm64 ဖြစ်ရမယ်
python3 --version        # 3.11+
swiftc --version         # Xcode CLT
git --version
ffmpeg -version | head -1   # မရှိရင်: brew install ffmpeg
```

### Step 2 — Clone (public repo — GitHub auth မလို)

```bash
cd <workspace>
gh repo clone kowinhtike/myanmar-live-translator
cd myanmar-live-translator
```

### Step 3 — Python venv နဲ့ dependencies

```bash
cd <workspace>
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
cd myanmar-live-translator
../.venv/bin/python -m pip install -e .
../.venv/bin/python -m pip install mlx-audio "huggingface_hub[cli]" pytest
# cmake မရှိရင် venv ထဲ ထည့်:
../.venv/bin/python -m pip install cmake
```

(venv ကို `myanmar-live-translator/.venv` ထဲ မထည့်ပါနဲ့ — `run.sh` က `../.venv/bin/python` ကို ရှာတယ်။)

### Step 4 — Models ဒေါင်းလုဒ်

```bash
cd <workspace>/myanmar-live-translator
export WORKSPACE="$(cd .. && pwd)"
export HF_HOME="$WORKSPACE/.cache/huggingface"
mkdir -p "$HF_HOME" "$WORKSPACE/.cache/models"

# 4a) ASR — Qwen3-ASR-0.6B-8bit (~1.0 GB) → HF cache (HF_HOME ထဲ)
../.venv/bin/hf download mlx-community/Qwen3-ASR-0.6B-8bit

# 4b) Howard TTS (~1.9 GB) → .cache/models/mlx/ + .cache/models/assets/voice-reference.wav
../.venv/bin/hf download aungzaythant/Howard-0.6B \
  --include "mlx/*" --include "assets/voice-reference.wav" \
  --local-dir "$WORKSPACE/.cache/models"

# 4d) MY→EN models (optional — --direction my2en)
# freococo/myanmar_asr (~95 MB, Apache-2.0) — default MY→EN ASR (temporary, 2026-12-18)
../.venv/bin/hf download freococo/myanmar_asr \
  --local-dir "$WORKSPACE/.cache/models/myanmar-asr-freococo"
# Raj-0.6B MLX — fallback (`MY_ASR=raj`)
../.venv/bin/hf download aungzaythant/Raj-0.6B --include "mlx/*" \
  --local-dir "$WORKSPACE/.cache/models/raj-0.6b-mlx"
# Nara SAR ASR — မြန်မာ + English (ONNX INT8 CPU, ~450 MB; `MY_ASR=nara_sar` / GUI)
../.venv/bin/hf download YeeNyunn/nara-sar \
  --include "onnx/acoustic.onnx" --include "language.lm" --include "sar.json" \
  --include "tokenizer.model" --include "sar_decoder.py" --include "sar_syllables.py" \
  --include "sar_acoustic.py" --include "transcribe.py" --include "config.json" \
  --include "LICENSE" --include "NOTICE" --include "ATTRIBUTION.md" \
  --include "BRANDING.md" --include "THIRD_PARTY.md" --include "LICENSES/*" \
  --include "release_manifest.json" --include "SHA256SUMS" \
  --local-dir "$WORKSPACE/.cache/models/nara-sar"
../.venv/bin/hf download freococo/MyanmarTranslator-210M-Pro \
  --local-dir "$WORKSPACE/.cache/models/myanmar-translator-210m"
../.venv/bin/hf download mlx-community/Kokoro-82M-4bit \
  --local-dir "$WORKSPACE/.cache/models/kokoro-82m"
../.venv/bin/hf download hexgrad/Kokoro-82M voices/am_liam.safetensors \
  --local-dir "$WORKSPACE/.cache/models/kokoro-82m"

# 4e) Customize Models — အသစ် (optional)
# MyTranslation-300M-Base (EN <-> MY translator, ~600 MB) — root files ပဲ
../.venv/bin/hf download freococo/MyTranslation_300M_Base \
  config.json configuration_mytranslation.py generation_config.json model.safetensors \
  modeling_mytranslation.py special_tokens_map.json tokenizer.model tokenizer_config.json \
  --local-dir "$WORKSPACE/.cache/models/mytranslation-300m"
# Nara Mini v1 TTS — voice shoon တစ်မျိုးပဲ (ONNX CPU, ~190 MB)
../.venv/bin/hf download YeeNyunn/nara-mini-v1 \
  README.md LICENSE NOTICE config.json inference_config.json requirements.txt synthesize.py \
  "frontend/*" "onnx/shoon/*" \
  --local-dir "$WORKSPACE/.cache/models/nara-mini-v1"

# 4c) VoxNexus-MT GGUF (~346 MB) — GATED
#   (၁) Browser မှာ https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF ဖွင့်ပြီး license လက်ခံ (user ကိုယ်တိုင် လုပ်ရမယ်)
#   (၂) login: ../.venv/bin/hf auth login   (token ထည့်)
#   (၃) download:
../.venv/bin/hf download voxnexusai/VoxNexus-MT-0.6B-GGUF \
  VoxNexus-MT-0.6B-Q4_0.gguf --local-dir "$WORKSPACE/.cache/models"
```

### Step 5 — VoxNexus CLI build

```bash
VOX="$WORKSPACE/third_party/voxnexus-mt.cpp"
mkdir -p "$WORKSPACE/third_party"
[ -f "$VOX/CMakeLists.txt" ] || git clone --depth 1 https://github.com/VoxNexusAI/voxnexus-mt.cpp "$VOX"
CMAKE="$(command -v cmake || echo "$WORKSPACE/.venv/bin/cmake")"
"$CMAKE" -S "$VOX" -B "$VOX/build" -DCMAKE_BUILD_TYPE=Release
"$CMAKE" --build "$VOX/build" -j "$(sysctl -n hw.ncpu)" --target voxnexus-mt-cli
```

### Step 6 — Verify (agent ကိုယ်တိုင် စစ်နိုင်တဲ့ command)

```bash
cd <workspace>/myanmar-live-translator
# ဖိုင်တွေ ရှိ/မရှိ
ls -lh ../.cache/models/mlx/model.safetensors \
       ../.cache/models/assets/voice-reference.wav \
       ../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf \
       ../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli
ls ../.cache/huggingface/hub/ | grep -i qwen3-asr

# Test suite (303 pass ဖြစ်ရမယ်)
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_check

# Model load smoke tests (လိုရင်)
PYTHONPATH=src ../.venv/bin/python -c "from myanmar_live_translator.asr import Transcriber; print('ASR ok', type(Transcriber().load()).__name__)"
PYTHONPATH=src ../.venv/bin/python -c "from myanmar_live_translator.tts import HowardSpeaker; HowardSpeaker().load(); print('Howard ok')"
PYTHONPATH=src ../.venv/bin/python -c "from myanmar_live_translator.translator import Translator; t=Translator(); t.start(); print('MT:', t.translate('Hello, how are you?')); t.close()"
```

### Step 7 — Audio prerequisites (user ကိုယ်တိုင် လုပ်ရမယ့် GUI step)

1. `brew install --cask blackhole-2ch` (admin password လိုတယ်)
2. `Audio MIDI Setup` → `+` → Create Multi-Output Device → **MacBook Air Speakers + BlackHole 2ch** → right-click → Use This Device For Sound Output
3. System Settings → Privacy & Security → Microphone → Terminal/app ကို ခွင့်ပြု
4. `./run.sh --list-devices` → `BlackHole 2ch` ပေါ်ရမယ်
5. Run: `./run.sh --source blackhole --web` → LAN browser က `http://<Mac-IP>:8765/`

## ၄။ နေရာပြောင်းထားရင် (env overrides)

Model တွေကို အခြားနေရာမှာ ထားချင်ရင် —

| Env var | Default (workspace relative) |
|---|---|
| `HF_HOME` | `../.cache/huggingface` (`run.sh` က set လုပ်တယ်) |
| `HOWARD_MODEL` | `../.cache/models/mlx` |
| `HOWARD_REF_WAV` | `../.cache/models/assets/voice-reference.wav` |
| `VOXNEXUS_MODEL` | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` |
| `VOXNEXUS_CLI` | `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` |
| (MY→EN) freococo/myanmar_asr (default) | `../.cache/models/myanmar-asr-freococo` (`FREOCOCO_ASR_MODEL`) |
| (MY→EN) Raj model (`MY_ASR=raj`) | `../.cache/models/raj-0.6b-mlx/mlx` (class attr `RajStreamingASR.DEFAULT_MODEL`) |
| (MY→EN) Nara SAR model (`MY_ASR=nara_sar`) | `../.cache/models/nara-sar` (`NARA_SAR_MODEL`) |
| (MY→EN) Translator model | `../.cache/models/myanmar-translator-210m` (`MyanmarTranslator.DEFAULT_MODEL`); `MY_TRANSLATOR_DEVICE`, `MY_TRANSLATOR_DTYPE` |
| (MY→EN) Kokoro model | `../.cache/models/kokoro-82m` (`KokoroSpeaker.DEFAULT_MODEL`, voice `am_liam`) |

CLI flag `--model`, `--vox-model`, `--vox-cli` နဲ့လည်း override လုပ်နိုင်တယ်။

## ၅။ ပြဿနာများ (Troubleshooting)

- **VoxNexus download 401/403** → gated model; HF page မှာ license လက်ခံပြီး `../.venv/bin/hf auth login` လုပ်ထားရမယ်။ မရရင် app က `Translation unavailable: ...` ပြီး English စာသားပဲ ဆက်ထုတ်မယ် (`--english-only` နဲ့လည်း စမ်းလို့ရတယ်)။
- **`Translation unavailable: VoxNexus CLI not found`** → Step 5 build မလုပ်ရသေးဘူး (သို့ `VOXNEXUS_CLI` မှားနေတယ်)။
- **`Howard weights not found`** / **`Reference voice not found`** → Step 4b မလုပ်ရသေးဘူး (သို့ `HOWARD_MODEL`/`HOWARD_REF_WAV` မှား)။
- **`Tokenizer not loaded`** → ASR နဲ့ TTS ကို တစ်ပြိုင်တည်း load လုပ်ရင် ဖြစ်တတ်တယ်။ Code က `stream_worker.warm()` ကို ပထမ ASR ပြီးမှ ခေါ်ထားတယ် — အဲဒီအစီအစဉ်ကို မပြောင်းပါနဲ့။
- **Subtitle window မပေါ်** → `swiftc` ရှိရမယ် (Xcode CLT); `.cache/bin/SubtitleWindow` ကို `ui.ensure_binary()` က auto compile လုပ်တယ်။
- **Disk/RAM** → EN→MY model စုစုပေါင်း ~3.3 GB + engine build ~255 MB + venv; MY→EN model စုစုပေါင်း ~1.7 GB (Raj 1.02 GB + Translator 424 MB + Kokoro 283 MB) — နှစ်ခုကို တစ်ပြိုင်တည်း မတင်ဘူး (direction အလိုက် သီးခြား)။ RAM 16 GB အကြံပြု (8 GB က Howard + ASR တွဲဖို့ တင်းကျပ်တယ်)။
- **MY→EN: BlackHole ကနေ အသံ မထွက် / `PortAudio -9986`** → BlackHole 2ch ကို တစ် process ထဲမှာ input+output တွဲဖွင့်ရင် `-10863` တက်တယ် (capture ကို သီးခြား process/device နဲ့ စမ်းပါ)။ OutputStream ကို audio အကုန် write ပြီးမှ ပိတ်ရမယ် (`LocalSpeakerSink.close()` က pump thread ကို join() လုပ်တယ်)။
- **MY→EN: System audio source သုံးချင်ရင်** → `brew install --cask blackhole-16ch` (admin password) နဲ့ BlackHole 16ch ထပ်တင်ပါ; input = BlackHole 2ch, output = BlackHole 16ch (device တစ်ခုတည်း input/output နှစ်ခုလုံး မရပါ)။
- **My Robots: `⚠️ Ollama server ချိတ်ဆက်မရပါ` / `Ollama model ... မတွေ့ပါ`** → Ollama app run နေရမယ် (default `http://127.0.0.1:11434`, `ollama serve`), `ollama pull <model>` လုပ်ထားရမယ်; GUI ရဲ့ **🔄 စစ်ဆေး / မော်ဒယ်စာရင်း** နှိပ်ပြီး စစ်ပါ။

## ၆။ Repo မှာ ဘာတွေ မတင်ရ

- `.cache/` (models, HF cache, compiled window binary), `third_party/` (VoxNexus source/build), `.venv/` — `.gitignore` က ကာကွယ်ထားပြီးသား။
- Model ဖိုင် သို့မဟုတ် token/key များ commit မလုပ်ပါနဲ့။ ဒီ repo က public ဖြစ်တဲ့အတွက် repo ထဲမှာ code (MIT) ပဲ ထည့်ပြီး weights တွေကို `.cache/` ထဲမှာပဲ ထားပါ။
