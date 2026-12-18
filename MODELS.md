# MODELS.md — AI models သွင်းနည်း (AI agents အတွက် runbook)

ဒီ repo (private) ထဲမှာ **AI model ဖိုင်တွေ မပါဘူး** (`.cache/`, `third_party/`, `.venv/` အားလုံး `.gitignore` ထဲမှာ)။ ဒီဖိုင်က အခြား Mac ပေါ်မှာ project ကို clone ပြီး model တွေ အလွယ်တကူ သွင်းဖို့ AI agent တစ်ယောက် run ရုံနဲ့ ရအောင် command အားလုံးကို စုထားတာပါ။

## ၁။ လိုအပ်တဲ့ Models (၃ ခု + engine ၁ ခု)

| ဘာအတွက်လဲ | Model | Source | သိမ်းရမယ့် နေရာ | အရွယ် | License |
|---|---|---|---|---|---|
| English → စာသား (ASR) | `mlx-community/Qwen3-ASR-0.6B-8bit` | https://huggingface.co/mlx-community/Qwen3-ASR-0.6B-8bit | `../.cache/huggingface/` (HF cache) | ~1.0 GB | Apache-2.0 |
| မြန်မာအသံ (TTS) | `aungzaythant/Howard-0.6B` (`mlx/*` + `assets/voice-reference.wav`) | https://huggingface.co/aungzaythant/Howard-0.6B | `../.cache/models/mlx/` + `../.cache/models/assets/voice-reference.wav` | ~1.9 GB | Apache-2.0 |
| English → မြန်မာ ဘာသာပြန် | `voxnexusai/VoxNexus-MT-0.6B-GGUF` → `VoxNexus-MT-0.6B-Q4_0.gguf` | https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF (**gated**) | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` | ~346 MB | VoxNexus Community License 1.0 + Gemma terms |
| ဘာသာပြန် engine (CLI) | `voxnexus-mt.cpp` → `voxnexus-mt-cli` | https://github.com/VoxNexusAI/voxnexus-mt.cpp | `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` | source+build ~255 MB | MIT (repo ရဲ့ license ကြည့်ပါ) |

> `Qwen3-ForcedAligner-0.6B` က ဒီ project မှာ **မသုံးဘူး** (ymdub ဟောင်းအတွက်ပဲ) — မဒေါင်းပါနဲ့။
> `YeeNyunn/nara-mini-v1` (shoon) ကိုလည်း **မသုံးတော့ဘူး** — မဒေါင်းပါနဲ့။

**လိုအပ်ချက်**: macOS 13.5+ Apple Silicon (arm64), RAM 16 GB အကြံပြု, disk လွတ် ~6 GB, Python 3.11+, `swiftc` (Xcode CLT), `git`, `ffmpeg` (Homebrew), Hugging Face account (gated VoxNexus အတွက်)။

## ၂။ Workspace ဖွဲ့စည်းပုံ (အတိအကျ လိုက်နာပါ)

Project က parent folder ထဲက shared assets တွေကို relative path နဲ့ ရှာတယ် (`PROJECT_ROOT = live_subtitle/..`)။ ဒါကြောင့် repo ကို workspace folder တစ်ခုအောက်မှာ `live_subtitle` နာမည်နဲ့ clone ပါ —

```
<workspace>/                      # ဥပမာ ~/live-subtitle-workspace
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
└── live_subtitle/                # ဒီ repo
```

## ၃။ AI Agent အတွက် တစ်ဆင့်ချင်း runbook

`<workspace>` ကို repo ရဲ့ parent folder အဖြစ် သတ်မှတ်ပြီး run ပါ။ (`cd live_subtitle` ပြီးရင် `WORKSPACE="$(cd .. && pwd)"`)

### Step 1 — Platform & tools စစ်

```bash
uname -s   # Darwin ဖြစ်ရမယ်
uname -m   # arm64 ဖြစ်ရမယ်
python3 --version        # 3.11+
swiftc --version         # Xcode CLT
git --version
ffmpeg -version | head -1   # မရှိရင်: brew install ffmpeg
```

### Step 2 — Clone (private repo, GitHub auth လိုတယ်)

```bash
gh auth status || gh auth login
cd <workspace>
gh repo clone <owner>/live_subtitle      # private repo — owner/repo ကို user ဆီက ရယူပါ
cd live_subtitle
```

### Step 3 — Python venv နဲ့ dependencies

```bash
cd <workspace>
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
cd live_subtitle
../.venv/bin/python -m pip install -e .
../.venv/bin/python -m pip install mlx-audio "huggingface_hub[cli]" pytest
# cmake မရှိရင် venv ထဲ ထည့်:
../.venv/bin/python -m pip install cmake
```

(venv ကို `live_subtitle/.venv` ထဲ မထည့်ပါနဲ့ — `run.sh` က `../.venv/bin/python` ကို ရှာတယ်။)

### Step 4 — Models ဒေါင်းလုဒ်

```bash
cd <workspace>/live_subtitle
export WORKSPACE="$(cd .. && pwd)"
export HF_HOME="$WORKSPACE/.cache/huggingface"
mkdir -p "$HF_HOME" "$WORKSPACE/.cache/models"

