# Myanmar Live Translator — English ⇄ မြန်မာ

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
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

## ✨ ဘာကြောင့် ထူးခြားလဲ (Highlights)

- **လုံးဝ local & private** — ASR၊ ဘာသာပြန်၊ TTS အားလုံး သင့် Mac ပေါ်မှာပဲ run; account မလို၊ cloud မတင်။ Model တွေ တစ်ခါ download ပြီးရင် internet မလိုဘဲ အလုပ်လုပ်တယ်။
- **နှစ်ဘက်လုံး** — English ⇄ မြန်မာ live ဘာသာပြန် + **Both Customize** (Mac တစ်လုံးတည်းမှာ EN→MY နဲ့ MY→EN တပြိုင်နက်)။
- **Model ရွေးစရာများ** — မြန်မာ ASR ၃ မျိုး (freococo / Raj / Nara SAR)၊ Translator ၃ မျိုး (VoxNexus-MT / MyanmarTranslator / MyTranslation-300M)၊ အသံ ၃ မျိုး (Nara Mini v1 / Howard / Kokoro) — GUI ထဲက ရွေးလို့ရတယ်။
- **🤖 My Robots** — local Ollama LLM နဲ့ မြန်မာလို စကားပြော (Push-to-talk / Write-to-talk)၊ System prompt + 🎭 Role-play၊ စကားဝိုင်း မှတ်ဉာဏ် (memory)။
- **🎭 3D Avatar** — `.vrm` model ဘယ်ဟာမဆို (anime ဇာတ်ကောင်၊ **Unitree G1** humanoid robot စသည်): TTS အသံနဲ့ lip-sync၊ emotion အမူအရာ၊ လက်ဟန်၊ camera controls၊ poke reaction + LLM ပြန်စာ။
- **တစ်ကြောင်းတည်း** — `./start.sh` (သို့ `live`) နဲ့ GUI ပွင့်; automated test ၃၂၅ ခုနဲ့ pipeline ကို ထိန်းထားတယ်။

## 🎯 ဘယ်လိုနေရာတွေမှာ သုံးလို့ရလဲ (Use cases)

- **ဘာသာစကား လေ့လာသူများ** — မြန်မာလိုပြောပြီး English စာသား + အသံ ချက်ချင်းထွက် (speaking / pronunciation practice); English YouTube, podcast, movie ကို မြန်မာစာသား + မြန်မာအသံနဲ့ နားထောင် (listening); **Both Customize** နဲ့ တစ်ဖက်က English ပြော၊ ကိုယ်က မြန်မာလိုပြန်ပြီး စကားပြောလေ့ကျင့်; **Write-to-talk** နဲ့ မသိတဲ့ စာသားကို ရိုက်ထည့်ပြီး ဘာသာပြန်/အသံထွက် နားထောင် (mic မလို)
- **Video creator / content creator များ** — မြန်မာ voice-over ကို English အသံ + စာသားနဲ့ နိုင်ငံတကာ audience ဆီ ပို့ (BlackHole virtual mic → OBS/recording); TikTok Live / YouTube Live / OmeTV မှာ မြန်မာလိုပြောရင် နိုင်ငံခြားကြည့်သူတွေ English အသံနဲ့ ကြား; English video/lecture ကို မြန်မာအသံနဲ့ ပြန်ပြော (dubbing); ညဘက်/တိတ်ဆိတ်ချိန် Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်
- **နိုင်ငံတကာနဲ့ ဆက်ဆံရေး** — Zoom / Google Meet / Discord ခေါ်ဆိုမှုမှာ virtual mic ကနေ မြန်မာလိုပြောရင် ဟိုဘက်က English ကြား; OmeTV / video chat / client call / interview practice; freelancer နဲ့ online seller; ခရီးသွားစဉ် interpreter
- **ပညာရေး / မိသားစု / ကလေးသူငယ်များ** — ဆရာ/ကျူရှင် မြန်မာလိုရှင်းပြပြီး English စာသား/အသံ ထုတ်; နိုင်ငံခြားမှာ နေတဲ့ မြန်မာ / မြန်မာမှာ နေတဲ့ နိုင်ငံခြားသားနဲ့ နှစ်ဘက်သုံးဘာသာပြော; **ကလေးသူငယ်များ** — နိုင်ငံတကာ video (သီချင်း၊ ကာတွန်း၊ ပညာပေး channel၊ English ပုံပြင်) ကို EN→MY နဲ့ မြန်မာစာသား + မြန်မာအသံနဲ့ ကြည့်နိုင်တာမို့ အင်္ဂလိပ်စာ မတတ်သေးတဲ့ ကလေးတွေလည်း နားလည်နိုင်မယ်; ဖတ်တတ်ပြီးသား ကလေးအတွက် floating subtitle window နဲ့ စာဖတ်လေ့ကျင့်နိုင်; account မလို၊ cloud မတက်၊ ကလေးရဲ့ အသံ/ကြည့်တဲ့အကြောင်းအရာ ဘယ်မှ မပို့ — မိဘတွေ စိတ်ချရ
- **Accessibility / နေ့စဉ်ဘဝ** — နားမကြားသူများအတွက် တိုက်ရိုက်စာတန်း (floating subtitle window); စကားပြောရခက်သူ / အသံမထွက်ချင်သူ Write-to-talk နဲ့ စာရိုက်ပြီး အသံထွက်စေ; အင်္ဂလိပ်စာ မတတ်သူ မြန်မာလိုပြောပြီး English စာသား/အသံ ရ
- **အလုပ် / သတင်းအချက်အလက်** — English lecture / webinar / meeting ကို မြန်မာစာသားနဲ့ လိုက်နာ; မြန်မာ news / YouTube ကို English အသံနဲ့ နားထောင် (MY→EN); တွေ့ဆုံမေးမြန်းမှု မှတ်တမ်း (ခွင့်ပြုချက်ရှိရင်)
- **🤖 My Robots (Ollama AI နဲ့ မြန်မာလို စကားပြော)** — Push-to-talk ဖိထားပြီး မြန်မာလိုပြောပါ (သို့) Write-to-talk မှာ စာရိုက်ပါ → မြန်မာ ASR → MY→EN ဘာသာပြန် → **Ollama model** (`bonsai-2:4b` စသည်၊ think mode မပါ) → EN→MY ဘာသာပြန် → မြန်မာအသံ။ ကိုယ်ပိုင် Mac ပေါ်မှာပဲ run တဲ့ မြန်မာလို ပြောလို့ရတဲ့ AI assistant / စကားပြောလေ့ကျင့်ဖော်
- **ကိုယ်ပိုင်လုံခြုံမှု / offline** — audio နဲ့ စာသား cloud မတက် (local ပဲ) → အလုပ်၊ ဆေးဘက်ဆိုင်ရာ၊ ဥပဒေရေးရာ စကားဝိုင်းတွေအတွက် စိတ်ချရ; model download ပြီးရင် internet မလိုဘဲ run; LAN stream (`:8765`) နဲ့ ဖုန်း/တခြားစက်က နားထောင်

## တစ်ချက်တည်း run (အလွယ်ဆုံး)

```bash
live
```

တစ်ကြိမ်တည်း install လုပ်ထားပြီးသားဆိုတော့ နေရာမရွေး terminal ကနေ **`live`** လို့ ရိုက်ရုံပဲ — GUI ပွင့်လာမယ် (`http://127.0.0.1:7860`)။ အရင်က `./start.sh` နဲ့ သုံးခဲ့ရင် ဒီတစ်ကြောင်းနဲ့ `live` command ကို ထည့်နိုင်တယ်:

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

`--setup` က Python packages ပဲ တင်ပေးတယ် — **model weights တွေ မဟုတ်ဘူး** (gated model ပါလို့)။ Model တွေ လိုရင် `MODELS.md` အတိုင်း တစ်ကြိမ်တည်း ထည့်ပါ။ Run မလုပ်ခင် venv, လိုအပ်တဲ့ package တွေနဲ့ ffmpeg ရှိမရှိ ကြိုစစ်ပြီး မရှိရင် လုပ်ရမယ့်အရာကို တိုက်ရိုက်ပြောပေးတယ်။

