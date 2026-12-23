# Myanmar Live Translator — English ⇄ မြန်မာ

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/myanmar-live-translator.svg)](https://pypi.org/project/myanmar-live-translator/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
![Tests: 325 passed](https://img.shields.io/badge/tests-325%20passed-brightgreen.svg)
![Platform: macOS Apple Silicon](https://img.shields.io/badge/platform-macOS%20Apple%20Silicon-black.svg)
[![GUI: Gradio](https://img.shields.io/badge/GUI-Gradio-orange.svg)](http://127.0.0.1:7860)

**English ပြောရင် မြန်မာလို ကြားရ၊ မြန်မာလို ပြောရင် English ကြားရ။**

Mac (Apple Silicon) ပေါ်မှာ locally run တဲ့ real-time speech translation app —
Gradio web GUI + CLI၊ live subtitle၊ speaker / virtual mic / LAN stream ကနေ အသံထွက်၊
အပြင် **🤖 My Robots** (local **Ollama** LLM နဲ့ မြန်မာလို စကားပြောလို့ရတဲ့ mode) နဲ့
**🎭 3D VRM avatar** — TTS အသံနဲ့ တိုက်ဆိုင်တဲ့ lip-sync၊ ခံစားချက် (emotion)၊
mouse နဲ့ ထိရင် LLM က ဇာတ်ကောင်အတိုင်း ပြန်ဖြေတဲ့ poke reaction တွေပါ။

![Myanmar Live Translator — 3D avatar demo](docs/media/demo.gif)

*Demo: idle → thinking → မြန်မာစာတန်း (caption bar) နဲ့ စကားပြော → poke reaction → **Unitree G1** humanoid robot VRM။*

| 🎭 Avatar + မြန်မာစာတန်း | 👆 Poke reaction (LLM ရဲ့ ဇာတ်ကောင်အလိုက် ပြန်စာ) |
|:---:|:---:|
| ![Avatar speaking with caption](docs/media/avatar-caption.png) | ![Poke reaction bubble](docs/media/avatar-poke.png) |
| 🤖 **VRM ဘယ်ဟာမဆို — ဥပမာ Unitree G1 robot** | 👄 **TTS အသံနဲ့ lip-sync** |
| ![Unitree G1 robot avatar](docs/media/unitree-g1.png) | ![Lip-sync frames](docs/media/lipsync.gif) |

**English:** [README.en.md](README.en.md) · **License:** [MIT](LICENSE) · **GUI guide:** [GUI_GUIDE.md](GUI_GUIDE.md) · **Models:** [MODELS_USAGE.md](MODELS_USAGE.md) · [MODELS.md](MODELS.md) · **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) · **Security:** [SECURITY.md](SECURITY.md)

> **Project status:** ကိုယ်ပိုင် **open source (MIT)** project ဖြစ်ပြီး ရှိသလောက် မျှဝေထားတာပါ — support/fix က best-effort ပါ။ GitHub repo က **public** ဖြစ်တဲ့အတွက် clone/fork လုပ်လို့ရပြီး; issue/PR ကို ကြိုဆိုပါတယ်။

### Web GUI

![Myanmar Live Translator — Web GUI](docs/screenshot.png)

---

## 📖 မာတိကာ

| အပိုင်း | ဘာကို ဖတ်ရမလဲ |
|---|---|
| [ဘာကြောင့် ထူးခြားလဲ](#-ဘာကြောင့်-ထူးခြားလဲ-highlights) | တခြား app တွေနဲ့ ကွာခြားချက် ၆ ချက် |
| [ဘယ်လိုနေရာမှာ သုံးလို့ရလဲ](#-ဘယ်လိုနေရာတွေမှာ-သုံးလို့ရလဲ-use-cases) | လေ့လာသူ / creator / မိသားစု / accessibility … |
| [လိုအပ်ချက်များ](#-လိုအပ်ချက်များ-requirements) | macOS, BlackHole, Ollama, Node.js |
| [တစ်ချက်တည်း run](#-တစ်ချက်တည်း-run-quick-start) | `live` / `./start.sh` |
| [ဦးတည်ချက် ၅ မျိုး](#-ဦးတည်ချက်-၅-မျိုး-modes) | ဘယ် mode ကို ဘယ်အခါ ရွေးမလဲ |
| [EN→MY ဘယ်လိုအလုပ်လုပ်လဲ](#-english--မြန်မာ-enmy) | Qwen3-ASR → VoxNexus → Howard TTS |
| [MY→EN ဘယ်လိုအလုပ်လုပ်လဲ](#-မြန်မာ--english-myen) | ASR ၃ မျိုး၊ Translator၊ VAD timing |
| [အသံထွက်ပေါက်](#-အသံထွက်ပေါက်-audio-output) | Stream / Speakers / Virtual mic |
| [Web GUI အသုံးပြုနည်း](#-web-gui-အသုံးပြုနည်း) | Customize, Both, PTT, Write, Diagnostics |
| [🤖 My Robots](#-my-robots) | Ollama LLM နဲ့ မြန်မာလို စကားပြော |
| [🎭 3D Avatar](#-3d-avatar-my-robots) | VRM, lip-sync, poke reaction |
| [BlackHole ပြင်ဆင်ခြင်း](#-သင်ကိုယ်တိုင်-လုပ်ရမယ့်-အရာ-blackhole) | တစ်ကြိမ်တည်း လုပ်ရမယ့် setup |
| [Audio-only stream](#-audio-only-stream) | `--web` LAN အသံ stream |
| [ညှိလို့ရတဲ့ တန်ဖိုးများ](#-ညှိလို့ရတဲ့-တန်ဖိုးများ) | CLI flags အားလုံး |
| [AI Models သွင်းနည်း](#-ai-models-သွင်းနည်း) | Model ဖိုင်တွေ ဘယ်မှာ ရမလဲ |
| [စမ်းသပ်ချက်](#-စမ်းသပ်ချက်-tests) | 325 tests |
| [လုံခြုံမှု](#-လုံခြုံမှု--privacy) | ဘာမှ cloud မတက် |
| [Support / ဆက်သွယ်ရန်](#-လက်ဖက်ရည်တိုက်ရန်-support) | လက်ဖက်ရည်ဖိုး၊ social links |

---

## ✨ ဘာကြောင့် ထူးခြားလဲ (Highlights)

- **လုံးဝ local & private** — ASR၊ ဘာသာပြန်၊ TTS အားလုံး သင့် Mac ပေါ်မှာပဲ run; account မလို၊ cloud မတင်။
  *ဘာကြောင့်လဲ —* model တွေ တစ်ခါ download ပြီးရင် internet မလိုဘဲ အလုပ်လုပ်တယ်; အသံ/စာသား ဘယ်သူ့ဆီမှ မပို့ဘူး။
- **နှစ်ဘက်လုံး** — English ⇄ မြန်မာ live ဘာသာပြန် + **Both Customize** (Mac တစ်လုံးတည်းမှာ EN→MY နဲ့ MY→EN တပြိုင်နက်)။
- **Model ရွေးစရာများ** — မြန်မာ ASR ၃ မျိုး (freococo / Raj / Nara SAR)၊ Translator ၃ မျိုး (VoxNexus-MT / MyanmarTranslator / MyTranslation-300M)၊ အသံ ၃ မျိုး (Nara Mini v1 / Howard / Kokoro) — GUI ထဲက ရွေးလို့ရတယ်။
- **🤖 My Robots** — local Ollama LLM နဲ့ မြန်မာလို စကားပြော (Push-to-talk / Write-to-talk)၊ System prompt + 🎭 Role-play၊ စကားဝိုင်း မှတ်ဉာဏ် (memory)။
- **🎭 3D Avatar** — `.vrm` model ဘယ်ဟာမဆို (anime ဇာတ်ကောင်၊ **Unitree G1** humanoid robot စသည်): TTS အသံနဲ့ lip-sync၊ emotion အမူအရာ၊ လက်ဟန်၊ camera controls၊ poke reaction + LLM ပြန်စာ။
- **တစ်ကြောင်းတည်း** — `./start.sh` (သို့ `live`) နဲ့ GUI ပွင့်; automated test ၃၂၅ ခုနဲ့ pipeline ကို ထိန်းထားတယ်။

---

## 🎯 ဘယ်လိုနေရာတွေမှာ သုံးလို့ရလဲ (Use cases)

### 📚 ဘာသာစကား လေ့လာသူများ

- မြန်မာလိုပြောပြီး English စာသား + အသံ ချက်ချင်းထွက် — speaking / pronunciation လေ့ကျင့်ဖို့။
- English YouTube, podcast, movie ကို မြန်မာစာသား + မြန်မာအသံနဲ့ နားထောင် — listening လေ့ကျင့်ဖို့။
- **Both Customize** — တစ်ဖက်က English ပြော၊ ကိုယ်က မြန်မာလိုပြန်ပြီး စကားပြောလေ့ကျင့်ဖို့။
- **Write-to-talk** — မသိတဲ့ စာသားကို ရိုက်ထည့်ပြီး ဘာသာပြန်/အသံထွက် နားထောင်ဖို့ (mic မလို)။

### 🎬 Video creator / content creator များ

- မြန်မာ voice-over ကို English အသံ + စာသားနဲ့ နိုင်ငံတကာ audience ဆီ ပို့ (BlackHole virtual mic → OBS / recording)။
- TikTok Live / YouTube Live / OmeTV မှာ မြန်မာလိုပြောရင် နိုင်ငံခြားကြည့်သူတွေ English အသံနဲ့ ကြား။
- English video / lecture ကို မြန်မာအသံနဲ့ ပြန်ပြော (dubbing)။
- ညဘက်/တိတ်ဆိတ်ချိန် Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်။

### 🌍 နိုင်ငံတကာနဲ့ ဆက်ဆံရေး

- Zoom / Google Meet / Discord ခေါ်ဆိုမှုမှာ virtual mic ကနေ မြန်မာလိုပြောရင် ဟိုဘက်က English ကြား။
- OmeTV / video chat / client call / interview practice။
- Freelancer နဲ့ online seller၊ ခရီးသွားစဉ် interpreter အဖြစ်။

### 🎓 ပညာရေး / မိသားစု / ကလေးသူငယ်များ

- ဆရာ/ကျူရှင် မြန်မာလိုရှင်းပြပြီး English စာသား/အသံ ထုတ်။
- နိုင်ငံခြားမှာ နေတဲ့ မြန်မာ / မြန်မာမှာ နေတဲ့ နိုင်ငံခြားသားနဲ့ နှစ်ဘက်သုံးဘာသာပြော။
- **ကလေးသူငယ်များ** — နိုင်ငံတကာ video (သီချင်း၊ ကာတွန်း၊ ပညာပေး channel၊ English ပုံပြင်) ကို EN→MY နဲ့ မြန်မာစာသား + မြန်မာအသံနဲ့ ကြည့်နိုင်တာမို့ အင်္ဂလိပ်စာ မတတ်သေးတဲ့ ကလေးတွေလည်း နားလည်နိုင်မယ်။
- ဖတ်တတ်ပြီးသား ကလေးအတွက် floating subtitle window နဲ့ စာဖတ်လေ့ကျင့်နိုင်။
- *ဘာကြောင့် စိတ်ချရလဲ —* account မလို၊ cloud မတက်၊ ကလေးရဲ့ အသံ/ကြည့်တဲ့အကြောင်းအရာ ဘယ်မှ မပို့။

### ♿ Accessibility / နေ့စဉ်ဘဝ

- နားမကြားသူများအတွက် တိုက်ရိုက်စာတန်း (floating subtitle window)။
- စကားပြောရခက်သူ / အသံမထွက်ချင်သူ — Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်စေ။
- အင်္ဂလိပ်စာ မတတ်သူ — မြန်မာလိုပြောပြီး English စာသား/အသံ ရ။

### 💼 အလုပ် / သတင်းအချက်အလက်

- English lecture / webinar / meeting ကို မြန်မာစာသားနဲ့ လိုက်နာ။
- မြန်မာ news / YouTube ကို English အသံနဲ့ နားထောင် (MY→EN)။
- တွေ့ဆုံမေးမြန်းမှု မှတ်တမ်း (ခွင့်ပြုချက်ရှိရင်)။

### 🤖 My Robots (Ollama AI နဲ့ မြန်မာလို စကားပြော)

- Push-to-talk ဖိထားပြီး မြန်မာလိုပြောပါ (သို့) Write-to-talk မှာ စာရိုက်ပါ။
- လမ်းကြောင်း — မြန်မာ ASR → MY→EN ဘာသာပြန် → **Ollama model** (`bonsai-2:4b` စသည်၊ think mode မပါ) → EN→MY ဘာသာပြန် → မြန်မာအသံ။
- *ဘာကြောင့်လဲ —* ကိုယ်ပိုင် Mac ပေါ်မှာပဲ run တဲ့ မြန်မာလို ပြောလို့ရတဲ့ AI assistant / စကားပြောလေ့ကျင့်ဖော်။

### 🔒 ကိုယ်ပိုင်လုံခြုံမှု / offline

- Audio နဲ့ စာသား cloud မတက် (local ပဲ) → အလုပ်၊ ဆေးဘက်ဆိုင်ရာ၊ ဥပဒေရေးရာ စကားဝိုင်းတွေအတွက် စိတ်ချရ။
- Model download ပြီးရင် internet မလိုဘဲ run။
- LAN stream (`:8765`) နဲ့ ဖုန်း/တခြားစက်က နားထောင်။

---

## 🧰 လိုအပ်ချက်များ (Requirements)

| လိုအပ်ချက် | ဘာကြောင့်လဲ |
|---|---|
| macOS 13.5+ (Apple Silicon / arm64)၊ RAM 16 GB အကြံပြု | MLX / ONNX model တွေ Apple Silicon အတွက် ချိန်ထားတယ်; Both Customize မှာ model ၆ ခု တစ်ပြိုင်နက် တင်ရလို့ RAM များတယ် |
| Disk ~6 GB လွတ် | Model weights တွေ အားလုံး ပေါင်းထားတဲ့ ပမာဏ |
| Python 3.11+၊ `ffmpeg`၊ Xcode CLT (`swiftc`) | Python packages; အသံ speed (`atempo`) နဲ့ format ပြောင်း; floating subtitle window ကို Swift နဲ့ compile |
| [BlackHole](https://existential.audio/blackhole/) 2ch (နဲ့ 16ch) | System audio ဖမ်းဖို့ + virtual mic output ဖို့ (နှစ်ခုလုံးသုံးရင် device နှစ်ခု လို) |
| **ရွေးချယ်နိုင် —** [Ollama](https://ollama.com) | 🤖 My Robots အတွက် (`ollama pull bonsai-2:4b` — သို့ GUI မှာ ရွေးထားတဲ့ chat model) |
| **ရွေးချယ်နိုင် —** Node.js 20+ / `npm` | 🎭 3D Avatar viewer (`avatar/`) ကို `avatar/dist` အဖြစ် build ဖို့ပဲ; မရှိလည်း ကျန်အားလုံး အလုပ်လုပ်တယ် |
| **ရွေးချယ်နိုင် —** `.vrm` model ဖိုင် | Avatar ပြဖို့; repo ထဲ မပါဘူး — `<workspace>/.cache/avatar/` ထဲ ထည့်ရမယ် |

---

## 🚀 တစ်ချက်တည်း run (Quick start)

```bash
live
```

တစ်ကြိမ်တည်း install လုပ်ထားပြီးသားဆိုတော့ နေရာမရွေး terminal ကနေ **`live`** လို့ ရိုက်ရုံပဲ — GUI ပွင့်လာမယ် (`http://127.0.0.1:7860`)။

*ဘာကြောင့်လဲ —* `live` ဆိုတာ `start.sh` ကို ချိတ်ထားတဲ့ symlink လေးပဲ; project folder ကို သွားစရာ မလိုဘူး။

အရင်က `./start.sh` နဲ့ သုံးခဲ့ရင် ဒီတစ်ကြောင်းနဲ့ `live` command ကို ထည့်နိုင်တယ်:

```bash
cd myanmar-live-translator
./start.sh --install     # ~/.local/bin/live → start.sh (symlink)
./start.sh --uninstall   # ပြန်ဖျက်ချင်ရင်
```

Install လုပ်ပြီးရင် ဘယ် folder ကနေမဆို:

```bash
live                              # GUI ဖွင့်
live --direction my2en            # flag ပါရင် CLI mode အလိုလို
live --list-devices               # audio device စာရင်း
live --help
```

Project folder ထဲကနေ `./start.sh` နဲ့လည်း ပုံမှန်အတိုင်း ရေးလို့ရတယ် — script က ကိုယ့်လမ်းကိုယ် ရှာတယ်။

```bash
./start.sh --direction my2en       # flag ပါရင် CLI mode အလိုအလျောက် ပြောင်းတယ်
./start.sh --list-devices          # audio device စာရင်း
./start.sh --cli --source mic      # CLI မှန်း သေချာချင်ရင် --cli
./start.sh --setup                 # ပထမအကြိမ်: venv + Python packages တစ်ခါတည်း ထည့်
./start.sh --help
```

**ပထမဆုံးအကြိမ် အစီအစဉ်**

1. `./start.sh --setup` — Python venv နဲ့ packages တင်တယ်။
2. Model weights ကို [MODELS.md](MODELS.md) အတိုင်း သွင်းတယ်။
3. `./start.sh` (သို့ `live`) — GUI ပွင့်တယ်။

> ⚠️ `--setup` က Python packages ပဲ တင်ပေးတယ် — **model weights တွေ မဟုတ်ဘူး** (gated model ပါလို့)။
> Run မလုပ်ခင် venv, လိုအပ်တဲ့ package တွေနဲ့ ffmpeg ရှိမရှိ ကြိုစစ်ပြီး မရှိရင် လုပ်ရမယ့်အရာကို တိုက်ရိုက်ပြောပေးတယ်။

> 📦 **PyPI:** `pip install myanmar-live-translator` (သို့ `uv tool install myanmar-live-translator`) နဲ့ Python core + CLI ကို install လုပ်နိုင်ပါတယ် — model weights, `avatar/` viewer, `run.sh` / `live` launcher, floating subtitle window တွေ **မပါ**ပါ။ Full app အတွက် အပေါ်က git clone + `./start.sh` နည်းကို သုံးပါ။

Model weights တွေက ဒီ repo ထဲ မပါဘူး (`.cache/`, `third_party/`, `.venv/` က git-ignored)။
ဘယ် model က ဘယ် mode / ဘယ် pipeline အဆင့် / ဘယ် code ဖိုင်မှာ သုံးထားလဲဆိုတာ [MODELS_USAGE.md](MODELS_USAGE.md) မှာ ကြည့်ပါ။

---

## 🧭 ဦးတည်ချက် ၅ မျိုး (Modes)

GUI ရဲ့ **Direction** မှာ ရွေးနိုင်တဲ့ mode တွေက ဒီလိုပါ — control တွေ၊ flow တူတူပဲ; ကွာတာက model တွေနဲ့ output ရွေးချယ်စရာပဲ။

| Mode | လုပ်တာ | ဘယ်အခါ သုံးမလဲ |
|---|---|---|
| **English → မြန်မာ** | System audio / mic က English ကို ဖမ်း → မြန်မာစာသား + မြန်မာအသံ | English video/meeting/lecture ကို မြန်မာလို နားထောင်ချင်ရင် |
| **မြန်မာ → English** | Mic / system audio က မြန်မာကို ဖမ်း → English စာသား + English အသံ | မြန်မာလိုပြောပြီး နိုင်ငံခြားသားကို English ကြားစေချင်ရင် |
| **🧩 Customize Models** | ဘာသာစကား input (၃၀) → output (၃၃) နဲ့ ASR / Translator / TTS ကို ကိုယ်တိုင် ရွေး | English ⇄ မြန်မာ မဟုတ်တဲ့ ဘာသာစကား သို့ model အသစ်တွေ စမ်းချင်ရင် |
| **🔀 Both Customize** | EN→MY နဲ့ MY→EN ကို တစ်ပြိုင်နက် run | OmeTV / Meet / Facebook မှာ နှစ်ဘက်လုံး ဘာသာပြန်ပြီး စကားပြောရင် |
| **🤖 My Robots** | မြန်မာလို ပြော → Ollama LLM ဖြေ → မြန်မာအသံ (+ 🎭 3D avatar) | AI နဲ့ မြန်မာလို စကားပြောချင်ရင် |

---

## 🇬🇧→🇲🇲 English → မြန်မာ (EN→MY)

**Pipeline:** System audio (BlackHole 2ch — Multi-Output Device ကနေ ယူ) → **Qwen3-ASR-0.6B** (MLX) → **VoxNexus-MT-0.6B** (GGUF) → စာသား (terminal + floating AppKit window) → **Howard-0.6B** TTS → LAN stream / speakers / virtual mic။

**အဆင့်တစ်ဆင့်**

1. **Capture** — System audio (BlackHole 2ch) သို့ Microphone ကို ဖမ်းတယ်။
   System audio က စက်ထဲက ထွက်နေတဲ့ အသံအားလုံးကို ဖမ်းတာမို့ Chrome ပဲမဟုတ်ဘဲ VLC, QuickTime စတဲ့ player တွေနဲ့ ဖွင့်ထားတာလည်း ရတယ်။
2. **VAD** — အသံတန်ဖိုး (threshold) နဲ့ နောက်ခံဆူညံသံကို နှိုင်းပြီး စကားပြောနေတဲ့အပိုင်းကို ခွဲထုတ်တယ်။
   `--silence-ms` (default 350 ms) လောက် တိတ်သွားရင် စာကြောင်းပြတ်တယ်လို့ သတ်မှတ်တယ်; `--overlap-ms` (400 ms) နဲ့ စာလုံးပြတ်မသွားအောင် ထပ်ထားတယ်; `--chunk-max` (4.0 s) က တစ်ကြောင်းအရှည်ဆုံး။
3. **ASR** — Qwen3-ASR-0.6B (MLX) က English အသံကို စာသားပြောင်းတယ်။
4. **Translate** — VoxNexus-MT-0.6B GGUF ကို တစ် process တည်း ဖွင့်ထားပြီး စာကြောင်းလိုက် stdin/stdout နဲ့ ပို့တယ် — ပထမအကြိမ် model load ~၆ စက္ကန့်၊ နောက်စာကြောင်းတွေ ~၀.၀၆ စက္ကန့်။
   *ဘာကြောင့်လဲ —* process တစ်ခုတည်း ဆက်ဖွင့်ထားတာက စာကြောင်းတိုင်း model ပြန်တင်စရာ မလိုအောင်။
5. **ပြသ** — Terminal နဲ့ floating subtitle window (mouse နဲ့ ဆွဲရွှေ့လို့ရ)။ `--no-window` ပေးရင် terminal ပဲ။
6. **TTS + output** — Howard-0.6B (MLX) က မြန်မာအသံထုတ်ပြီး ရွေးထားတဲ့ output (Browser Stream / Speakers / Virtual mic) ဆီ ပို့တယ်။

**ဘာကြောင့် ဒီလို လုပ်ထားလဲ**

- **Model အရင်တင်၊ ပြီးမှ capture စ** — Start နှိပ်ပြီးရင် Translator → ASR → TTS ကို အရင်တင်ပြီးမှ capture စတယ် (ပထမအကြိမ် ~20–40 s ကြာနိုင်တယ်)။ ဒါကြောင့် ပထမဆုံးစာကြောင်းတွေကတည်းက ဘာသာပြန်ပြီး အသံထွက်ပါတယ်။
- **စာကြောင်းအဆုံး `သည်` → `ပါတယ်`** — ဘာသာပြန်စာကြောင်း အဆုံးက `သည်` (ဥပမာ `...သည်။` သို့ `...သည်`) ကို `ပါတယ်` အလိုအလျောက် အစားထိုးပေးတယ် (စာသား၊ floating subtitle နဲ့ TTS အားလုံးမှာ)။ *ဘာကြောင့်လဲ —* စာဖတ်သံမဟုတ်ဘဲ နားထောင်ရ ပိုနွေးထွေးတယ်။ စာကြောင်းအလယ်က `သည်`၊ `သည်း`/`သည့်` တို့ကို မထိဘူး။
- **Browser Stream မှာ default က စာသားပဲ — အသံမပါဘူး** — စာသားပဲ လိုရင် Audio output ဘာမှ မခြစ်ထားပါနဲ့; အသံလိုရင် Browser Stream (default) ခြစ်ပါ (သို့ Speakers / Virtual mic)။
- **Audio-only LAN stream လိုရင် `--web`** — Chrome မှာ အသံဖွင့်ထားတုန်း **system audio ကို ဖမ်းပြီး English → မြန်မာ စာသားကို terminal နဲ့ floating window မှာ ပြပေးတယ်**။ အသေးစိတ် [Audio-only stream](#-audio-only-stream) မှာ။

**CLI ဥပမာများ**

```bash
./run.sh --source blackhole            # BlackHole ကနေ ဖမ်း → English + မြန်မာ
./run.sh --source mic                  # BlackHole မရှိသေးရင် mic နဲ့ စမ်း
./run.sh --source mic --no-asr         # model မတင်ဘဲ capture/VAD ပဲ စမ်း
./run.sh --source file --file /path/to/clip.wav   # အသံဖိုင်နဲ့ စမ်း
./run.sh --source blackhole --no-window           # terminal ပဲ
./run.sh --source blackhole --english-only        # English စာသားပဲ
./run.sh --source blackhole --web                 # + LAN audio stream
```

ရပ်ချင်ရင် `Ctrl+C` နှိပ်ပါ။ ထွက်လာမယ့် ပုံစံ:

```
[00:38:23] EN: The father looked at the watch and said, "Take it to the market."
[00:38:23] MY: ဖခင်က နာရီကိုကြည့်ပြီး "ဒါကို ဈေးကို ယူသွားပါ" ဟု ပြောလိုက်သည်။
```

---

## 🇲🇲→🇬🇧 မြန်မာ → English (MY→EN)

**Pipeline:** Mic (သို့) system audio → **ASR (MY)** → **Translator** → **Kokoro-82M TTS `am_liam`** → English စာသား + English အသံ။

GUI မှာ **Direction → မြန်မာ → English** ရွေး (သို့ CLI မှာ `--direction my2en`) ပါ။ ဒီ mode မှာ EN→MY model တွေ မတင်ဘူး — *ဘာကြောင့်လဲ —* RAM သက်သာအောင်။

### ၁။ ASR — မြန်မာအသံကို စာသားပြောင်းတဲ့ model ၃ မျိုး

| Model | ရွေးနည်း | သဘောထား | ဘယ်အခါ သုံးမလဲ |
|---|---|---|---|
| **freococo/myanmar_asr** (default) | GUI dropdown / CLI default | 23.8M Conformer, 95 MB, CPU မှာ 3 စက္ကန့်အသံကို ~10–30 ms | အမြန်ဆုံး — live conversation / OmeTV အတွက် |
| **Raj-0.6B** (MLX streaming ASR) | `MY_ASR=raj ./run.sh ...` | စကားပြောနေစဉ် stable text ကနေ စာကြောင်းပြည့်/clause ဖြတ်ပြီး ထုတ်တယ် (settle 1.5 s) | အရင်က default; streaming partial လိုရင် |
| **Nara SAR** (YeeNyunn/nara-sar — omniASR-CTC-300M fine-tune) | GUI: **Customize Models / Both Customize** က ASR dropdown မှာ **Nara SAR — မြန်မာ + English (ONNX CPU)** / CLI: `MY_ASR=nara_sar ./run.sh ...` | မြန်မာ + English + ရောနှောစကား; ONNX CPU INT8 + character LM beam decoder; utterance-level | တိကျမှု ပိုလိုရင် (နှေးတယ်) |

**freococo အကြောင်း**

- Output က syllable-spaced ဖြစ်လို့ `pyidaungsu` နဲ့ စကားလုံးပြန်ခွဲပြီးမှ ဘာသာပြန်တယ်။ *ဘာကြောင့်လဲ —* syllable အတိုင်း ဘာသာပြန်ရင် အဓိပ္ပာယ် မထွက်လို့။
- freococo က partial decode တွေမှာ အရင် syllable တွေ ပြောင်းတတ်လို့ စကားပြောနေစဉ် မထုတ်ဘူး — စကားရပ် 0.8 s ငြိမ်ရင် utterance ပြီးတယ်လို့ သတ်မှတ်ပြီး အဲဒီတစ်ကြောင်းလုံးကို တစ်ခါတည်း ဘာသာပြန်/ပြောတယ်။
- Pause မရှိတဲ့ ဆက်တိုက်မိန့်ခွန်းကို **12 s** မှာ အတင်းဖြတ်တယ်။ *ဘာကြောင့်လဲ —* စာကြောင်း မဆုံးဘဲ ထာဝရ စုနေတာ မဖြစ်အောင်။

**Nara SAR အကြောင်း**

- Utterance-level model ဖြစ်လို့ စကားပြောနေစဉ် partial စာသားကို ~၁ စက္ကန့်တစ်ခါ background မှာ ပြန် decode လုပ်ပြီး ပြပေးတယ် — **ပြသဖို့သာ**။
  *ဘာကြောင့်လဲ —* partial decode စာသားက နောက် decode မှာ ပြောင်းတတ်လို့ စကားပြောနေစဉ် ဘာသာပြန်မထုတ်ဘူး (အသံနှစ်ခါထွက်တာ/စာတန်းပျောက်တာ မဖြစ်အောင်)။
- စကားရပ် **0.6 s** ငြိမ်တာနဲ့ utterance ပြီးတယ်လို့ သတ်မှတ်ပြီး စာကြောင်းလုံးကို decode/ဘာသာပြန်တယ် (3 စက္ကန့်စကားသံကို ~0.2 s၊ 9.5 စက္ကန့်ကို ~0.7 s — freococo ထက် ပိုမှန်ပေမယ့် နှေးတယ်)။
- စာကြောင်းတွေကြားမှာ ~၁ စက္ကန့်လောက် ရပ်ပြီးပြောရင် စာကြောင်းတစ်ကြောင်းချင်းစီ ပြောပြီးတာနဲ့ ~0.3 စက္ကန့်အတွင်း ဘာသာပြန်ထွက်တယ်။

**Utterance အပိုင်းဖြတ်တာ အနှစ်ချုပ်**

| ASR | ငြိမ်ရမယ့်အချိန် | ထုတ်ပုံ |
|---|---|---|
| Nara SAR | 0.6 s | စာကြောင်းလုံး decode → ဘာသာပြန် |
| freococo / အခြား | 0.8 s | တစ်ကြောင်းလုံး တစ်ခါတည်း ဘာသာပြန်/ပြော |
| Raj | settle 1.5 s | stable text ကနေ clause/စာကြောင်းပြည့် ဖြတ် |
| အားလုံး | pause မရှိရင် 12 s | အတင်းဖြတ် |

### ၂။ Translator — မြန်မာ → English

| Model | ရွေးနည်း | မှတ်ချက် |
|---|---|---|
| **VoxNexus-MT-0.6B GGUF** (default) | default | `mya_Mymr → eng_Latn` — EN→MY မှာ သုံးတဲ့ model ပဲ |
| **MyanmarTranslator-210M-Pro** | `MY_TRANSLATOR=myanmar ./run.sh ...` | အရင် default |
| **MyTranslation-300M-Base** | GUI dropdown | EN ↔ MY သာ (MPS) |

### ၃။ အသံနဲ့ ရပ်ခြင်း

- English စာကြောင်းကို clause အလိုက် ခွဲပြီး **Kokoro streaming** နဲ့ ထုတ်တယ် — စာကြောင်းတစ်ခုလုံး ပြီးမစောင့်ဘဲ အသံ စထွက်တယ်။
- ဆူညံသံများလို့ pause မဖမ်းနိုင်ရင် **transcript 3 s မပြောင်းတာ** ကို fallback သုံးတယ်။
- **■ Stop** နှိပ်ရင် ချက်ချင်းရပ်တယ် — queue ထဲက အသံတွေ လွှင့်ပစ်ပြီး ဖွင့်နေတဲ့ sentence ကို abort လုပ်တယ်။

### ၄။ Audio output

အသံကို **Off / Browser Stream (LAN page) / Speakers (Mac speaker, AirPods, BlackHole virtual mic) / Both** ကနေ ရွေးလို့ရတယ် —

- OmeTV / OBS အတွက် → **BlackHole virtual mic**
- YouTube မြန်မာဗီဒီယိုကို English အသံနဲ့ နားထောင်ရင် → **MacBook Air Speakers / AirPods**
- အသေးစိတ် [အသံထွက်ပေါက်](#-အသံထွက်ပေါက်-audio-output) မှာ။

### ၅။ CLI ဥပမာများ

```bash
./run.sh --direction my2en                 # mic → English voice → BlackHole (virtual mic)
./run.sh --direction my2en --source blackhole --virtual-device "BlackHole 16ch"   # system audio → English → BH 16ch
./run.sh --direction my2en --web           # + LAN English audio stream (Kokoro)
./run.sh --direction my2en --english-only  # မြန်မာ transcript ပဲ (English မပြန်)
./run.sh --direction my2en --no-window     # terminal only
./run.sh --direction my2en --source file --file ../.cache/models/assets/voice-reference.wav   # smoke test
```

### ၆။ System audio source (MY→EN) — BlackHole 16ch လိုတာ ဘာကြောင့်လဲ

BlackHole 2ch တစ်ခုတည်းကို input ရော output ရော မသုံးနိုင်ပါ (feedback + PortAudio error)။

ဒါကြောင့် —

1. `brew install --cask blackhole-16ch` နဲ့ BlackHole 16ch ထပ်တင်ပါ။
2. System audio output ကို Multi-Output (**Speakers + BlackHole 2ch**) ထားပါ။
3. GUI မှာ Source = **System audio (BlackHole)**၊ Audio output = **Speakers** (သို့ Both)၊ Output device = **BlackHole 16ch** ရွေးပါ။
4. OmeTV/OBS ရဲ့ mic ကို **BlackHole 16ch** ရွေးပါ။

YouTube မြန်မာဗီဒီယိုကို English အသံနဲ့ နားထောင်ချင်ရင် Output device = **MacBook Air Speakers / AirPods** ရွေးပါ (သို့ Browser Stream ရွေးပြီး ဖုန်း/တခြားစက်မှာ နားထောင်ပါ)။
Mic source အတွက်တော့ BlackHole 2ch တစ်ခုတည်းနဲ့ ရပြီးသား။

**စမ်းသပ်ရန်:** OmeTV/OBS (သို့ browser mic test) ရဲ့ microphone ကို **BlackHole 2ch** ရွေးထားပြီး `./run.sh --direction my2en` ကို run ပါ။ မြန်မာလိုပြောရင် terminal မှာ `MY:` (partial) နဲ့ `EN:` စာသားထွက်ပြီး English အသံက BlackHole 2ch ကနေ ထွက်လာမယ်။

---

## 🔊 အသံထွက်ပေါက် (Audio output)

Options ထဲက **Audio output** က checkbox ဖြစ်လို့ လိုချင်တာ **အားလုံး အမှန်ခြစ်**နိုင်တယ် (ဥပမာ Stream + Speakers + Virtual mic)။ ဘာမှ မခြစ်ရင် စာသားပဲ၊ TTS မတင်။

| ရွေးချယ်စရာ | လုပ်တာ | မှတ်ချက် |
|---|---|---|
| **Browser Stream (LAN page)** | **default** — TTS အသံကို `/pcm` LAN page ကနေ နားထောင် (`http://<Mac-IP>:8765/`) | MY→EN မှာ page က English စာသားကို အကြီး၊ မြန်မာစာသားကို အသေးနဲ့ ပြတယ် |
| **Speakers / Device** | Mac ရဲ့ output device ကနေ တိုက်ရိုက်ထုတ် (MacBook Air Speakers, AirPods, Bluetooth speaker စသည်) | Dropdown မှာ Auto = system default output; 🔄 refresh နှိပ်ရင် အသစ်ထိုးထားတဲ့ device ပေါ်လာမယ် |
| **🎙 Virtual mic (BlackHole)** | TTS အသံကို BlackHole (virtual mic) ထဲ ပို့ပြီး OmeTV / OBS / Zoom စတဲ့ app တွေရဲ့ **microphone အဖြစ်** သုံး | EN→MY · Customize · MY→EN အားလုံးမှာ ရ; BlackHole 2ch/16ch ပဲ ပြ; System audio (BlackHole) source အတွက် input သုံးနေတဲ့ device ကို ဖယ်ထားပြီး BlackHole 16ch ကို ရွေးပေးတယ် (input နဲ့ output မတူရ) |

**ဘာကြောင့် ဒီလို လုပ်ထားလဲ**

- **Both option မလိုတော့ဘူး** — Stream နဲ့ Speakers (နဲ့ Virtual mic) ကို တစ်ခါတည်း ခြစ်လို့ရတယ်။
- **Speakers / Device list မှာ BlackHole/Multi-Output ကို ရည်ရွယ်ချက်ရှိရှိ ဖယ်ထားတယ်** — TTS အသံ ပြန်ဖမ်းမိတာ မဖြစ်ရအောင်။
- **Settings သိမ်း** — ရွေးထားတဲ့ checkbox နဲ့ device တွေကို `.cache/output_settings.json` မှာ အလိုအလျောက် သိမ်းထားလို့ page reload / app restart လုပ်လည်း အတိုင်း ပြန်ပေါ်တယ် (ဖိုင်မရှိရင် default = Browser Stream, Auto)။
- **🔄 Refresh device list (mic + output)** button — AirPods/Bluetooth/mic အသစ်ထိုးပြီး စာရင်း မပြင်ရင် နှိပ်ပါ (mic/speaker/virtual dropdown တစ်ခုချင်းစီမှာလည်း refresh button ရှိတယ်)။
- **TTS speed slider** က Browser Stream အတွက်ပဲ (Speakers က natural speed)။

**LAN stream (Browser Stream)**

- Audio stream ဖွင့်ထားရင် LAN device အတွက် URL (`http://<Mac-IP>:8765/`) ကို page မှာ ပြပေးမယ်။
- LAN page ဖွင့်လိုက်တာနဲ့ အသံကို auto-play စမ်းမယ် (ခလုတ် မပါ) — browser က autoplay တားထားရင် မျက်နှာပြင်ကို တစ်ချက်တို့ရုံနဲ့ စဖွင့်မယ်။ စာသားက screen အလယ်မှာ ပြမယ်။
- ဖုန်း screen မပိတ်အောင် wake lock ထိန်းထားပြီး Mac ဘက်မှာ session run နေစဉ် `caffeinate` နဲ့ နိုးနေစေမယ် (screen ပိတ်လည်း အသံ stream ဆက်ရမယ်)။

**Microphone**

**Microphone** ရွေးရင် mic input dropdown ပေါ်လာမယ် — `Auto (system default input)` ဒါမှမဟုတ် စက်မှာ ရှိတဲ့ mic တစ်ခုခု (iPhone Microphone, MacBook Air Microphone စသည်) ကို ရွေးလို့ရတယ်။

**ဘာသာပြန်ပိတ်တဲ့ checkbox**

Options ထဲမှာ ဘာသာပြန်ပိတ်တဲ့ checkbox (EN→MY: **English only**, MY→EN: **မြန်မာစာသားပဲ ပြ**) နဲ့ **Floating subtitle window** ရွေးလို့ရတယ်။

---

## 💻 Web GUI အသုံးပြုနည်း

**Gradio web UI** (browser ကနေ Start/Stop, live subtitle, options အားလုံး) — အဆင့်လိုက် အကျဉ်းချုပ် လမ်းညွှန်ချက်ကို **[GUI_GUIDE.md](GUI_GUIDE.md)** မှာ ကြည့်နိုင်ပါတယ်:

```bash
./run.sh --gui
```

`http://127.0.0.1:7860/` ဖွင့်လာမယ် — **Direction** (English → မြန်မာ / မြန်မာ → English / **🧩 Customize Models** / **🔀 Both Customize** / **🤖 My Robots**) ရွေး၊ **Source** (**System audio / BlackHole**, **Microphone**) ရွေး၊ **▶ Start** နှိပ်။

Run နေစဉ် button က **■ Stop** ဖြစ်သွားမယ် (toggle button တစ်ခုတည်း) — ပြန်နှိပ်ရင် ရပ်မယ်။

**UI ရှင်းရှင်းလင်းလင်းထားတာ**

- အသုံးပြုနည်း/ရှင်းလင်းချက် စာတွေကို ပုံမှန်အခါ ဖျောက်ထားတယ် — အပေါ်က **📖 အသုံးပြုနည်း / Help ပြရန်** button ကို နှိပ်မှ mode ရှင်းလင်းချက်နဲ့ Setup guide ပေါ်လာမယ်၊ ပြန်နှိပ်ရင် (`✖ အသုံးပြုနည်း ပိတ်ရန်`) ပြန်ပိတ်မယ်။
- Dropdown/checkbox တွေရဲ့ label တွေကိုလည်း တိုတိုပဲ ထားထားတယ်။
- *ဘာကြောင့်လဲ —* ရွေးစရာ များတဲ့ screen ကို ဖတ်ရ မရှုပ်အောင်။

**Direction နှစ်ခုလုံးမှာ controls နဲ့ flow တူတူပဲ** — ကွာတာက model တွေနဲ့ output choices ပဲ။
Speakers / Device dropdown က MacBook Air Speakers / AirPods စတဲ့ real output တွေပဲ (Auto အပါ) ပြပြီး Virtual mic dropdown က BlackHole device တွေပဲ (2ch/16ch) ပြမယ်; System audio (BlackHole) source အတွက် input သုံးနေတဲ့ device ကို virtual list ကနေ ဖယ်ထားတယ်။ စတင်ရင် Raj → MyanmarTranslator → Kokoro တင်ပြီး ခြစ်ထားတဲ့ output အားလုံးဆီ English အသံ ပို့မယ်။

### 🧩 Customize Models

**ရွေးရမယ့် အစီအစဉ်**

1. **Input language** — အသံ/မူရင်း ဘာသာစကား (မြန်မာ + Qwen3 ရဲ့ ဘာသာစကား ၃၀)
2. **Output language** — ထွက်လာမယ့် ဘာသာစကား (VoxNexus ရဲ့ ဘာသာစကား ၃၃ မျိုး)
3. ပြီးမှ အဲ့ဒီဘာသာစကားတွေကို လုပ်နိုင်တဲ့ model တွေပဲ dropdown မှာ ပေါ်မယ်။

*ဘာကြောင့်လဲ —* မလုပ်နိုင်တဲ့ model ကို ရွေးမိပြီး error မတက်အောင် ဘာသာစကားနဲ့ ကိုက်တာတွေပဲ ပြလို့။

**Model စာရင်း**

| အဆင့် | Model | ဘာသာစကား / မှတ်ချက် |
|---|---|---|
| **ASR** | `Qwen3-ASR-0.6B` | ဘာသာစကား ၃၀ (မြန်မာ မပါ) |
| | `freococo/myanmar_asr` | မြန်မာ သာ |
| | `Raj-0.6B` | မြန်မာ + English |
| | `Nara SAR` | မြန်မာ + English — YeeNyunn/nara-sar, ONNX CPU, utterance-level |
| **Translator** | `VoxNexus-MT-0.6B` | ဘာသာစကား ၃၃ မျိုး many-to-many |
| | `MyanmarTranslator-210M-Pro` | EN ↔ MY သာ |
| | `MyTranslation-300M-Base` | EN ↔ MY သာ — freococo/MyTranslation_300M_Base, MPS |
| | Off | ဘာသာမပြန် |
| **TTS** | `Howard 0.6B` | မြန်မာအသံ |
| | `Kokoro-82M am_liam` | English အသံ |
| | `Nara Mini v1 shoon` | မြန်မာ + English အသံ — YeeNyunn/nara-mini-v1, local ONNX CPU, voice shoon တစ်မျိုးပဲ |
| | Off | အသံမထုတ် |

**အထူးအခြေအနေများ**

- **ဘာသာစကားတူရွေးရင်** (ဥပမာ English → English / မြန်မာ → မြန်မာ) — Translator မလိုဘဲ ("မလိုပါ (ဘာသာတူ)") TTS က မူရင်းစာသားကို ဖတ်မယ်။
- **TTS voice က Output language နဲ့ မကိုက်ရင်** — note မှာ သတိပေးချက် ပြမယ် (Output = English ဆိုရင် Kokoro၊ မြန်မာ ဆိုရင် Howard ကို အလိုအလျောက် ရွေးပေးတယ်; ကိုယ်တိုင် ရွေးထားတဲ့ voice ကို မပြောင်းဘူး)။
- **Translator = Off** — ဘာသာမပြန်ဘဲ စာသားပဲ ပြမယ် (အသံမထုတ်)။
- **Output box နှစ်ခုရဲ့ label** — ရွေးထားတဲ့ ဘာသာစကားအတိုင်း ပြောင်းတယ် (ဥပမာ English → Japanese ဆိုရင် အပေါ် English၊ အောက် Japanese)။
- **သိမ်းဆည်းခြင်း** — နောက်ဆုံးရွေးထားတဲ့ ဘာသာစကား + model တွေကို `.cache/custom_models.json` မှာ သိမ်းထားလို့ page reload / app restart လုပ်လည်း ပြန်ရွေးစရာ မလိုဘူး (အရင် format နဲ့ သိမ်းထားတာလည်း အလိုအလျောက် ပြောင်းပေးတယ်)။
- **ချက်ချင်း save** — ရွေးချယ်မှုတစ်ခုခု ပြောင်းတိုင်း (ဘာသာစကား · ASR · Translator · TTS · Customize ကို ရွေးတာနဲ့) Start မနှိပ်ရဘဲ ချက်ချင်း save ဖြစ်တယ်။ ဥပမာ TTS ကို `Nara Mini v1 shoon` ရွေးပြီး ပြန်ထွက်လိုက်လည်း နောက်တစ်ခါ ဝင်တဲ့အခါ Nara ပဲ ပြန်ပေါ်တယ်။

### 🔀 Both Customize

**EN→MY နဲ့ MY→EN ကို စက်တစ်လုံးတည်းမှာ တပြိုင်တည်း** run မယ် — OmeTV / Google Meet / Facebook မှာ English ပြောတဲ့သူနဲ့ စကားပြောရာမှာ ကိုယ်က မြန်မာလိုပြောရင် ဟိုဘက်က English ကြားမယ်၊ ဟိုဘက်က English ပြောရင် ကိုယ် မြန်မာလို ကြားမယ်။

*ဘာကြောင့် နှစ်ဖက်လုံး တစ်ပြိုင်နက် ရလဲ —* ဦးတည်ချက်တစ်ခုစီမှာ translator/TTS instance သီးခြားစီသုံးလို့ တစ်ဖက်ကို တစ်ဖက် စောင့်မနေရဘူး။

**လမ်းကြောင်း**

- **EN→MY** — System audio (BlackHole 2ch — Multi-Output Device ကနေ ယူ) → Qwen3-ASR → Translator → TTS → **Speaker / Output device** (AirPods / Headphone ရွေးပါ)။
- **MY→EN** — **Microphone** (ရွေးထားတဲ့ mic) → freococo / Raj / Nara SAR → Translator → TTS → **Virtual mic** (BlackHole 16ch — OmeTV/Meet/Facebook ရဲ့ Microphone ကို ဒီ device ရွေးပါ)။

**Model ရွေးချယ်စရာများ**

| ဦးတည်ချက် | ASR | Translator | TTS | Default |
|---|---|---|---|---|
| **EN→MY** | Qwen3-ASR-0.6B တစ်မျိုးတည်း (နောက်ပိုင်း model အသစ်ရှိလာရင် dropdown မှာ ထပ်ပေါ်မယ်) | VoxNexus / MyanmarTranslator / MyTranslation-300M | Howard / Nara / Off | `Qwen3-ASR → MyTranslation-300M-Base → Nara Mini v1` |
| **MY→EN** | freococo / Raj / Nara SAR | VoxNexus / MyanmarTranslator / MyTranslation-300M | Kokoro / Nara / Off | `freococo → MyanmarTranslator-210M-Pro → Kokoro-82M` |

**အသုံးပြုပုံ**

- Both mode မှာ Audio output checkbox တွေနဲ့ Source radio ကို ဖျောက်ထားပြီး mic / speaker / virtual device dropdown တွေကို အမြဲ ရွေးလို့ရတယ် (speaker dropdown မှာ AirPods/Headphone ရွေးပါ)။
- History မှာ စာကြောင်းတိုင်း `[en2my]` / `[my2en]` လို့ တပ်ပြပြီး status က `EN→MY: … · MY→EN: …` နှစ်ဖက်လုံး ပြမယ်။
- စာသား box တွေကို **နှစ်စုံ** ပြမယ် —
  - **🔊 သူများပြောတာ (EN→MY)**: English မူရင်း → မြန်မာ ဘာသာပြန်
  - **🎤 ကိုယ်ပြောတာ (MY→EN)**: မြန်မာ မူရင်း → English ဘာသာပြန်
- Options မှာ **Floating subtitle window** ခြစ်ထားရင် floating subtitle window **နှစ်ခု** ပေါ်မယ် (EN→MY window က အောက်မှာ၊ MY→EN window က အပေါ်မှာ ရွှေ့ထားပြီး တစ်ခုနဲ့တစ်ခု မထပ်အောင် လုပ်ထားတယ်; နှစ်ခုလုံးကို mouse နဲ့ ဆွဲရွှေ့လို့ရတယ်)။
- ရွေးထားတဲ့ model နဲ့ device တွေကို `.cache/both_models.json` / `.cache/both_routing.json` မှာ အလိုအလျောက် သိမ်းထားတယ်။

**⚠️ သတိထားရမယ့်အချက်**

- **နားကြပ်သုံးပါ (AirPods)** — EN→MY မြန်မာအသံကို speaker ကနေ ထုတ်ပြီး mic ထဲ ပြန်ဝင်ရင် echo ဖြစ်မယ် (MY→EN က အဲဒီအသံကို ပြန်ဘာသာပြန်တတ်တယ်)။
- BlackHole 2ch (system input) နဲ့ virtual mic (BlackHole 16ch) က မတူတဲ့ device ဖြစ်ရမယ် — မရှိရင် `brew install --cask blackhole-16ch`။
- စက်တစ်လုံးတည်းမှာ model ၆ ခု တင်ရတာမို့ RSS ~1.7–2.0 GB (peak ~3.1 GB) လောက် သုံးတယ် — Chrome tab တွေ ပိတ်ထားတာ ပိုကောင်းတယ်။

### 🎤 Push-to-talk overlay (hold to talk)

**ဖွင့်နည်း** — Options က **🎤 Push-to-talk overlay (MY→EN / Customize — ဖိထားမှ ဖမ်း)** checkbox (default ပိတ်) ကို ခြစ်ပါ။

**ဘာဖြစ်လဲ** — Session စတဲ့အခါ ညာဘက်အပေါ်ထောင့်မှာ **🎤 ဖိထားပြီး ပြောပါ** ဆိုတဲ့ ခလုတ်လေး ပေါ်လာမယ် (Chrome/OmeTV ကို fullscreen ထားလည်း ပေါ်နေမယ်၊ နှိပ်လည်း focus မပြောင်းဘူး)။

**အလုပ်လုပ်ပုံ**

- **ဖိထားစဉ်ပဲ** MY→EN leg နဲ့ **Customize Models (Source = Microphone)** က mic ကို နားထောင်တယ်။
- လွှတ်လိုက်တာနဲ့ ချက်ချင်း ဘာသာပြန်ပို့မယ် (pause/settle စောင့်စရာမလို)။
- *ဘာကြောင့်လဲ —* လွှတ်ထားချိန်မှာ အပြင်သံ/တခြားလူစကား/တီဗီသံ ဘာမှ မဝင်တော့ဘူး။
- စကားမပြောဘဲ နှိပ်မိတာနဲ့ ဆူညံသံပဲ ဆိုရင် ဘာမှ မပို့ဘဲ ပစ်တယ်။
- EN→MY leg (ဟိုဘက်လူစကား နားထောင်တဲ့ဘက်) ကိုတော့ မထိဘူး — ဆက်နားထောင်နေတယ်။

**အခြေအနေပြချက်** — ဖိထားစဉ် အနီရောင် **● ဖမ်းနေတယ်…**၊ လွှတ်လိုက်ရင် **⏳ ဘာသာပြန်နေတယ်…** ပြတယ်။

**သိမ်းဆည်းခြင်း** — Checkbox ကို ခြစ်/ဖြုတ်ထားတာ `.cache/ui_settings.json` မှာ သိမ်းထားတယ်။ ခလုတ်အပေါ်က အစက်လေး ၃ ခုပါ bar ကို ဖိဆွဲပြီး screen ပေါ်မှာ လိုချင်တဲ့နေရာ ရွှေ့နိုင်တယ် — ရွှေ့ထားတဲ့နေရာကို မှတ်ထားပြီး နောက် session မှာ အတိုင်းပြန်ပေါ်တယ်။

### ⌨️ Write-to-talk window (စာသားရိုက်ပြီး ပြော)

**ဖွင့်နည်း** — Options က **⌨️ Write-to-talk window (MY→EN / Customize — စာသားရိုက်ပြီး ပို့)** checkbox (default ပိတ်) ကို ခြစ်ပါ။

**ဘာဖြစ်လဲ** — **▶ Start** နှိပ်တဲ့အခါ သီးခြား text-field window တစ်ခု ပေါ်လာမယ် (PTT window နဲ့ မတူတဲ့ window အသစ် — နှစ်ခုလုံး ခြစ်ထားရင် နှစ်ခုလုံး ပေါ်မယ်)။

**အလုပ်လုပ်ပုံ**

- Window ထဲမှာ စာသားရိုက်ပြီး **Enter** နှိပ်လိုက်ရင် mic မဖမ်းဘဲ၊ ASR မသုံးဘဲ အဲဒီစာသားကို ချက်ချင်း ဘာသာပြန်/TTS ပို့မယ်။
- *ဘာကြောင့်လဲ —* ညဘက်လို တိတ်ဆိတ်ချိန် စာရိုက်ပြီး တစ်ဖက်ကို အသံထွက်စေချင်တဲ့အခါ သုံးရန်။
- **MY→EN** leg (Both ရဲ့ MY→EN leg အပါ) နဲ့ **Customize Models (Source = Microphone — ဘယ် language pair မဆို)** တို့မှာ အလုပ်လုပ်တယ်; ပုံမှန် EN→MY နဲ့ system audio (BlackHole) session တွေမှာ မပေါ်ဘူး။
- **✓ ဘာသာပြန်** checkbox (default ON) —
  - ON — ရွေးထားတဲ့ input language ကနေ output language ကို ဘာသာပြန်ပြီး TTS ဖတ်မယ်။
  - OFF — ရိုက်ထားတဲ့စာသားကို output language အတိုင်း တိုက်ရိုက်ဖတ်မယ် (ဘာသာမပြန်)။
- Enter နှိပ်ပြီးရင် focus က text field ထဲမှာပဲ ဆက်ရှိလို့ ဆက်ရိုက်လို့ရတယ် (Esc သို့မဟုတ် အပြင်နှိပ်မှ focus လွှတ်မယ်)။ ပို့ပြီးရင် **⏳ …** → **✓ ပို့ပြီး** (မပို့ရင် **⚠️ မပို့ရ**) ခဏပြမယ်။
- ရိုက်ထည့်တဲ့စာသားကို ဘာသာပြန် → TTS → subtitle window / stream / speakers / virtual mic + history အားလုံးကို ပို့မယ် (TTS off / audio output မခြစ်ရင် စာသား + history ပဲ)။
- Write ခြစ်ပြီး PTT မခြစ်ရင် session တစ်ခုလုံး mic ကို လုံးဝမဖမ်းဘူး — ရိုက်ထည့်တာပဲ ပို့မယ် (status က **⌨️ Write — စာသားရိုက်ပြီး ပို့**); PTT နဲ့ တွဲခြစ်ရင်တော့ နှစ်ခုလုံး အလုပ်လုပ်တယ်။
- Window ကို အပေါ်က အစက်လေး ၃ ခုပါ bar ကနေ ဖိဆွဲရွှေ့နိုင်ပြီး ရွှေ့ထားတဲ့နေရာ (`.cache/write_window.json`) နဲ့ checkbox အခြေအနေ (`.cache/write_settings.json`) ကို မှတ်ထားတယ်။

### 📊 Diagnostics / တိုင်းတာချက်များ

**Diagnostics / အခြေအနေ တိုင်းတာချက်** box မှာ run နေစဉ် အချက်အလက် ပြတယ် —

- ASR · Translate · TTS ရဲ့ နောက်ဆုံး/ပျမ်းမျှ latency (ms)
- ဘယ်အကြောင်းကြောင့် စာကြောင်း/အသံ ပစ်လိုက်တယ်ဆိုတဲ့ drop count (TTS queue, translate queue, speaker backlog, browser queue, no-voice, loop guard)
- Input RMS နဲ့ VAD noise floor
- Process ရဲ့ လက်ရှိ/အမြင့်ဆုံး memory (RSS)

တစ်ခုခု နှေးနေတာ ဒါမှမဟုတ် RAM တက်နေတာ ဒီ box ကနေ ချက်ချင်း သိနိုင်တယ် — အရင်လို တိတ်တဆိတ် ပစ်နေတာ မဟုတ်တော့ဘူး။ Session အသစ် Start လုပ်တိုင်း ဂဏန်းတွေ အသစ်ပြန်စတယ်။

Options ထဲက **Advanced diagnostics / အဆင့်မြင့် တိုင်းတာချက်** ကို ဖွင့်ရင် အောက်မှာ နောက်တစ်ခု ပေါ်လာတယ် — p95 latency, လက်ရှိ queue depth (TTS / translate / speaker backlog / browser / capture), stage အလိုက် error count, uptime နဲ့ လုပ်ဆောင်ချက်အရေအတွက်။ Browser ဖက်က ၄ စက္ကန့် backlog drop ကိုလည်း LAN page က Mac ဆီ ပြန်ပို့လို့ အဲဒီ drop ပါ ရေတွက်ပေးတယ်။ Default က ပိတ်ထားလို့ ပုံမှန်အသုံးမှာ စာကြောင်း မရှုပ်ဘူး။

### 🛡️ Runaway guards (RAM/CPU မတက်အောင်)

- **Hallucination loop guard** — ASR (Raj) က နောက်ခံအသံတိတ်/ဆူညံသံပေါ် တစ်ခုတည်းသော စကားစုကို ထပ်ခါထပ်ခါ ထုတ်နေတာ (hallucination loop) တွေ့ရင် အဲဒါကို တစ်ခါတည်းသာ ပြပြီး ASR session ကို အလိုအလျောက် ပြန်စပေးတယ် — ထပ်ကာထပ်ကာ ဘာသာပြန်/အသံထုတ်ပြီး RAM နဲ့ CPU တက်လာတာမျိုး မဖြစ်တော့ဘူး။
- **VAD no-voice discard** — VAD က အဲဒီ utterance အတွင်း လူအသံ တစ်ချက်မှ မကြားရဘဲ ASR ထုတ်လိုက်တဲ့ စာသား (တိတ်ဆိတ်ချိန် hallucination) ကို ပြလည်းမပြ၊ ဘာသာပြန်လည်းမလုပ်၊ အသံလည်းမထုတ်ဘဲ ပစ်လိုက်ပြီး ASR session ကို အစကနေ ပြန်စပေးတယ်။ *ဘာကြောင့်လဲ —* loop မဖြစ်ခင်ကတည်းက ဆူညံ/တိတ်ဆိတ်ချိန် အတုအယောင်စာသားတွေ မထွက်အောင်။
- **Bounded queues + 12 s monologue cap** — RAM/CPU ကို ထိန်းထားတယ်။

---

## 🤖 My Robots

**မြန်မာပြော → AI ဖြေ → မြန်မာအသံ**

Direction မှာ **🤖 My Robots (မြန်မာပြော → AI ဖြေ)** ရွေးပါ။

**လမ်းကြောင်း**

```
မြန်မာ ASR → Translator (MY→EN) → Ollama LLM (URL ထဲက server, think mode မပါ) → Translator (EN→MY) → မြန်မာ TTS
```

*ဘာကြောင့် Translator နှစ်ခု လဲ —* Ollama model တွေက English မှာ ပိုကောင်းတာမို့ မြန်မာစကားကို English ပြန်ပြီး မေးတယ်၊ အဖြေကို မြန်မာပြန်ပြီး ဖတ်တယ်။

**Ollama ချိတ်ဆက်ခြင်း**

- **Ollama URL** — default `http://127.0.0.1:11434` (LAN/အခြား machine ကနေလည်း ရ)။
- **Ollama model** — `bonsai-2:4b` စသည် (`ollama run bonsai-2:4b --think=false` လိုမျိုး think mode မပါဘဲ ခေါ်တယ်)။
- **🔄 စစ်ဆေး / မော်ဒယ်စာရင်း** နှိပ်ရင် server ပေါ်က model စာရင်း ထုတ်ပြမယ်။
- ⚠️ Ollama မဖွင့်ထားရင် / model မရှိရင် History မှာ `⚠️ …` နဲ့ ပြမယ် (`ollama pull <model>` လုပ်ပါ)။

**🎭 Role-play / System prompt**

- **🎭 Role-play — ဇာတ်ကောင် / အခြေအနေ** text field ထဲမှာ ကြိုရေးထားပါ။
  ဥပမာ — `You are a pirate captain. Reply in playful pirate slang.` သို့ `You are a patient English teacher in Yangon. Ask me one follow-up question after each answer.`
- **Start နှိပ်တိုင်း** အဲဒီစာသားကို **System prompt — အခြေခံ ညွှန်ကြားချက်** နောက်မှာ အလိုလို ပေါင်းထည့်ပြီး LLM ဆီ `system` message အဖြစ် ပို့တယ် (အခြေခံ prompt က အတိုအထွာ English ဖြေချက်/TTS နဲ့ ကိုက်အောင် ထိန်းထားတယ်)။
- နှစ်ခုလုံးကို ရိုက်ထည့်တာနဲ့ **auto-save** ဖြစ်ပြီး page reload / app restart လုပ်လည်း အတိုင်းပြန်ပေါ်တယ်; session run နေစဉ်ပြောင်းလည်း နောက်အလှည့်ကစပြီး အသစ်ကို သုံးမယ်။
- **မှတ်မိမယ့် စကားအလှည့် (turns)** ကိုလည်း ရွေးလို့ရတယ်။
- **Translator နှစ်ခု** — အမျိုးအစား တူတူ (ဥပမာ VoxNexus ချင်း) ဒါမှမဟုတ် မတူတာ (ဥပမာ MY→EN အတွက် MyanmarTranslator၊ EN→MY အတွက် VoxNexus) ရွေးနိုင်တယ်။

**စကားပြောနည်း**

- **Push-to-talk** (Options က checkbox; Write မခြစ်ထားရင် robot mode မှာ PTT ကို အလိုလို ဖွင့်ထားတယ်) သို့မဟုတ် **Write-to-talk** (စာရိုက်ပြီး Enter) ကိုပဲ သုံးတယ်။
- Robot စဉ်းစားနေ/ပြောနေချိန်မှာ mic ကို လုံးဝ မဖမ်းဘူး (echo မဝင်၊ speaker နဲ့တောင် ရ)။ *ဘာကြောင့်လဲ —* robot ရဲ့ အသံကိုယ်တိုင် ပြန်ဖမ်းမိပြီး loop မဖြစ်အောင်။
- Write window ရဲ့ **✓ ဘာသာပြန်** —
  - ON — ရိုက်တဲ့စာသားကို MY→EN ဘာသာပြန်ပြီး LLM ဆီပို့။
  - OFF — ရိုက်တဲ့စာသားအတိုင်း LLM ဆီ တိုက်ရိုက်ပို့ (MY→EN translator ကို ကျော်; LLM ရဲ့ အဖြေကိုတော့ မြန်မာစာသား ပါပြီးသားမဟုတ်ရင် EN→MY ဘာသာပြန်ပြီးမှ ဖတ်တယ်)။
- Robot ဖြေနေချိန် ထပ်ပို့ရင် (PTT ဖိ / စာရိုက်) **ignore** ဖြစ်မယ် — ပြီးမှ ပြန်ပို့ပါ (v1 — barge-in မရှိသေးဘူး); အနေအထားက **🤖 ဖြေနေတယ် — ခဏစောင့်ပါ …** ပြမယ်။

**မျက်နှာပြင်**

- စာသား box ၃ ခု — **🎤 ကိုယ်ပြောတာ (မြန်မာ)** → **🤖 Robot (English)** → **🤖 Robot (မြန်မာ)** — နဲ့ **🧹 Robot မှတ်တမ်း ရှင်းရန်** button ပါတယ် (history ကို memory ထဲမှာပဲ သိမ်းတယ်; app restart ရင် ပြန်စတယ်)။
- Robot mode မှာ **Floating subtitle window** ကို default ပိတ်ထားပြီး checkbox ကိုလည်း ဖျောက်ထားတယ် (စာသားကို box ၃ ခု + avatar bubble မှာ ပြတယ်)။
- အသံမထွက်စေချင်ရင် Audio output အကုန် မခြစ်ပါနဲ့ — စာသားပဲ ပြမယ်။
- ရွေးချယ်မှုတွေကို `.cache/robots_models.json` / `.cache/robots_routing.json` မှာ save ထားတယ်။

---

## 🎭 3D Avatar (My Robots)

My Robots Start လုပ်ထားရင် LAN server (`:8765`) ပေါ် `http://127.0.0.1:8765/avatar/` (သို့ GUI ရဲ့ လင့်ခ်) ဖွင့်ထားလိုက်ရင် VRM avatar ကို တွေ့ရမယ်။

### Viewer ရဲ့ သဘောထား

- **အသံမထုတ်ဘဲ ပြသသက်သက်** ပဲ — Robot ရဲ့ စကားသံ (TTS `/pcm` stream) ကို နားထောင်ပြီး ပါးစပ် lip-sync လုပ်တယ်။
- **Lip-sync** — အသံအတိုးအကျယ်နဲ့ သရသံအလိုက် viseme `aa/ih/ee/oh/ou` ရောစပ်ပြီး ပါးစပ်ပွင့်/ပိတ် သိသိသာသာ လှုပ်ရှား။ Speakers/virtual mic ကြားရတဲ့ အသံနဲ့ အမီလိုက်အောင် `/pcm?rate=1` ကို သုံးတယ်။ Robot အဖြေစာသား ရောက်တာနဲ့ avatar က `speaking` ဟန် ပြောင်းတယ်။
- **အခြေအနေအလိုက် ဟန်** — အသင့် 🤖 / နားထောင်နေတယ် 🎙 / စဉ်းစားနေတယ် ⏳ / ပြောနေတယ် 🔊 — state တွေကို SSE နဲ့ ပို့တယ်။
- မျက်တောင်ခတ်၊ အသက်ရှူတာတွေလည်း ပါတယ်။

### 💬 စာတန်း (subtitle)

- **Default ပိတ်ထားတယ်** — page ရဲ့ ညာဘက်အပေါ်ထောင့်က **⚙️ Settings** ကို နှိပ်ပြီး **💬 စာတန်း · Show subtitles** ကို ဖွင့်မှ အောက်ခြေက subtitle-style caption bar (🤖 AI badge နဲ့) ထဲမှာ Robot အဖြေစာသား + အဲဒီအပေါ်က pill လေးမှာ ကိုယ်ပြောတာကို ပြမယ်။
- ရွေးချယ်မှုကို browser (localStorage) မှာ သိမ်းထားတယ်။

### 🧍 VRM model ထည့်ခြင်း / ရွေးခြင်း

- ကိုယ်ပိုင် VRM model ကို `<workspace>/.cache/avatar/default.vrm` (သို့ အဲဒီ folder ထဲက `.vrm` ဖိုင်တွေ — အမည်နဲ့ ရွေးချယ်နိုင်တယ်) ထည့်လိုက်ရုံနဲ့ ရမယ် — model ဖိုင်တွေကို git ထဲ မထည့်ဘူး။
- **VRM model မရှိသေးရင်** — page ရဲ့ **⚙️ Settings** (သို့ model မတွေ့ကြော်ငြာ overlay) ထဲက **📁 .vrm ဖိုင် ရွေးထည့်** ခလုတ်နဲ့ ကိုယ့်စက်ထဲက `.vrm` ဖိုင်ကို upload လုပ်လိုက်ရုံနဲ့ `.cache/avatar/` ထဲ သိမ်းပြီး ချက်ချင်းပြမယ်။
- ⚙️ Settings ထဲက dropdown နဲ့ model ရွေးလို့ရတယ် (browser တစ်ခုချင်းစီ မှတ်ထားတယ်)။
- GUI ရဲ့ My Robots section မှာ **🎭 Avatar model** dropdown လည်း ပါတယ် — အဲဒါက default ကို `.cache/avatar_model.json` မှာ သိမ်းတယ်။
- မကြိုက်တဲ့ model ကို ဖျက်ချင်ရင် ⚙️ Settings ထဲက dropdown ဘေးက **🗑** ခလုတ် (confirm မေးမယ်) သို့မဟုတ် GUI က **🗑 ရွေးထားတဲ့ model ဖျက်** (အရင် အတည်ပြု checkbox ခြစ်ရမယ်) နဲ့ ဖျက်နိုင်တယ် — ဖိုင်က `.cache/avatar/` ထဲက အပြီးဖျက်ပါမယ်။

### 🛠️ Viewer ကို build လုပ်တာ

Viewer ကို `avatar/` folder ထဲမှာ သီးခြား Vite (React + three.js + `@pixiv/three-vrm`) app အနေနဲ့ ရေးထားပြီး `./run.sh` က `avatar/dist` မရှိရင် / source ပြောင်းထားရင် `npm install` + `npm run build` ကို အလိုလျောက် လုပ်ပေးတယ် (Node.js မရှိရင် viewer မရသက်သက်၊ ကျန်အားလုံး ပုံမှန်အလုပ်လုပ်တယ်)။

### 😊 ခံစားချက် (mood) → avatar မျက်နှာ

- LLM က ပြန်စာအဆုံးမှာ `[mood:happy]` စတဲ့ tag တစ်ခု (neutral / happy / sad / angry / surprised / relaxed) ထည့်ဖို့ system prompt ထဲမှာ အလိုလို ညွှန်ကြားထားပြီး၊ tag ကို စာသား/အသံ/မှတ်တမ်း မထည့်ဘဲ ဖြတ်ထုတ်ပြီးမှ avatar ရဲ့ မျက်နှာအမူအရာ (expression) အပြင် ခေါင်းလှည့်/ကိုယ်ဟန်/လက်ဟန် အနည်းငယ်ကိုပါ ချိန်တယ် (အလှည့်အသစ်စတိုင်း neutral ပြန်)။
  - ဥပမာ — happy = ခေါင်းအနည်းငယ်မော့ + လက်ဖွင့်; sad = ခေါင်းငုံ့ + ပခုံးငိုက် + လက်တွင်းသိပ်; surprised = ခေါင်းမော့ + လက်ဖွင့်; angry = ခေါင်းကိုင်း + တုန်ခါမှုအနည်းငယ်။
- *ဘာကြောင့်လဲ —* စကားပြောတဲ့အကြောင်းအရာနဲ့ မျက်နှာဟန် ကိုက်ညီအောင်။

### 👋 Hand gesture / လက်ဟန် (code နဲ့ပဲ — `.vrma` ဖိုင် မလို)

- Session စတင်ချိန် ညာလက်နဲ့ လက်ပြ (wave) ~၂ စက္ကန့်။
- စဉ်းစားနေချိန် လက်ကို မေးစေ့ဘက်မြှောက်။
- ပြောနေချိန် လက်နှစ်ဖက် ဗိုက်ရှေ့မှာ စကားနဲ့အတူ လှုပ်ရှား။
- နားထောင်နေချိန် ခေါင်းညိတ်။

### 🎥 ကင်မရာ

- Left-drag = လှည့်ကြည့်၊ right-drag = ရွှေ့ကြည့်၊ wheel = zoom၊ double-click (သို့ Settings → `⟲ ကြည့်ပုံ ပြန်ထားရန်`) = ပြန်ထားရန်။
- အားလုံး ကြည့်ပုံသက်သက်သာ — robot ကို မသက်ရောက်ဘူး။

### ☕ ပံ့ပိုးရန် (Donate)

- Viewer ရဲ့ ညာဘက်အပေါ်ထောင့် (⚙️ ဘေး) မှာ **☕ လက်ဖက်ရည်တိုက်ရန်** ခလုတ်လေး ရှိပြီး ⚙️ Settings ထဲမှာလည်း လင့်ခ်ပါတယ် — နှိပ်ရင် https://donate-win.netlify.app/ ကို tab အသစ်နဲ့ ဖွင့်မယ်။
- ပံ့ပိုးတာက လုံးဝ ဆန္ဒအလျောက်ပါ — app နဲ့ feature အားလုံး အခမဲ့ပါ။

### 👆 Avatar ကို mouse နဲ့ ထိရင် တုံ့ပြန်တယ်

- **Hover** — မျက်လုံးနဲ့ ခေါင်းက cursor ကို လိုက်ကြည့်တယ်။
- **Click** (drag မလုပ်ဘဲ) — နေရာအလိုက် (ခေါင်း / မျက်နှာ / ကိုယ်) အမူအရာ (surprised / happy / angry) + ခန္ဓာကိုယ်လှုပ်ရှားမှုအနည်းငယ် + မြန်မာစာသား ပူဖောင်းလေး ပေါ်တယ်။
- **အသံ** — `.cache/avatar/voice/` ထဲမှာ တုံ့ပြန်သံ ဖိုင်တွေ ရှိရင် အဲဒီအသံကို viewer ထဲမှာ ချက်ချင်းဖွင့်ပြီး ပါးစပ်က အသံနဲ့အတူ လိုက်ရွှေ့တယ် (`PYTHONPATH=src python -m myanmar_live_translator.avatar_voice --tts nara` နဲ့ ကိုယ်တိုင် ထုတ်ထားနိုင်တယ်; အသံဖိုင် မရှိရင် စာသား + အမူအရာပဲ ပြတယ်)။
- **ဉာဏ်ရည်တုနဲ့ ကိုယ်ပိုင်တုံ့ပြန်စကား (LLM poke reply)** — အဲဒီ canned စာသားအပြင် ~၂–၅ စက္ကန့်အကြာမှာ My Robots mode သုံးနေတဲ့ Ollama model (URL / model / System prompt / 🎭 Role-play အတူတူ) က ဇာတ်ကောင်နဲ့ ကိုက်ညီတဲ့ အင်္ဂလိပ်စကားတစ်ကြောင်း (၅–၁၂ လုံး) ရေးပြီး app က မြန်မာပြန်ကာ အသံ clip (`poke-<hash>.wav`, cache) နဲ့အတူ **အဝါရောင် ပူဖောင်း** နဲ့ အစားထိုးပြမယ်; reply ရဲ့ mood tag က အမူအရာကိုပါ ချိန်တယ်။
- Robot က စဉ်းစားနေချိန် (thinking) မှာ poke reply ကို ကျော်သွားတယ်။
- ပိတ်ချင်ရင် `AVATAR_POKE_LLM=0` (LLM မသုံး) / `AVATAR_POKE_TTS=off` (အသံမထုတ်) ပေးပါ။
- My Robots session မဖွင့်ထားရင် EN→MY အတွက် VoxNexus ကို သီးခြား အလိုအလျောက် တင်တယ်။

---

## 🔌 သင်ကိုယ်တိုင် လုပ်ရမယ့် အရာ (BlackHole)

*ဘာကြောင့် BlackHole လိုတာလဲ —* Mac က စက်ထဲက ထွက်နေတဲ့ အသံကို app တွေ ပြန်ဖမ်းလို့ မရဘူး; BlackHole က အဲဒီအသံကို virtual device အဖြစ် ဖမ်းပေးတယ်။ Virtual mic output အတွက်လည်း BlackHole ကို သုံးတယ်။

**၁။ BlackHole 2ch တင်ပါ** (admin password လိုမယ်):

```bash
brew install --cask blackhole-2ch
```

**၂။ Multi-Output Device ဖန်တီးပါ** — `Audio MIDI Setup` app ကိုဖွင့်ပြီး —

- `+` → **Create Multi-Output Device** ကိုနှိပ်ပါ
- အသစ်ပေါ်လာတဲ့ device မှာ **MacBook Air Speakers** နဲ့ **BlackHole 2ch** နှစ်ခုလုံးကို tick လုပ်ပါ
- Multi-Output Device ပေါ်မှာ right-click → **Use This Device For Sound Output** ကိုရွေးပါ

*ဘာကြောင့်လဲ —* အသံက speaker ကနေ ကြားရင်းတစ်ချိန်တည်း BlackHole ထဲကိုလည်း ဝင်သွားအောင်။

**၃။ Microphone permission ပေးပါ** — Terminal/အသုံးပြုမယ့် app ကို microphone permission ပေးပါ (System Settings → Privacy & Security → Microphone)။

**၄။ စစ်ဆေးပါ:**

```bash
./run.sh --list-devices
```

`BlackHole 2ch` ဆိုတဲ့ input device ပေါ်လာရင် အဆင်ပြေပြီ။

> System audio ကို MY→EN အတွက် ဖမ်းချင်ရင် BlackHole 16ch ပါ လိုတယ် — [System audio source (MY→EN)](#၆-system-audio-source-myen--blackhole-16ch-လိုတာ-ဘာကြောင့်လဲ) မှာ ကြည့်ပါ။

---

## 🌐 Audio-only stream

Browser မှာ model မတင်ချင်ရင် **ဒီနည်းကိုပဲ သုံးပါ**။ Server က Howard 0.6B နဲ့ မြန်မာအသံထုတ်ပြီး `/pcm` (raw PCM) / `/stream` (MP3) ကနေ ဆက်တိုက် ပို့ပေးတယ် — browser မှာ ဘာမှ download မလိုဘူး။

```bash
./run.sh --source blackhole --web
```

LAN ထဲက စက်ကနေ `http://<ဒီ-Mac ရဲ့-LAN-IP>:8765/` ဖွင့်ပြီး **Play Burmese audio** ကိုနှိပ်ရုံပါ။

**ဘာကြောင့် ဒီလို လုပ်ထားလဲ**

- **မြန်မာစာကတော့ အရင်အတိုင်း ချက်ချင်းပြတယ်** — main server ရဲ့ real-time overlay ကို မပြောင်းထားပါဘူး။
- **Streaming TTS** — Howard ကို streaming mode (`stream=True`, ~၀.၂၅ စက္ကန့် chunk) နဲ့ ခေါ်တယ် — စာကြောင်းတစ်ခုလုံး ပြီးမစောင့်ဘဲ **ပထမအသံ chunk ~၀.၄ စက္ကန့်မှာ စထွက်တယ်** (အရင် ၃ စက္ကန့်ချီ နောက်ကျတာကနေ သက်သာသွားတယ်)။
- **Web Audio API** — Browser page က `/pcm` ကနေ raw PCM ကို တိုက်ရိုက်ဖတ်ပြီး ချက်ချင်း ဖောက်တယ် — MP3 `<audio>` element ရဲ့ buffering မပါတော့ဘူး (MP3 `/stream` လည်း ကျန်နေတယ်)။
- **အမြန်နှုန်း** — အသံကို ပိုမြန်ချင်ရင် `--tts-speed 1.5` (default `1.25`) — pitch မပြောင်းဘဲ ffmpeg `atempo` နဲ့ မြှင့်တယ်။
- **Browser တစ်ခုချင်းစီ** — သီးခြား stream ရတယ်; တပြိုင်တည်း ကြားနိုင်တယ်။
- **Port / bind IP** — Port ပြောင်းချင်ရင် `--web-port 9000`၊ bind IP ပြောင်းချင်ရင် `--web-host`။
- **Mac ပေါ်က browser နဲ့ ဖွင့်ရင်** အသံက BlackHole ပြန်ဖမ်းမိနိုင်တယ် — LAN ထဲက တခြားစက်က အကောင်းဆုံး။

---

## 🔧 ညှိလို့ရတဲ့ တန်ဖိုးများ

| Flag | Default | ဘာအတွက်လဲ / ဘယ်အခါ ပြောင်းမလဲ |
|---|---|---|
| `--chunk-max` | `4.0` | တစ်ကြောင်းအရှည်ဆုံး စက္ကန့် |
| `--silence-ms` | `350` | ဒီလောက် တိတ်သွားရင် စာကြောင်းပြတ်တယ်လို့ သတ်မှတ် |
| `--overlap-ms` | `400` | စာလုံးပြတ်မသွားအောင် နောက်တစ်ကြောင်းနဲ့ ထပ်ထားတာ |
| `--threshold` | `0.003` | VAD အသံတန်ဖိုး။ Chrome အသံ တိတ်ရင် လျှော့ပါ (`0.002`)၊ ပတ်ဝန်းကျင်ဆူညံမှု မှားဖမ်းရင် တိုးပါ (`0.006`)။ |
| `--noise-factor` | `1.5` | နောက်ခံဆူညံသံထက် ဘယ်လောက်ကျော်ရင် စကားပြောလို့ သတ်မှတ်မလဲ |
| `--model` | `mlx-community/Qwen3-ASR-0.6B-8bit` | Qwen3-ASR MLX model |
| `--english-only` | — | မြန်မာပြန်ကို ကျော်ပြီး English ပဲပြပါ |
| `--vox-cli` / `--vox-model` | — | VoxNexus CLI နဲ့ GGUF လမ်းကြောင်းကို ပြောင်းလိုရင် |
| `--no-window` | — | Floating subtitle window မဖွင့်ဘူး |
| `--font` | `Myanmar Sans Pro` | Window ရဲ့ မြန်မာ font |
| `--web` / `--web-host` / `--web-port` | — / — / `8765` | Audio-only LAN stream |
| `--tts-speed` | `1.25` | မြန်မာအသံ playback speed (pitch မပြောင်းပါ) |

**Environment variables**

| Variable | ဘာကို ရွေးလဲ |
|---|---|
| `MY_ASR` | `raj` / `nara_sar` (MY→EN ASR ကို ရွေး; default freococo) |
| `MY_TRANSLATOR` | `myanmar` (MyanmarTranslator-210M-Pro; default VoxNexus) |
| `AVATAR_POKE_LLM=0` | Avatar poke reaction မှာ LLM မသုံး |
| `AVATAR_POKE_TTS=off` | Avatar poke reaction အသံ clip မထုတ် |

---

## 📦 AI Models သွင်းနည်း

Model ဖိုင်တွေ (Qwen3-ASR, Howard-0.6B, VoxNexus-MT, freococo, Raj, Nara SAR, MyanmarTranslator, MyTranslation, Kokoro, Nara Mini …) ကို repo ထဲ မထည့်ထားပါဘူး။

*ဘာကြောင့်လဲ —* ဖိုင်တွေ ကြီးတယ်; အချို့ model (VoxNexus) က gated ဖြစ်ပြီး license အရ weights ကို ပြန်မဖြန့်ရလို့။

- Fresh machine မှာ အလွယ်တကူ သွင်းဖို့ (AI agent တွေ run ရုံနဲ့ ရအောင်) command အားလုံးကို **[MODELS.md](MODELS.md)** မှာ စုထားတယ်။
- Model တစ်ခုချင်းစီကို **ဘယ် mode / ဘယ် pipeline အဆင့် / ဘယ် code ဖိုင်**မှာ သုံးထားသလဲ၊ **license** က ဘာလဲကို **[MODELS_USAGE.md](MODELS_USAGE.md)** မှာ ကြည့်နိုင်ပါတယ်။
- လက်ရှိ model အားလုံးက Apache-2.0 — VoxNexus-MT-0.6B တစ်ခုတည်း VoxNexus Community License 1.0 + Gemma Terms of Use (gated; weights ပြန်မဖြန့်ရ)။

---

## 🧪 စမ်းသပ်ချက် (Tests)

```bash
PYTHONPATH=src pytest -q
```

လက်ရှိ — **325 tests passed** (~24–28 s)။ VAD, dedup, translator, UI, TTS, pipeline, web stream, GUI wiring, MY→EN pipeline, models, metrics, launcher, My Robots (Ollama client, robot chain, busy gating, role-play prompt) နဲ့ avatar state/routes (`test_avatar.py`) တို့ကို ဖုံးထားတယ်။

---

## 🔐 လုံခြုံမှု / Privacy

- အားလုံး သင့် Mac ပေါ်မှာပဲ run တယ်; အသံနဲ့ စာသားကို cloud service ဘယ်တစ်ခုဆီမှ မပို့ဘူး။ Model download (Hugging Face) ပဲ network သုံးတယ်။
- **🤖 My Robots** — GUI မှာ ရိုက်ထည့်ထားတဲ့ Ollama URL (default `http://127.0.0.1:11434`, local) ဆီ ဘာသာပြန်ထားတဲ့ စာသားကို ပို့တယ်။ LAN/remote server ဆီ ညွှန်ထားရင် အဲဒီ server က သင့်စကားဝိုင်းစာသားကို ရမယ်။
- Gradio UI က `127.0.0.1:7860` (local only) မှာ နားထောင်တယ်။
- ရွေးချယ်နိုင်တဲ့ LAN audio stream (`--web`, port 8765) မှာ **authentication မရှိဘူး** — ယုံကြည်ရတဲ့ local network မှာပဲ ဖွင့်ပါ။ အသေးစိတ် [SECURITY.md](SECURITY.md)။

---

## ☕ လက်ဖက်ရည်တိုက်ရန် (Support)

**Developer — Win Htike**

> **Author & Maintainer:** Win Htike · Code ကို AI (WorkBuddy AI — အဓိက DeepSeek-V4.1-Flash-1214 ~80% နဲ့ Hy4 Flash) အကူအညီနဲ့ ရေးထားပြီး idea, design ဆုံးဖြတ်ချက်များ, စမ်းသပ်မှုနဲ့ maintenance အားလုံးက Win Htike ပါ — အချိန် ၄ ရက်ကြာခဲ့တယ်။

ဒီ project ကို ဖန်တီးရာမှာ အချိန်တွေ အများကြီး ကုန်ခဲ့ပါတယ်။ ကြိုက်တယ်ဆိုရင်
လက်ဖက်ရည်ဖိုးလေးနဲ့ ပံ့ပိုးပေးနိုင်ပါတယ် — မြန်မာနိုင်ငံက လူတွေ သူတို့တက်နိုင်သလောက်
ငွေပေးချေနည်းမျိုးစုံနဲ့ ပံ့ပိုးလို့ရအောင် စုစည်းထားတဲ့ စာမျက်နှာပါ:

👉 **https://donate-win.netlify.app/**

- ပံ့ပိုးတာက **လုံးဝ ဆန္ဒအလျောက်ပါ** — မပံ့ပိုးလည်း app နဲ့ feature အားလုံးကို
  အခမဲ့ သုံးနိုင်ပါတယ် ([MIT License](LICENSE))။
- ဆိုက်ကို ဝင်ကြည့်ဖို့ **VPN လိုနိုင်ပါတယ်** (အချို့ internet လိုင်းတွေမှာ
  မပွင့်တတ်ပါ)။
- စိတ်မချရင် မပေးဘဲ နေနိုင်ပါတယ် — bug report / အကြံပြုချက် ပေးတာလည်း
  အများကြီး ကူညီရာရောက်ပါတယ်။

## 🔗 ဆက်သွယ်ရန် / Follow — Win Htike

- **GitHub** — https://github.com/kowinhtike
- **TikTok** — https://www.tiktok.com/@itbywinhtikeofficial
- **YouTube** — https://www.youtube.com/@itbywinhtikeofficial
- **Facebook** — https://www.facebook.com/share/19mqnRka3D/
- **Telegram** — https://t.me/winailab

## 📚 Docs map

| ဖိုင် | ဘာပါလဲ |
|---|---|
| [README.en.md](README.en.md) | English guide |
| [GUI_GUIDE.md](GUI_GUIDE.md) | Web GUI အဆင့်လိုက် လမ်းညွှန် (မြန်မာ) |
| [MODELS_USAGE.md](MODELS_USAGE.md) | Model တိုင်း → ဘယ်မှာ/ဘယ်လို သုံးလဲ၊ runtime, default, license |
| [MODELS.md](MODELS.md) | Model download/install runbook + env overrides |
| [PROJECT_STATE.md](PROJECT_STATE.md) | Architecture, file map, invariants, recent changes |
| [CONTRIBUTING.md](CONTRIBUTING.md) | ဘယ်လို ကူညီမလဲ၊ model အသစ်ထည့်နည်း၊ tests run နည်း |
| [SECURITY.md](SECURITY.md) | လုံခြုံမှု မှတ်စု၊ vulnerability report |
| [docs/RELEASE.md](docs/RELEASE.md) | PyPI packaging + release checklist |