# 4a) ASR — Qwen3-ASR-0.6B-8bit (~1.0 GB) → HF cache (HF_HOME ထဲ)
../.venv/bin/hf download mlx-community/Qwen3-ASR-0.6B-8bit

# 4b) Howard TTS (~1.9 GB) → .cache/models/mlx/ + .cache/models/assets/voice-reference.wav
../.venv/bin/hf download aungzaythant/Howard-0.6B \
  --include "mlx/*" --include "assets/voice-reference.wav" \
  --local-dir "$WORKSPACE/.cache/models"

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
cd <workspace>/live_subtitle
# ဖိုင်တွေ ရှိ/မရှိ
ls -lh ../.cache/models/mlx/model.safetensors \
       ../.cache/models/assets/voice-reference.wav \
       ../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf \
       ../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli
ls ../.cache/huggingface/hub/ | grep -i qwen3-asr

# Test suite (27 pass ဖြစ်ရမယ်)
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_check

# Model load smoke tests (လိုရင်)
PYTHONPATH=src ../.venv/bin/python -c "from live_subtitle.asr import Transcriber; print('ASR ok', type(Transcriber().load()).__name__)"
PYTHONPATH=src ../.venv/bin/python -c "from live_subtitle.tts import HowardSpeaker; HowardSpeaker().load(); print('Howard ok')"
PYTHONPATH=src ../.venv/bin/python -c "from live_subtitle.translator import Translator; t=Translator(); t.start(); print('MT:', t.translate('Hello, how are you?')); t.close()"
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

CLI flag `--model`, `--vox-model`, `--vox-cli` နဲ့လည်း override လုပ်နိုင်တယ်။

## ၅။ ပြဿနာများ (Troubleshooting)

- **VoxNexus download 401/403** → gated model; HF page မှာ license လက်ခံပြီး `../.venv/bin/hf auth login` လုပ်ထားရမယ်။ မရရင် app က `Translation unavailable: ...` ပြီး English စာသားပဲ ဆက်ထုတ်မယ် (`--english-only` နဲ့လည်း စမ်းလို့ရတယ်)။
- **`Translation unavailable: VoxNexus CLI not found`** → Step 5 build မလုပ်ရသေးဘူး (သို့ `VOXNEXUS_CLI` မှားနေတယ်)။
- **`Howard weights not found`** / **`Reference voice not found`** → Step 4b မလုပ်ရသေးဘူး (သို့ `HOWARD_MODEL`/`HOWARD_REF_WAV` မှား)။
- **`Tokenizer not loaded`** → ASR နဲ့ TTS ကို တစ်ပြိုင်တည်း load လုပ်ရင် ဖြစ်တတ်တယ်။ Code က `stream_worker.warm()` ကို ပထမ ASR ပြီးမှ ခေါ်ထားတယ် — အဲဒီအစီအစဉ်ကို မပြောင်းပါနဲ့။
- **Subtitle window မပေါ်** → `swiftc` ရှိရမယ် (Xcode CLT); `.cache/bin/SubtitleWindow` ကို `ui.ensure_binary()` က auto compile လုပ်တယ်။
- **Disk/RAM** → model စုစုပေါင်း ~3.3 GB + engine build ~255 MB + venv; RAM 16 GB အကြံပြု (8 GB က Howard + ASR တွဲဖို့ တင်းကျပ်တယ်)။

## ၆။ Repo မှာ ဘာတွေ မတင်ရ

- `.cache/` (models, HF cache, compiled window binary), `third_party/` (VoxNexus source/build), `.venv/` — `.gitignore` က ကာကွယ်ထားပြီးသား။
- Model ဖိုင် သို့မဟုတ် token/key များ commit မလုပ်ပါနဲ့။ Repo က **private** ဖြစ်တယ်။