Chrome မှာ အသံဖွင့်ထားတုန်း **system audio ကို ဖမ်းပြီး English → မြန်မာ စာသားကို terminal နဲ့ floating window မှာ ပြပေးတယ်**။ **Default က စာသားပဲ — အသံမပါဘူး။** အသံလိုရင် `--web` နဲ့ LAN audio stream ကို ဖွင့်ပါ။

**ဒုတိယ ဦးတည်ချက် (MY→EN)** — mic (သို့) system audio က မြန်မာလိုပြောပြီး English စာသား + English အသံ ထုတ်ပေးတယ်။ အသံကို **Off / Browser Stream (LAN page) / Speakers (Mac speaker, AirPods, BlackHole virtual mic) / Both** ကနေ ရွေးလို့ရတယ် — OmeTV/OBS အတွက် BlackHole virtual mic၊ YouTube မြန်မာဗီဒီယိုကို English အသံနဲ့ နားထောင်ရင် MacBook Air Speakers/AirPods ရွေးပါ။ Pipeline: **ASR (MY) → Translator → Kokoro-82M TTS `am_liam`**။ ASR က ယာယီအားဖြင့် **freococo/myanmar_asr** (23.8M Conformer, 95 MB, CPU မှာ 3 စက္ကန့်အသံကို ~10–30 ms; output က syllable-spaced ဖြစ်လို့ `pyidaungsu` နဲ့ စကားလုံးပြန်ခွဲပြီးမှ ဘာသာပြန်တယ်) ကို default သုံးတယ်; အရင် **Raj-0.6B (MLX streaming ASR)** ပြန်သုံးချင်ရင် `MY_ASR=raj ./run.sh ...` ပေးပါ။ နောက်ထပ် **Nara SAR** (YeeNyunn/nara-sar — omniASR-CTC-300M fine-tune, မြန်မာ + English + ရောနှောစကား၊ ONNX CPU INT8 + character LM beam decoder) ကိုလည်း ရွေးသုံးနိုင်ပါပြီ — GUI ရဲ့ **Direction → Customize Models / Both Customize** က ASR dropdown မှာ **Nara SAR — မြန်မာ + English (ONNX CPU)** ရွေးပါ (သို့) CLI မှာ `MY_ASR=nara_sar ./run.sh ...` ပေးပါ။ Nara SAR က utterance-level model ဖြစ်လို့ စကားပြောနေစဉ် partial စာသားကို ~၁ စက္ကန့်တစ်ခါ background မှာ ပြန် decode လုပ်ပြီး ပြပေးတယ် (ပြသဖို့သာ — partial decode စာသားက နောက် decode မှာ ပြောင်းတတ်လို့ စကားပြောနေစဉ် ဘာသာပြန်မထုတ်ဘူး၊ အသံနှစ်ခါထွက်တာ/စာတန်းပျောက်တာ မဖြစ်အောင်)။ စကားရပ် 0.6s ငြိမ်တာနဲ့ utterance ပြီးတယ်လို့ သတ်မှတ်ပြီး စာကြောင်းလုံးကို decode/ဘာသာပြန်တယ် (3 စက္ကန့်စကားသံကို ~0.2s၊ 9.5 စက္ကန့်ကို ~0.7s; freococo ထက် ပိုမှန်ပေမယ့် နှေးတယ်)။ စာကြောင်းတွေကြားမှာ ~၁ စက္ကန့်လောက် ရပ်ပြီးပြောရင် စာကြောင်းတစ်ကြောင်းချင်းစီ ပြောပြီးတာနဲ့ ~0.3 စက္ကန့်အတွင်း ဘာသာပြန်ထွက်တယ်။ freococo လို အခြား ASR တွေမှာ စကားရပ် 0.8s ငြိမ်ရင် utterance ပြီးတယ်လို့ သတ်မှတ်ပြီး အဲဒီတစ်ကြောင်းလုံးကို တစ်ခါတည်း ဘာသာပြန်/ပြောတယ် (freococo က partial decode တွေမှာ အရင် syllable တွေ ပြောင်းတတ်လို့ စကားပြောနေစဉ် မထုတ်ဘူး); pause မရှိတဲ့ ဆက်တိုက်မိန့်ခွန်းကို 12s မှာ အတင်းဖြတ်တယ်။ Raj (`MY_ASR=raj`) က စကားပြောနေစဉ် stable text ကနေ စာကြောင်းပြည့်/clause ဖြတ်ပြီး ထုတ်တယ် (settle 1.5s)။ Translator က ယာယီအားဖြင့် **VoxNexus-MT-0.6B GGUF (`mya_Mymr → eng_Latn` — EN→MY မှာ သုံးတဲ့ model ပဲ)** ကို default သုံးတယ်; အရင် **MyanmarTranslator-210M-Pro** ပြန်သုံးချင်ရင် `MY_TRANSLATOR=myanmar ./run.sh ...` ပေးပါ။ **စကားရပ်လိုက်ရင် (audio ငြိမ်တာ 0.8s) စာကြောင်းတစ်ကြောင်း ပြီးတယ်လို့ သတ်မှတ်ပြီး တစ်ကြောင်းလုံး ဘာသာပြန်/ပြောတယ်** (English စာကြောင်းကို clause အလိုက် ခွဲပြီး Kokoro streaming နဲ့ ထုတ်တယ်)။ ဆူညံသံများလို့ pause မဖမ်းနိုင်ရင် transcript 3s မပြောင်းတာကို fallback သုံးတယ်။ **■ Stop** နှိပ်ရင် ချက်ချင်းရပ်တယ် (queue ထဲက အသံတွေ လွှင့်ပစ်ပြီး ဖွင့်နေတဲ့ sentence ကို abort)။ GUI မှာ **Direction** radio နဲ့ ရွေး ဒါမှမဟုတ် CLI မှာ `--direction my2en` ပေးပါ။ ဒီ mode မှာ EN→MY model တွေ မတင်ဘူး။

```bash
./run.sh --direction my2en                 # mic → English voice → BlackHole (virtual mic)
./run.sh --direction my2en --source blackhole --virtual-device "BlackHole 16ch"   # system audio → English → BH 16ch
./run.sh --direction my2en --web           # + LAN English audio stream (Kokoro)
./run.sh --direction my2en --english-only  # မြန်မာ transcript ပဲ (English မပြန်)
./run.sh --direction my2en --no-window     # terminal only
./run.sh --direction my2en --source file --file ../.cache/models/assets/voice-reference.wav   # smoke test
```

**System audio source (MY→EN)** အတွက် — BlackHole 2ch တစ်ခုတည်းကို input ရော output ရော မသုံးနိုင်ပါ (feedback + PortAudio error)။ `brew install --cask blackhole-16ch` နဲ့ BlackHole 16ch ထပ်တင်ပြီး — System audio output ကို Multi-Output (Speakers + **BlackHole 2ch**) ထား၊ GUI မှာ Source = **System audio (BlackHole)**, Audio output = **Speakers** (သို့ Both), Output device = **BlackHole 16ch** ရွေးပါ; OmeTV/OBS ရဲ့ mic ကို BlackHole 16ch ရွေးပါ။ YouTube မြန်မာဗီဒီယိုကို English အသံနဲ့ နားထောင်ချင်ရင် Output device = **MacBook Air Speakers / AirPods** ရွေးပါ (သို့ Browser Stream ရွေးပြီး ဖုန်း/တခြားစက်မှာ နားထောင်ပါ)။ (Mic source အတွက်တော့ BlackHole 2ch တစ်ခုတည်းနဲ့ ရပြီးသား။)

စမ်းသပ်ရန်: OmeTV/OBS (သို့ browser mic test) ရဲ့ microphone ကို **BlackHole 2ch** ရွေးထားပြီး `./run.sh --direction my2en` ကို run ပါ။ မြန်မာလိုပြောရင် terminal မှာ `MY:` (partial) နဲ့ `EN:` စာသားထွက်ပြီး English အသံက BlackHole 2ch ကနေ ထွက်လာမယ်။

Window ကို mouse နဲ့ ဆွဲပြီး နေရာပြောင်းလို့ရတယ်။

ဘာသာပြန်အတွက် `VoxNexus-MT-0.6B-GGUF` ကို တစ် process တည်း ဖွင့်ထားပြီး စာကြောင်းလိုက် stdin/stdout နဲ့ ပို့တယ် — ပထမအကြိမ် model load ~၆ စက္ကန့်၊ နောက်စာကြောင်းတွေ ~၀.၀၆ စက္ကန့်။

## သင်ကိုယ်တိုင် လုပ်ရမယ့် အရာ (BlackHole)

၁။ BlackHole 2ch တင်ပါ (admin password လိုမယ်):

```bash
brew install --cask blackhole-2ch
```

၂။ `Audio MIDI Setup` app ကိုဖွင့်ပြီး —

- `+` → **Create Multi-Output Device** ကိုနှိပ်ပါ
- အသစ်ပေါ်လာတဲ့ device မှာ **MacBook Air Speakers** နဲ့ **BlackHole 2ch** နှစ်ခုလုံးကို tick လုပ်ပါ
- Multi-Output Device ပေါ်မှာ right-click → **Use This Device For Sound Output** ကိုရွေးပါ

၃။ Terminal/အသုံးပြုမယ့် app ကို microphone permission ပေးပါ (System Settings → Privacy & Security → Microphone)။

၄။ စစ်ဆေးပါ —

```bash
./run.sh --list-devices
```

`BlackHole 2ch` ဆိုတဲ့ input device ပေါ်လာရင် အဆင်ပြေပြီ။

## အသုံးပြုနည်း

**Gradio web UI** (browser ကနေ Start/Stop, live subtitle, options အားလုံး) — အဆင့်လိုက် အကျဉ်းချုပ် လမ်းညွှန်ချက်ကို **[GUI_GUIDE.md](GUI_GUIDE.md)** မှာ ကြည့်နိုင်ပါတယ်:

```bash
./run.sh --gui
```

`http://127.0.0.1:7860/` ဖွင့်လာမယ် — **Direction** (English → မြန်မာ / မြန်မာ → English / **🧩 Customize Models** / **🔀 Both Customize** / **🤖 My Robots**) ရွေး၊ Source (**System audio / BlackHole**, **Microphone**) ရွေး၊ **▶ Start** နှိပ်။
UI ကို ရှင်းရှင်းလင်းလင်းထားဖို့ အသုံးပြုနည်း/ရှင်းလင်းချက် စာတွေကို ပုံမှန်အခါ ဖျောက်ထားတယ် — အပေါ်က **📖 အသုံးပြုနည်း / Help ပြရန်** button ကို နှိပ်မှ mode ရှင်းလင်းချက်နဲ့ Setup guide ပေါ်လာမယ်၊ ပြန်နှိပ်ရင် (`✖ အသုံးပြုနည်း ပိတ်ရန်`) ပြန်ပိတ်မယ်။ Dropdown/checkbox တွေရဲ့ label တွေကိုလည်း တိုတိုပဲ ထားထားတယ်။
Direction နှစ်ခုလုံးမှာ controls နဲ့ flow တူတူပဲ — ကွာတာက model တွေနဲ့ output choices ပဲ။ **Audio output** က checkbox ဖြစ်လို့ လိုချင်တာ အားလုံး တစ်ခါတည်း ခြစ်နိုင်တယ် (ဥပမာ Stream + Speakers + Virtual mic)။ Speakers / Device dropdown က MacBook Air Speakers / AirPods စတဲ့ real output တွေပဲ (Auto အပါ) ပြပြီး Virtual mic dropdown က BlackHole device တွေပဲ (2ch/16ch) ပြမယ်; System audio (BlackHole) source အတွက် input သုံးနေတဲ့ device ကို virtual list ကနေ ဖယ်ထားတယ်။ စတင်ရင် Raj → MyanmarTranslator → Kokoro တင်ပြီး ခြစ်ထားတဲ့ output အားလုံးဆီ English အသံ ပို့မယ်။
**🧩 Customize Models** ရွေးရင် အရင်ဆုံး **Input language** (အသံ/မူရင်း ဘာသာစကား — မြန်မာ + Qwen3 ရဲ့ ဘာသာစကား ၃၀) နဲ့ **Output language** (ထွက်လာမယ့် ဘာသာစကား — VoxNexus ရဲ့ ဘာသာစကား ၃၃ မျိုး) ကို ရွေးပါ — ပြီးမှ အဲ့ဒီဘာသာစကားတွေကို လုပ်နိုင်တဲ့ model တွေပဲ dropdown မှာ ပေါ်မယ်: ASR — `Qwen3-ASR-0.6B` (ဘာသာစကား ၃၀၊ မြန်မာ မပါ) / `freococo/myanmar_asr` (မြန်မာ သာ) / `Raj-0.6B` (မြန်မာ + English) / `Nara SAR` (မြန်မာ + English — YeeNyunn/nara-sar, ONNX CPU, utterance-level); Translator — `VoxNexus-MT-0.6B` (ဘာသာစကား ၃၃ မျိုး many-to-many) / `MyanmarTranslator-210M-Pro` (EN ↔ MY သာ) / `MyTranslation-300M-Base` (EN ↔ MY သာ — freococo/MyTranslation_300M_Base, MPS) / Off; TTS — `Howard 0.6B` (မြန်မာအသံ) / `Kokoro-82M am_liam` (English အသံ) / `Nara Mini v1 shoon` (မြန်မာ + English အသံ — YeeNyunn/nara-mini-v1, local ONNX CPU, voice shoon တစ်မျိုးပဲ) / Off။ **ဘာသာစကားတူရွေးရင်** (ဥပမာ English → English / မြန်မာ → မြန်မာ) Translator မလိုဘဲ ("မလိုပါ (ဘာသာတူ)") TTS က မူရင်းစာသားကို ဖတ်မယ်။ TTS voice က Output language နဲ့ မကိုက်ရင် note မှာ သတိပေးချက် ပြမယ် (Output = English ဆိုရင် Kokoro၊ မြန်မာ ဆိုရင် Howard ကို အလိုအလျောက် ရွေးပေးတယ်; ကိုယ်တိုင် ရွေးထားတဲ့ voice ကို မပြောင်းဘူး)။ Translator = Off ဆိုရင် ဘာသာမပြန်ဘဲ စာသားပဲ ပြမယ် (အသံမထုတ်)။ Output box နှစ်ခုရဲ့ label တွေက ရွေးထားတဲ့ ဘာသာစကားအတိုင်း ပြောင်းတယ် (ဥပမာ English → Japanese ဆိုရင် အပေါ် English၊ အောက် Japanese)။ နောက်ဆုံးရွေးထားတဲ့ ဘာသာစကား + model တွေကို `.cache/custom_models.json` မှာ သိမ်းထားလို့ page reload / app restart လုပ်လည်း ပြန်ရွေးစရာ မလိုဘူး (အရင် format နဲ့ သိမ်းထားတာလည်း အလိုအလျောက် ပြောင်းပေးတယ်)။ **ရွေးချယ်မှုတစ်ခုခု ပြောင်းတိုင်း (ဘာသာစကား · ASR · Translator · TTS · Customize ကို ရွေးတာနဲ့) Start မနှိပ်ရဘဲ ချက်ချင်း save ဖြစ်တယ်** — ဥပမာ TTS ကို `Nara Mini v1 shoon` ရွေးပြီး ပြန်ထွက်လိုက်လည်း နောက်တစ်ခါ ဝင်တဲ့အခါ Nara ပဲ ပြန်ပေါ်တယ်။
**🔀 Both Customize** ရွေးရင် **EN→MY နဲ့ MY→EN ကို စက်တစ်လုံးတည်းမှာ တပြိုင်တည်း** run မယ် — OmeTV / Google Meet / Facebook မှာ English ပြောတဲ့သူနဲ့ စကားပြောရာမှာ ကိုယ်က မြန်မာလိုပြောရင် ဟိုဘက်က English ကြားမယ်၊ ဟိုဘက်က English ပြောရင် ကိုယ် မြန်မာလို ကြားမယ်။ ဦးတည်ချက်တစ်ခုစီမှာ translator/TTS instance သီးခြားစီသုံးလို့ တစ်ဖက်ကို တစ်ဖက် စောင့်မနေရဘူး။ **EN→MY**: System audio (BlackHole 2ch — Multi-Output Device ကနေ ယူ) → Qwen3-ASR → Translator → TTS → **Speaker / Output device** (AirPods / Headphone ရွေးပါ)။ **MY→EN**: **Microphone** (ရွေးထားတဲ့ mic) → freococo/Raj/Nara SAR → Translator → TTS → **Virtual mic** (BlackHole 16ch — OmeTV/Meet/Facebook ရဲ့ Microphone ကို ဒီ device ရွေးပါ)။ Model ရွေးချယ်စရာတွေ — EN→MY: ASR (လက်ရှိ Qwen3-ASR-0.6B တစ်မျိုးတည်း — နောက်ပိုင်း model အသစ်ရှိလာရင် dropdown မှာ ထပ်ပေါ်မယ်), Translator (VoxNexus / MyanmarTranslator / MyTranslation-300M), TTS (Howard / Nara / Off); MY→EN: ASR (freococo / Raj / Nara SAR), Translator (VoxNexus / MyanmarTranslator / MyTranslation-300M), TTS (Kokoro / Nara / Off)။ Default က lightweight အစုံ — `Qwen3-ASR → MyTranslation-300M-Base → Nara Mini v1` (EN→MY) နဲ့ `freococo → MyanmarTranslator-210M-Pro → Kokoro-82M` (MY→EN)။ Both mode မှာ Audio output checkbox တွေနဲ့ Source radio ကို ဖျောက်ထားပြီး mic / speaker / virtual device dropdown တွေကို အမြဲ ရွေးလို့ရတယ် (speaker dropdown မှာ AirPods/Headphone ရွေးပါ)။ ⚠️ **နားကြပ်သုံးပါ (AirPods)** — EN→MY မြန်မာအသံကို speaker ကနေ ထုတ်ပြီး mic ထဲ ပြန်ဝင်ရင် echo ဖြစ်မယ် (MY→EN က အဲဒီအသံကို ပြန်ဘာသာပြန်တတ်တယ်)။ BlackHole 2ch (system input) နဲ့ virtual mic (BlackHole 16ch) က မတူတဲ့ device ဖြစ်ရမယ် — မရှိရင် `brew install --cask blackhole-16ch`။ History မှာ စာကြောင်းတိုင်း `[en2my]` / `[my2en]` လို့ တပ်ပြပြီး status က `EN→MY: … · MY→EN: …` နှစ်ဖက်လုံး ပြမယ်။ စာသား box တွေကို **နှစ်စုံ** ပြမယ် — **🔊 သူများပြောတာ (EN→MY)**: English မူရင်း → မြန်မာ ဘာသာပြန်; **🎤 ကိုယ်ပြောတာ (MY→EN)**: မြန်မာ မူရင်း → English ဘာသာပြန်။ Options မှာ **Floating subtitle window** ခြစ်ထားရင် floating subtitle window **နှစ်ခု** ပေါ်မယ် (EN→MY window က အောက်မှာ၊ MY→EN window က အပေါ်မှာ ရွှေ့ထားပြီး တစ်ခုနဲ့တစ်ခု မထပ်အောင် လုပ်ထားတယ်; နှစ်ခုလုံးကို mouse နဲ့ ဆွဲရွှေ့လို့ရတယ်)။ ရွေးထားတဲ့ model နဲ့ device တွေကို `.cache/both_models.json` / `.cache/both_routing.json` မှာ အလိုအလျောက် သိမ်းထားတယ်။ စက်တစ်လုံးတည်းမှာ model ၆ ခု တင်ရတာမို့ RSS ~1.7–2.0 GB (peak ~3.1 GB) လောက် သုံးတယ် — Chrome tab တွေ ပိတ်ထားတာ ပိုကောင်းတယ်။
**🎤 Push-to-talk overlay (hold to talk)** — Options က **🎤 Push-to-talk overlay (MY→EN / Customize — ဖိထားမှ ဖမ်း)** checkbox (default ပိတ်) ကို ခြစ်ထားရင် session စတဲ့အခါ ညာဘက်အပေါ်ထောင့်မှာ **🎤 ဖိထားပြီး ပြောပါ** ဆိုတဲ့ ခလုတ်လေး ပေါ်လာမယ် (Chrome/OmeTV ကို fullscreen ထားလည်း ပေါ်နေမယ်၊ နှိပ်လည်း focus မပြောင်းဘူး)။ **ဖိထားစဉ်ပဲ** MY→EN leg နဲ့ **Customize Models (Source = Microphone)** က mic ကို နားထောင်ပြီး လွှတ်လိုက်တာနဲ့ ချက်ချင်း ဘာသာပြန်ပို့မယ် (pause/settle စောင့်စရာမလို) — လွှတ်ထားချိန်မှာ အပြင်သံ/တခြားလူစကား/တီဗီသံ ဘာမှ မဝင်တော့ဘူး။ စကားမပြောဘဲ နှိပ်မိတာနဲ့ ဆူညံသံပဲ ဆိုရင် ဘာမှ မပို့ဘဲ ပစ်တယ်။ EN→MY leg (ဟိုဘက်လူစကား နားထောင်တဲ့ဘက်) ကိုတော့ မထိဘူး — ဆက်နားထောင်နေတယ်။ ခလုတ်ကို ဖိထားစဉ် အနီရောင် **● ဖမ်းနေတယ်…**၊ လွှတ်လိုက်ရင် **⏳ ဘာသာပြန်နေတယ်…** ပြတယ်။ Checkbox ကို ခြစ်/ဖြုတ်ထားတာ `.cache/ui_settings.json` မှာ သိမ်းထားတယ်။ ခလုတ်အပေါ်က အစက်လေး ၃ ခုပါ bar ကို ဖိဆွဲပြီး screen ပေါ်မှာ လိုချင်တဲ့နေရာ ရွှေ့နိုင်တယ် — ရွှေ့ထားတဲ့နေရာကို မှတ်ထားပြီး နောက် session မှာ အတိုင်းပြန်ပေါ်တယ်။
**⌨️ Write-to-talk window (စာသားရိုက်ပြီး ပြော)** — Push-to-talk လိုပဲ Options က **⌨️ Write-to-talk window (MY→EN / Customize — စာသားရိုက်ပြီး ပို့)** checkbox (default ပိတ်) ကို ခြစ်ထားရင် **▶ Start** နှိပ်တဲ့အခါ သီးခြား text-field window တစ်ခု ပေါ်လာမယ် (PTT window နဲ့ မတူတဲ့ window အသစ် — နှစ်ခုလုံး ခြစ်ထားရင် နှစ်ခုလုံး ပေါ်မယ်)။ Window ထဲမှာ စာသားရိုက်ပြီး **Enter** နှိပ်လိုက်ရင် mic မဖမ်းဘဲ၊ ASR မသုံးဘဲ အဲဒီစာသားကို ချက်ချင်း ဘာသာပြန်/TTS ပို့မယ် — ညဘက်လို တိတ်ဆိတ်ချိန် စာရိုက်ပြီး တစ်ဖက်ကို အသံထွက်စေချင်တဲ့အခါ သုံးရန်။ **MY→EN** leg (Both ရဲ့ MY→EN leg အပါ) နဲ့ **Customize Models (Source = Microphone — ဘယ် language pair မဆို)** တို့မှာ အလုပ်လုပ်တယ်; ပုံမှန် EN→MY နဲ့ system audio (BlackHole) session တွေမှာ မပေါ်ဘူး။ Window ထဲက **✓ ဘာသာပြန်** checkbox (default ON) — ON ဆိုရင် ရွေးထားတဲ့ input language ကနေ output language ကို ဘာသာပြန်ပြီး TTS ဖတ်မယ်; OFF ဆိုရင် ရိုက်ထားတဲ့စာသားကို output language အတိုင်း တိုက်ရိုက်ဖတ်မယ် (ဘာသာမပြန်)။ Enter နှိပ်ပြီးရင် focus က text field ထဲမှာပဲ ဆက်ရှိလို့ ဆက်ရိုက်လို့ရတယ် (Esc သို့မဟုတ် အပြင်နှိပ်မှ focus လွှတ်မယ်)။ ပို့ပြီးရင် **⏳ …** → **✓ ပို့ပြီး** (မပို့ရင် **⚠️ မပို့ရ**) ခဏပြမယ်။ ရိုက်ထည့်တဲ့စာသားကို ဘာသာပြန် → TTS → subtitle window / stream / speakers / virtual mic + history အားလုံးကို ပို့မယ် (TTS off / audio output မခြစ်ရင် စာသား + history ပဲ)။ Write ခြစ်ပြီး PTT မခြစ်ရင် session တစ်ခုလုံး mic ကို လုံးဝမဖမ်းဘူး — ရိုက်ထည့်တာပဲ ပို့မယ် (status က **⌨️ Write — စာသားရိုက်ပြီး ပို့**); PTT နဲ့ တွဲခြစ်ရင်တော့ နှစ်ခုလုံး အလုပ်လုပ်တယ်။ Window ကို အပေါ်က အစက်လေး ၃ ခုပါ bar ကနေ ဖိဆွဲရွှေ့နိုင်ပြီး ရွှေ့ထားတဲ့နေရာ (`.cache/write_window.json`) နဲ့ checkbox အခြေအနေ (`.cache/write_settings.json`) ကို မှတ်ထားတယ်။
**🤖 My Robots (မြန်မာပြော → AI ဖြေ → မြန်မာအသံ)** — Direction မှာ **🤖 My Robots (မြန်မာပြော → AI ဖြေ)** ရွေးပါ။ လမ်းကြောင်းက **မြန်မာ ASR → Translator (MY→EN) → Ollama LLM (URL ထဲက server, think mode မပါ) → Translator (EN→MY) → မြန်မာ TTS**။ Translator နှစ်ခုကို အမျိုးအစား တူတူ (ဥပမာ VoxNexus ချင်း) ဒါမှမဟုတ် မတူတာ (ဥပမာ MY→EN အတွက် MyanmarTranslator၊ EN→MY အတွက် VoxNexus) ရွေးနိုင်တယ်။ **Ollama URL** (default `http://127.0.0.1:11434` — LAN/အခြား machine ကနေလည်း ရ) နဲ့ **Ollama model** (`bonsai-2:4b` စသည် — `ollama run bonsai-2:4b --think=false` လိုမျိုး think mode မပါဘဲ ခေါ်တယ်) ကို ထည့်ပြီး **🔄 စစ်ဆေး / မော်ဒယ်စာရင်း** နှိပ်ရင် server ပေါ်က model စာရင်း ထုတ်ပြမယ်; **🎭 Role-play / System prompt** — Robot ရဲ့ ဇာတ်ကောင် သို့မဟုတ် စကားပြောဟန် သတ်မှတ်ချင်ရင် **🎭 Role-play — ဇာတ်ကောင် / အခြေအနေ** text field ထဲမှာ ကြိုရေးထားပါ (ဥပမာ `You are a pirate captain. Reply in playful pirate slang.` သို့ `You are a patient English teacher in Yangon. Ask me one follow-up question after each answer.`)။ **Start နှိပ်တိုင်း** အဲဒီစာသားကို **System prompt — အခြေခံ ညွှန်ကြားချက်** နောက်မှာ အလိုလို ပေါင်းထည့်ပြီး LLM ဆီ `system` message အဖြစ် ပို့တယ် (အခြေခံ prompt က အတိုအထွာ English ဖြေချက်/TTS နဲ့ ကိုက်အောင် ထိန်းထားတယ်)။ နှစ်ခုလုံးကို ရိုက်ထည့်တာနဲ့ **auto-save** ဖြစ်ပြီး page reload / app restart လုပ်လည်း အတိုင်းပြန်ပေါ်တယ်; session run နေစဉ်ပြောင်းလည်း နောက်အလှည့်ကစပြီး အသစ်ကို သုံးမယ်။ **မှတ်မိမယ့် စကားအလှည့် (turns)** ကိုလည်း ရွေးလို့ရတယ်။ ပြောရန် **Push-to-talk** (Options က checkbox; Write မခြစ်ထားရင် robot mode မှာ PTT ကို အလိုလို ဖွင့်ထားတယ်) သို့မဟုတ် **Write-to-talk** (စာရိုက်ပြီး Enter) ကိုပဲ သုံးတယ် — robot စဉ်းစားနေ/ပြောနေချိန်မှာ mic ကို လုံးဝ မဖမ်းဘူး (echo မဝင်၊ speaker နဲ့တောင် ရ)။ Write window ရဲ့ **✓ ဘာသာပြန်** — ON ဆိုရင် ရိုက်တဲ့စာသားကို MY→EN ဘာသာပြန်ပြီး LLM ဆီပို့; OFF ဆိုရင် ရိုက်တဲ့စာသားအတိုင်း LLM ဆီ တိုက်ရိုက်ပို့ (MY→EN translator ကို ကျော်; LLM ရဲ့ အဖြေကိုတော့ မြန်မာစာသား ပါပြီးသားမဟုတ်ရင် EN→MY ဘာသာပြန်ပြီးမှ ဖတ်တယ်)။ Robot ဖြေနေချိန် ထပ်ပို့ရင် (PTT ဖိ / စာရိုက်) **ignore** ဖြစ်မယ် — ပြီးမှ ပြန်ပို့ပါ (v1 — barge-in မရှိသေးဘူး); အနေအထားက **🤖 ဖြေနေတယ် — ခဏစောင့်ပါ …** ပြမယ်။ စာသား box ၃ ခု — **🎤 ကိုယ်ပြောတာ (မြန်မာ)** → **🤖 Robot (English)** → **🤖 Robot (မြန်မာ)** — နဲ့ **🧹 Robot မှတ်တမ်း ရှင်းရန်** button ပါတယ် (history ကို memory ထဲမှာပဲ သိမ်းတယ်; app restart ရင် ပြန်စတယ်)။ Robot mode မှာ **Floating subtitle window** ကို default ပိတ်ထားပြီး checkbox ကိုလည်း ဖျောက်ထားတယ် (စာသားကို box ၃ ခု + avatar bubble မှာ ပြတယ်)။ အသံမထွက်စေချင်ရင် Audio output အကုန် မခြစ်ပါနဲ့ — စာသားပဲ ပြမယ်။ ရွေးချယ်မှုတွေကို `.cache/robots_models.json` / `.cache/robots_routing.json` မှာ save ထားတယ်။ ⚠️ Ollama မဖွင့်ထားရင် / model မရှိရင် History မှာ `⚠️ …` နဲ့ ပြမယ် (`ollama pull <model>` လုပ်ပါ)။
**🎭 3D Avatar (My Robots) — စက်ရုပ်ရဲ့ မျက်နှာကို 3D VRM model နဲ့ ပြမယ်** — My Robots Start လုပ်ထားရင် LAN server (`:8765`) ပေါ် `http://127.0.0.1:8765/avatar/` (သို့ GUI ရဲ့ လင့်ခ်) ဖွင့်ထားလိုက်ရင် VRM avatar ကို တွေ့ရမယ်။ Viewer က **အသံမထုတ်ဘဲ ပြသသက်သက်** ပဲ — Robot ရဲ့ စကားသံ (TTS `/pcm` stream) ကို နားထောင်ပြီး ပါးစပ် lip-sync (အသံအတိုးအကျယ်နဲ့ သရသံအလိုက် viseme `aa/ih/ee/oh/ou` ရောစပ်ပြီး ပါးစပ်ပွင့်/ပိတ် သိသိသာသာ လှုပ်ရှား — speakers/virtual mic ကြားရတဲ့ အသံနဲ့ အမီလိုက်အောင် `/pcm?rate=1` ကို သုံးတယ်; Robot အဖြေစာသား ရောက်တာနဲ့ avatar က `speaking` ဟန် ပြောင်းတယ်)၊ မျက်တောင်ခတ်၊ အသက်ရှူ၊ **အခြေအနေအလိုက် ဟန်** (အသင့် 🤖 / နားထောင်နေတယ် 🎙 / စဉ်းစားနေတယ် ⏳ / ပြောနေတယ် 🔊) စတဲ့ state တွေကို SSE နဲ့ ပို့တယ်။ **စာတန်း (subtitle) က default ပိတ်ထားတယ်** — page ရဲ့ ညာဘက်အပေါ်ထောင့်က **⚙️ Settings** ကို နှိပ်ပြီး **💬 စာတန်း · Show subtitles** ကို ဖွင့်မှ အောက်ခြေက subtitle-style caption bar (🤖 AI badge နဲ့) ထဲမှာ Robot အဖြေစာသား + အဲဒီအပေါ်က pill လေးမှာ ကိုယ်ပြောတာကို ပြမယ်။ ရွေးချယ်မှုကို browser (localStorage) မှာ သိမ်းထားတယ်။ ကိုယ်ပိုင် VRM model ကို `<workspace>/.cache/avatar/default.vrm` (သို့ အဲဒီ folder ထဲက `.vrm` ဖိုင်တွေ — အမည်နဲ့ ရွေးချယ်နိုင်တယ်) ထည့်လိုက်ရုံနဲ့ ရမယ် — model ဖိုင်တွေကို git ထဲ မထည့်ဘူး။ Viewer ကို `avatar/` folder ထဲမှာ သီးခြား Vite (React + three.js + `@pixiv/three-vrm`) app အနေနဲ့ ရေးထားပြီး `./run.sh` က `avatar/dist` မရှိရင် / source ပြောင်းထားရင် `npm install` + `npm run build` ကို အလိုလို လုပ်ပေးတယ် (Node.js မရှိရင် viewer မရသက်သက်၊ ကျန်အားလုံး ပုံမှန်အလုပ်လုပ်တယ်)။ **ခံစားချက် (mood) → avatar မျက်နှာ** — LLM က ပြန်စာအဆုံးမှာ `[mood:happy]` စတဲ့ tag တစ်ခု (neutral / happy / sad / angry / surprised / relaxed) ထည့်ဖို့ system prompt ထဲမှာ အလိုလို ညွှန်ကြားထားပြီး၊ tag ကို စာသား/အသံ/မှတ်တမ်း မထည့်ဘဲ ဖြတ်ထုတ်ပြီးမှ avatar ရဲ့ မျက်နှာအမူအရာ (expression) အပြင် ခေါင်းလှည့်/ကိုယ်ဟန်/လက်ဟန် အနည်းငယ်ကိုပါ (emotion အလိုက် — ဥပမာ happy = ခေါင်းအနည်းငယ်မော့ + လက်ဖွင့်၊ sad = ခေါင်းငုံ့ + ပခုံးငိုက် + လက်တွင်းသိပ်၊ surprised = ခေါင်းမော့ + လက်ဖွင့်၊ angry = ခေါင်းကိုင်း + တုန်ခါမှုအနည်းငယ်) ချိန်တယ် (အလှည့်အသစ်စတိုင်း neutral ပြန်)။ Hand gesture / လက်ဟန် (code နဲ့ပဲ — `.vrma` ဖိုင် မလို): session စတင်ချိန် ညာလက်နဲ့ လက်ပြ (wave) ~၂ စက္ကန့်၊ စဉ်းစားနေချိန် လက်ကို မေးစေ့ဘက်မြှောက်၊ ပြောနေချိန် လက်နှစ်ဖက် ဗိုက်ရှေ့မှာ စကားနဲ့အတူ လှုပ်ရှား၊ နားထောင်နေချိန် ခေါင်းညိတ်။ **VRM model မရှိသေးရင်** (repo ထဲ model ဖိုင် မပါဘူး) — page ရဲ့ **⚙️ Settings** (သို့ model မတွေ့ကြော်ငြာ overlay) ထဲက **📁 .vrm ဖိုင် ရွေးထည့်** ခလုတ်နဲ့ ကိုယ့်စက်ထဲက `.vrm` ဖိုင်ကို upload လုပ်လိုက်ရုံနဲ့ `.cache/avatar/` ထဲ သိမ်းပြီး ချက်ချင်းပြမယ်။ ⚙️ Settings ထဲက dropdown နဲ့ model ရွေးလို့ရတယ် (browser တစ်ခုချင်းစီ မှတ်ထားတယ်)။ GUI ရဲ့ My Robots section မှာ **🎭 Avatar model** dropdown လည်း ပါတယ် — အဲဒါက default ကို `.cache/avatar_model.json` မှာ သိမ်းတယ်။ မကြိုက်တဲ့ model ကို ဖျက်ချင်ရင် ⚙️ Settings ထဲက dropdown ဘေးက **🗑** ခလုတ် (confirm မေးမယ်) သို့မဟုတ် GUI က **🗑 ရွေးထားတဲ့ model ဖျက်** (အရင် အတည်ပြု checkbox ခြစ်ရမယ်) နဲ့ ဖျက်နိုင်တယ် — ဖိုင်က `.cache/avatar/` ထဲက အပြီးဖျက်ပါမယ်။ **ကင်မရာ** — left-drag = လှည့်ကြည့်၊ right-drag = ရွှေ့ကြည့်၊ wheel = zoom၊ double-click (သို့ Settings → `⟲ ကြည့်ပုံ ပြန်ထားရန်`) = ပြန်ထားရန် — အားလုံး ကြည့်ပုံသက်သက်သာ၊ robot ကို မသက်ရောက်ဘူး။ **Avatar ကို mouse နဲ့ ထိရင် တုံ့ပြန်တယ်** — hover လုပ်ရင် မျက်လုံးနဲ့ ခေါင်းက cursor ကို လိုက်ကြည့်တယ်; drag မလုပ်ဘဲ click နှိပ်ရင် နေရာအလိုက် (ခေါင်း / မျက်နှာ / ကိုယ်) အမူအရာ (surprised / happy / angry) + ခန္ဓာကိုယ်လှုပ်ရှားမှုအနည်းငယ် + မြန်မာစာသား ပူဖောင်းလေး ပေါ်တယ်။ `.cache/avatar/voice/` ထဲမှာ တုံ့ပြန်သံ ဖိုင်တွေ ရှိရင် အဲဒီအသံကို viewer ထဲမှာ ချက်ချင်းဖွင့်ပြီး ပါးစပ်က အသံနဲ့အတူ လိုက်ရွှေ့တယ် (`PYTHONPATH=src python -m myanmar_live_translator.avatar_voice --tts nara` နဲ့ ကိုယ်တိုင် ထုတ်ထားနိုင်တယ်; အသံဖိုင် မရှိရင် စာသား + အမူအရာပဲ ပြတယ်)။ **ဉာဏ်ရည်တုနဲ့ ကိုယ်ပိုင်တုံ့ပြန်စကား (LLM poke reply)** — အဲဒီ canned စာသားအပြင် ~၂–၅ စက္ကန့်အကြာမှာ My Robots mode သုံးနေတဲ့ Ollama model (URL / model / System prompt / 🎭 Role-play အတူတူ) က ဇာတ်ကောင်နဲ့ ကိုက်ညီတဲ့ အင်္ဂလိပ်စကားတစ်ကြောင်း (၅–၁၂ လုံး) ရေးပြီး app က မြန်မာပြန်ကာ အသံ clip (`poke-<hash>.wav`, cache) နဲ့အတူ **အဝါရောင် ပူဖောင်း** နဲ့ အစားထိုးပြမယ်; reply ရဲ့ mood tag က အမူအရာကိုပါ ချိန်တယ်။ Robot က စဉ်းစားနေချိန် (thinking) မှာ poke reply ကို ကျော်သွားတယ်။ ပိတ်ချင်ရင် `AVATAR_POKE_LLM=0` (LLM မသုံး) / `AVATAR_POKE_TTS=off` (အသံမထုတ်) ပေးပါ။ My Robots session မဖွင့်ထားရင် EN→MY အတွက် VoxNexus ကို သီးခြား အလိုအလျောက် တင်တယ်။
Run နေစဉ် button က **■ Stop** ဖြစ်သွားမယ် (toggle button တစ်ခုတည်း) — ပြန်နှိပ်ရင် ရပ်မယ်။
ASR (Raj) က နောက်ခံအသံတိတ်/ဆူညံသံပေါ် တစ်ခုတည်းသော စကားစုကို ထပ်ခါထပ်ခါ ထုတ်နေတာ (hallucination loop) တွေ့ရင် အဲဒါကို တစ်ခါတည်းသာ ပြပြီး ASR session ကို အလိုအလျောက် ပြန်စပေးတယ် — ထပ်ကာထပ်ကာ ဘာသာပြန်/အသံထုတ်ပြီး RAM နဲ့ CPU တက်လာတာမျိုး မဖြစ်တော့ဘူး။
ဒါ့အပြင် VAD က အဲဒီ utterance အတွင်း လူအသံ တစ်ချက်မှ မကြားရဘဲ ASR ထုတ်လိုက်တဲ့ စာသား (တိတ်ဆိတ်ချိန် hallucination) ကို ပြလည်းမပြ၊ ဘာသာပြန်လည်းမလုပ်၊ အသံလည်းမထုတ်ဘဲ ပစ်လိုက်ပြီး ASR session ကို အစကနေ ပြန်စပေးတယ် — ဒါကြောင့် loop မဖြစ်ခင်ကတည်းက ဆူညံ/တိတ်ဆိတ်ချိန် အတုအယောင်စာသားတွေ မထွက်တော့ဘူး။
**Diagnostics / အခြေအနေ တိုင်းတာချက်** box မှာ run နေစဉ် အချက်အလက် ပြတယ် — ASR · Translate · TTS ရဲ့ နောက်ဆုံး/ပျမ်းမျှ latency (ms), ဘယ်အကြောင်းကြောင့် စာကြောင်း/အသံ ပစ်လိုက်တယ်ဆိုတဲ့ drop count (TTS queue, translate queue, speaker backlog, browser queue, no-voice, loop guard), input RMS နဲ့ VAD noise floor, ပြီးတော့ process ရဲ့ လက်ရှိ/အမြင့်ဆုံး memory (RSS)။ တစ်ခုခု နှေးနေတာ ဒါမှမဟုတ် RAM တက်နေတာ ဒီ box ကနေ ချက်ချင်း သိနိုင်တယ် — အရင်လို တိတ်တဆိတ် ပစ်နေတာ မဟုတ်တော့ဘူး။ Session အသစ် Start လုပ်တိုင်း ဂဏန်းတွေ အသစ်ပြန်စတယ်။ Options ထဲက **Advanced diagnostics / အဆင့်မြင့် တိုင်းတာချက်** ကို ဖွင့်ရင် အောက်မှာ နောက်တစ်ခု ပေါ်လာတယ် — p95 latency, လက်ရှိ queue depth (TTS / translate / speaker backlog / browser / capture), stage အလိုက် error count, uptime နဲ့ လုပ်ဆောင်ချက်အရေအတွက်။ Browser ဖက်က ၄ စက္ကန့် backlog drop ကိုလည်း LAN page က Mac ဆီ ပြန်ပို့လို့ အဲဒီ drop ပါ ရေတွက်ပေးတယ်။ Default က ပိတ်ထားလို့ ပုံမှန်အသုံးမှာ စာကြောင်း မရှုပ်ဘူး။

Start နှိပ်ပြီးရင် Translator → ASR → Howard TTS ကို **အရင်တင်ပြီးမှ** capture စတယ် (status မှာ အဆင့်တိုင်း ပြမယ်၊ ပထမအကြိမ် ~20–40s ကြာနိုင်တယ်) — ဒါကြောင့် ပထမဆုံးစာကြောင်းတွေကတည်းက ဘာသာပြန်ပြီး အသံထွက်ပါတယ်။
System audio က စက်ထဲက ထွက်နေတဲ့ အသံအားလုံးကို ဖမ်းတာမို့ Chrome ပဲမဟုတ်ဘဲ VLC, QuickTime စတဲ့ player တွေနဲ့ ဖွင့်ထားတာလည်း ရတယ်။
**Microphone** ရွေးရင် mic input dropdown ပေါ်လာမယ် — `Auto (system default input)` ဒါမှမဟုတ် စက်မှာ ရှိတဲ့ mic တစ်ခ်ခု (iPhone Microphone, MacBook Air Microphone စသည်) ကို ရွေးလို့ရတယ်။
Options ထဲမှာ ဘာသာပြန်ပိတ်တဲ့ checkbox (EN→MY: **English only**, MY→EN: **မြန်မာစာသားပဲ ပြ**), floating window နဲ့ **Audio output** (အသံထွက်ပေါက် — checkbox, direction အားလုံးအတွက်) ရွေးလို့ရတယ် — လိုချင်တာ **အားလုံး အမှန်ခြစ်**နိုင်တယ် (ဘာမှ မခြစ်ရင် စာသားပဲ၊ TTS မတင်):
- **Browser Stream (LAN page)** — **default** — TTS အသံကို `/pcm` LAN page ကနေ နားထောင် (`http://<Mac-IP>:8765/`); MY→EN မှာ page က English စာသားကို အကြီး၊ မြန်မာစာသားကို အသေးနဲ့ ပြမယ်
- **Speakers / Device** — Mac ရဲ့ output device ကနေ တိုက်ရိုက်ထုတ် (MacBook Air Speakers, AirPods, Bluetooth speaker စသည် — dropdown မှာ Auto = system default output; 🔄 refresh နှိပ်ရင် အသစ်ထိုးထားတဲ့ device ပေါ်လာမယ်)
- **🎙 Virtual mic (BlackHole)** — TTS အသံကို BlackHole (virtual mic) ထဲ ပို့ပြီး OmeTV / OBS / Zoom စတဲ့ app တွေရဲ့ **microphone အဖြစ်** သုံးနိုင်တယ် — EN→MY · Customize · MY→EN အားလုံးမှာ ရတယ်။ ခြစ်လိုက်ရင် **Virtual mic device (BlackHole)** dropdown ပေါ်လာမယ် (BlackHole 2ch/16ch ပဲ); System audio (BlackHole) source အတွက် input သုံးနေတဲ့ device ကို ဖယ်ထားပြီး BlackHole 16ch ကို ရွေးပေးမယ် (input နဲ့ output မတူရ) — BlackHole 16ch မရှိရင် `brew install --cask blackhole-16ch` နဲ့ ထပ်တင်ပါ။
- **Both** option မလိုတော့ဘူး — Stream နဲ့ Speakers (နဲ့ Virtual mic) ကို တစ်ခါတည်း ခြစ်လို့ရတယ်။
- Speakers / Device list မှာ BlackHole/Multi-Output ကို ရည်ရွယ်ချက်ရှိရှိ ဖယ်ထားတယ် (TTS အသံ ပြန်ဖမ်းမိတာ မဖြစ်ရအောင်)
- ရွေးထားတဲ့ checkbox နဲ့ device တွေကို `.cache/output_settings.json` မှာ အလိုအလျောက် သိမ်းထားလို့ page reload / app restart လုပ်လည်း အတိုင်း ပြန်ပေါ်တယ် (ဖိုင်မရှိရင် default = Browser Stream, Auto)
- **🔄 Refresh device list (mic + output)** button — AirPods/Bluetooth/mic အသစ်ထိုးပြီး စာရင်း မပြင်ရင် နှိပ်ပါ (mic/speaker/virtual dropdown တစ်ခုချင်းစီမှာလည်း refresh button ရှိတယ်)
- TTS speed slider က Browser Stream အတွက်ပဲ (Speakers က natural speed)
Audio stream ဖွင့်ထားရင် LAN device အတွက် URL (`http://<Mac-IP>:8765/`) ကို page မှာ ပြပေးမယ်။
LAN page ဖွင့်လိုက်တာနဲ့ အသံကို auto-play စမ်းမယ် (ခလုတ် မပါ) — browser က autoplay တားထားရင် မျက်နှာပြင်ကို တစ်ချက်တို့ရုံနဲ့ စဖွင့်မယ်။ စာသားက screen အလယ်မှာ ပြမယ်။ ဖုန်း screen မပိတ်အောင် wake lock ထိန်းထားပြီး Mac ဘက်မှာ session run နေစဉ် `caffeinate` နဲ့ နိုးနေစေမယ် (screen ပိတ်လည်း အသံ stream ဆက်ရမယ်)။
ဘာသာပြန်စာကြောင်း **အဆုံး** က `သည်` (ဥပမာ `...သည်။` သို့မဟုတ် `...သည်`) ကို `ပါတယ်` အလိုအလျောက် အစားထိုးပေးတယ် (စာသား၊ floating subtitle နဲ့ TTS အားလုံးမှာ) — စာဖတ်သံမဟုတ်ဘဲ နားထောင်ရ ပိုနွေးထွေးတယ်။ စာကြောင်းအလယ်က `သည်` တို့၊ `သည်း`/`သည့်` တို့ကိုတော့ မထိဘူး။

BlackHole ကနေ တိုက်ရိုက်ဖမ်းပြီး **English + မြန်မာ** ထုတ်ရန်:

```bash
./run.sh --source blackhole
```

BlackHole မရှိသေးရင် ရိုးရိုး mic နဲ့ စမ်းလို့ရတယ်:

```bash
./run.sh --source mic
```

မော်ဒယ်မတင်ဘဲ capture/VAD ကိုပဲ စမ်းချင်ရင်:

```bash
./run.sh --source mic --no-asr
```

အသံဖိုင်နဲ့ စမ်းချင်ရင်:

```bash
./run.sh --source file --file /path/to/clip.wav
```

Window ကို mouse နဲ့ ဆွဲပြီး စိတ်ကြိုက်နေရာ ထားလို့ရပါတယ်။ Terminal ပဲ လိုချင်ရင်:

```bash
./run.sh --source blackhole --no-window
```

English စာသားပဲ လိုချင်ရင်:

```bash
./run.sh --source blackhole --english-only
```

ရပ်ချင်ရင် `Ctrl+C` နှိပ်ပါ။ ထွက်လာမယ့် ပုံစံ:

```
[00:38:23] EN: The father looked at the watch and said, "Take it to the market."
[00:38:23] MY: ဖခင်က နာရီကိုကြည့်ပြီး "ဒါကို ဈေးကို ယူသွားပါ" ဟု ပြောလိုက်သည်။
```

## Audio-only stream (default — server က အသံ stream လုပ်ပေးတယ်)

Browser မှာ model မတင်ချင်ရင် **ဒီနည်းကိုပဲ သုံးပါ**။ Server က Howard 0.6B နဲ့ မြန်မာအသံထုတ်ပြီး `/pcm` (raw PCM) / `/stream` (MP3) ကနေ ဆက်တိုက် ပို့ပေးတယ် — browser မှာ ဘာမှ download မလိုဘူး။

```bash
./run.sh --source blackhole --web
```

LAN ထဲက စက်ကနေ `http://<ဒီ-Mac ရဲ့-LAN-IP>:8765/` ဖွင့်ပြီး **Play Burmese audio** ကိုနှိပ်ရုံပါ။

- **မြန်မာစာကတော့ အရင်အတိုင်း ချက်ချင်းပြတယ်** — main server ရဲ့ real-time overlay ကို မပြောင်းထားပါဘူး။
- Howard ကို **streaming mode** (`stream=True`, ~၀.၂၅ စက္ကန့် chunk) နဲ့ ခေါ်တယ် — စာကြောင်းတစ်ခုလုံး ပြီးမစောင့်ဘဲ **ပထမအသံ chunk ~၀.၄ စက္ကန့်မှာ စထွက်တယ်** (အရင် ၃ စက္ကန့်ချီ နောက်ကျတာကနေ သက်သာသွားတယ်)။
- Browser page က `/pcm` ကနေ raw PCM ကို တိုက်ရိုက်ဖတ်ပြီး **Web Audio API** နဲ့ ချက်ချင်း ဖောက်တယ် — MP3 `<audio>` element ရဲ့ buffering မပါတော့ဘူး။ (MP3 `/stream` လည်း ကျန်နေတယ်။)
- အသံကို ပိုမြန်ချင်ရင် `--tts-speed 1.5` (default `1.25`) — pitch မပြောင်းဘဲ ffmpeg `atempo` နဲ့ မြှင့်တယ်။
- Browser တစ်ခုချင်းစီက သီးခြား stream ရတယ် — တပြိုင်တည်း ကြားနိုင်တယ်။
- Port ပြောင်းချင်ရင် `--web-port 9000`၊ bind IP ပြောင်းချင်ရင် `--web-host`။
- Mac ပေါ်က browser နဲ့ ဖွင့်ရင် အသံက BlackHole ပြန်ဖမ်းမိနိုင်တယ် — LAN ထဲက တခြားစက်က အကောင်းဆုံး။

## ညှိလို့ရတဲ့ တန်ဖိုးများ

- `--chunk-max` (default `4.0`) — တစ်ကြောင်းအရှည်ဆုံး စက္ကန့်
- `--silence-ms` (default `350`) — ဒီလောက် တိတ်သွားရင် စာကြောင်းပြတ်တယ်လို့ သတ်မှတ်
- `--overlap-ms` (default `400`) — စာလုံးပြတ်မသွားအောင် နောက်တစ်ကြောင်းနဲ့ ထပ်ထားတာ
- `--threshold` (default `0.003`) — VAD အသံတန်ဖိုး။ Chrome အသံ တိတ်ရင် လျှော့ပါ (`0.002`)၊ ပတ်ဝန်းကျင်ဆူညံမှု မှားဖမ်းရင် တိုးပါ (`0.006`)။
- `--noise-factor` (default `1.5`) — နောက်ခံဆူညံသံထက် ဘယ်လောက်ကျော်ရင် စကားပြောလို့ သတ်မှတ်မလဲ။
- `--model` — Qwen3-ASR MLX model (default `mlx-community/Qwen3-ASR-0.6B-8bit`)
- `--english-only` — မြန်မာပြန်ကို ကျော်ပြီး English ပဲပြပါ
- `--vox-cli` / `--vox-model` — VoxNexus CLI နဲ့ GGUF လမ်းကြောင်းကို ပြောင်းလိုရင်
- `--no-window` — floating subtitle window မဖွင့်ဘူး
- `--font` — window ရဲ့ မြန်မာ font (default `Myanmar Sans Pro`)
- `--web` / `--web-host` / `--web-port` — audio-only LAN stream
- `--tts-speed` (default `1.25`) — မြန်မာအသံ playback speed (pitch မပြောင်းပါ)

## AI Models သွင်းနည်း

Model ဖိုင်တွေ (Qwen3-ASR, Howard-0.6B, VoxNexus-MT, freococo, Raj, Nara SAR, MyanmarTranslator, MyTranslation, Kokoro, Nara Mini …) ကို repo ထဲ မထည့်ထားပါဘူး။ Fresh machine မှာ အလွယ်တကူ သွင်းဖို့ (AI agent တွေ run ရုံနဲ့ ရအောင်) command အားလုံးကို **[MODELS.md](MODELS.md)** မှာ စုထားပြီး၊ model တစ်ခုချင်းစီကို **ဘယ် mode / ဘယ် pipeline အဆင့် / ဘယ် code ဖိုင်**မှာ သုံးထားသလဲကို **[MODELS_USAGE.md](MODELS_USAGE.md)** မှာ ကြည့်နိုင်ပါတယ်။

## စမ်းသပ်ချက်

```bash
PYTHONPATH=src pytest -q
```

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
