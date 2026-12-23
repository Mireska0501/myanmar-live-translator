# MODELS_USAGE.md — AI model များကို ဘယ်နေရာ ဘယ်လိုသုံးထားသလဲ

ဒီဖိုင်က **Myanmar Live Translator** project မှာ **သုံးထားတဲ့ AI model တွေအားလုံး**၊
**ဘယ် mode / ဘယ် pipeline အဆင့် / ဘယ် code ဖိုင် / ဘယ် device ပေါ်**မှာ
သုံးထားသလဲ၊ **default ဘယ်ဟာ** ဖြစ်သလဲကို တစ်နေရာတည်းမှာ ပြထားတာပါ။
Model တစ်ခုချင်းစီရဲ့ Hugging Face link (source) ကို ဇယားထဲမှာ
တိုက်ရိုက် link ပေးထားတယ်။ Model ဖိုင်တွေ ဒေါင်းလုဒ်လုပ်နည်းနဲ့
တည်နေရာ runbook အတွက် `MODELS.md` ကို ကြည့်ပါ။

> Model weights တွေ git ထဲ မပါဘူး — အားလုံး parent `.cache/` ထဲမှာ
> ရှိတယ် (`../.cache/`), VoxNexus engine က `../third_party/` ထဲမှာ။

## ၁။ Model အားလုံး — တစ်ချက်ကြည့် ဇယား

### ၁.၁ Speech Recognition (ASR) — ၄ ခု

| Model (HF repo) | ဘယ်မှာ သုံးသလဲ | Code (file : class) | Runtime / Device | GUI id · Env | Disk path (workspace relative) | အရွယ် · License |
|---|---|---|---|---|---|---|
| [`mlx-community/Qwen3-ASR-0.6B-8bit`](https://huggingface.co/mlx-community/Qwen3-ASR-0.6B-8bit) | **EN→MY default** (CLI + GUI + Both EN→MY); Customize — input ဘာသာစကား ၃၀ (မြန်မာ မပါ) အားလုံး | `asr.py` : `Transcriber` | MLX (Apple GPU), 8-bit, multilingual | GUI `qwen3` · CLI `--model` | `../.cache/huggingface/` (HF cache) | ~1.0 GB · Apache-2.0 |
| [`freococo/myanmar_asr`](https://huggingface.co/freococo/myanmar_asr) | **MY→EN default** (`make_my_asr()`); Customize / Both MY→EN option; မြန်မာသီးသန့် | `freococo_asr.py` : `FrecocoASR` | CPU, 23.8M Conformer CTC, 0.4 s တစ်ခါ re-decode, utterance ~10–30 ms, output ကို `pyidaungsu` နဲ့ စကားလုံးပြန်ခွဲ | GUI `frecoco` · `MY_ASR=frecoco` (default) | `../.cache/models/myanmar-asr-freococo` | ~95 MB · Apache-2.0 |
| [`aungzaythant/Raj-0.6B`](https://huggingface.co/aungzaythant/Raj-0.6B) (`mlx/*`) | MY→EN streaming ASR option (မြန်မာ + English); Customize / Both MY→EN option | `my_asr.py` : `RajStreamingASR` (via `mlx_qwen3_asr`, `chunk_size_sec=1.0`, `settle_sec=1.5`) | MLX (Apple GPU), streaming partial decode | GUI `raj` · `MY_ASR=raj` | `../.cache/models/raj-0.6b-mlx/mlx` | ~1.02 GB · Apache-2.0 |
| [`YeeNyunn/nara-sar`](https://huggingface.co/YeeNyunn/nara-sar) (INT8 ONNX + `language.lm` + `sar_decoder.py`/`sar_syllables.py`) | MY→EN ASR option (မြန်မာ + English + ရောနှော); Customize / Both MY→EN option | `nara_sar_asr.py` : `NaraSarASR` — ONNX acoustic 325M + character LM beam decoder; partial decode background thread (ပြသဖို့သာ), final decode 0.6 s pause မှာ; `threads=4` | ONNX Runtime CPU INT8 | GUI `nara_sar` · `MY_ASR=nara_sar` | `../.cache/models/nara-sar` | ~450 MB · Apache-2.0 |

### ၁.၂ Translator (MT) — ၃ ခု

| Model (HF repo) | ဘယ်မှာ သုံးသလဲ | Code (file : class) | Runtime / Device | GUI id · Env | Disk path | အရွယ် · License |
|---|---|---|---|---|---|---|
| [`voxnexusai/VoxNexus-MT-0.6B-GGUF`](https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF) (`Q4_0.gguf`) + [`voxnexus-mt-cli`](https://github.com/VoxNexusAI/voxnexus-mt.cpp) engine | **EN→MY default** (CLI + GUI); MY→EN option (`VoxNexusMyTranslator`); Customize — output ဘာသာစကား ၃၃ မျိုး (many-to-many, FLORES code) | `translator.py` : `Translator` (persistent subprocess, stdin/stdout protocol) · `my_translator.py` : `VoxNexusMyTranslator` | CPU GGUF — `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` | GUI `voxnexus` · CLI `--vox-model` / `--vox-cli` / `VOXNEXUS_MODEL` / `VOXNEXUS_CLI` | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` + `../third_party/voxnexus-mt.cpp/` | ~346 MB (+ engine build) · VoxNexus Community License 1.0 + Gemma terms (gated) |
| [`freococo/MyanmarTranslator-210M-Pro`](https://huggingface.co/freococo/MyanmarTranslator-210M-Pro) | MY→EN translator option; **Both MY→EN default**; GUI saved MY→EN selection; EN↔MY bidirectional (`direction="my2en"` / `"en2my"`) | `my_translator.py` : `MyanmarTranslator` | PyTorch MPS, bf16 | GUI `myanmar` · `MY_TRANSLATOR=myanmar` | `../.cache/models/myanmar-translator-210m` | ~424 MB · Apache-2.0 |
| [`freococo/MyTranslation_300M_Base`](https://huggingface.co/freococo/MyTranslation_300M_Base) | Customize EN↔MY translator option; **Both EN→MY default** (ပေါ့ပါး) | `mytranslation.py` : `MyTranslationTranslator` | PyTorch MPS, fp16 | GUI `mytranslation` · `MY_TRANSLATOR=mytranslation` | `../.cache/models/mytranslation-300m` | ~600 MB · Apache-2.0 |

### ၁.၃ Text-to-Speech (TTS) — ၃ ခု

| Model (HF repo) | ဘယ်မှာ သုံးသလဲ | Code (file : class) | Runtime / Device | GUI id · Env | Disk path | အရွယ် · License |
|---|---|---|---|---|---|---|
| [`aungzaythant/Howard-0.6B`](https://huggingface.co/aungzaythant/Howard-0.6B) (`mlx/*` + `assets/voice-reference.wav`) | **EN→MY default TTS** (CLI `--web` stream + GUI); Customize — မြန်မာ output default; Both EN→MY option; MY→EN option (Howard) | `tts.py` : `HowardSpeaker` (LAN stream), `HowardFloatSpeaker` (pipeline sink), `TTSWorker` | MLX (Apple GPU), voice cloning (reference wav လိုတယ်) | GUI `howard` · `HOWARD_MODEL` / `HOWARD_REF_WAV` | `../.cache/models/mlx` + `../.cache/models/assets/voice-reference.wav` | ~1.9 GB · Apache-2.0 |
| [`mlx-community/Kokoro-82M-4bit`](https://huggingface.co/mlx-community/Kokoro-82M-4bit) + [`hexgrad/Kokoro-82M`](https://huggingface.co/hexgrad/Kokoro-82M) `voices/am_liam.safetensors` | **MY→EN default TTS** (CLI + GUI); Customize — English output default | `kokoro.py` : `KokoroSpeaker`, `KokoroStreamSpeaker` (PCM adapter) | MLX (Apple GPU), 24 kHz, `misaki` / `espeakng` / `spacy en_core_web_sm` phonemizer | GUI `kokoro` · `KOKORO_MODEL` | `../.cache/models/kokoro-82m` | ~283 MB · Apache-2.0 |
| [`YeeNyunn/nara-mini-v1`](https://huggingface.co/YeeNyunn/nara-mini-v1) (voice `shoon` တစ်မျိုးတည်း) | TTS option (မြန်မာ + English); Customize / Both / MY→EN option; Both EN→MY default TTS | `nara.py` : `NaraSpeaker`, `NaraStreamSpeaker` | ONNX Runtime CPU, 24 kHz, English G2P (`misaki`/espeak) | GUI `nara` · `NARA_MODEL` | `../.cache/models/nara-mini-v1` | ~190 MB (shoon only) · Apache-2.0 |

### ၁.၄ LLM (Ollama) — ၁ (ပြင်ပ — ဒီ repo က မဒေါင်းဘူး)

| Model | ဘယ်မှာ သုံးသလဲ | Code (file : class) | Runtime / Device | GUI id · Env | Disk path | အရွယ် · License |
|---|---|---|---|---|---|---|
| Ollama chat model — default `bonsai-2:4b` (သို့ အခြား Ollama model မဆို; `think=false`) | **🤖 My Robots mode** ရဲ့ အလယ်က LLM (MY→EN ဘာသာပြန်ပြီးသား English ကို ဖြေပြီး EN→MY ပြန်ဘာသာပြန်) | `ollama_client.py` : `OllamaClient.chat()` (`POST {url}/api/chat`, `think:false`, `stream:false`) · `robots.py` : `RobotTranslator` | Ollama server (default local `http://127.0.0.1:11434`, LAN လည်း ရ) — user ကိုယ်တိုင် `ollama pull` လုပ်ထားရမယ် | GUI `robots_model` · `.cache/robots_models.json` | Ollama ရဲ့ ကိုယ်ပိုင် storage (`.cache/` ထဲ မဟုတ်) | model ပေါ်မူတည် (ဥပမာ 4B ~2–3 GB) · Ollama / model ရဲ့ license |

### ၁.၅ Model မဟုတ်တဲ့ အထောက်အကူ component များ

| Component | ဘာလုပ်သလဲ | ဘယ်မှာ |
|---|---|---|
| `voxnexus-mt.cpp` → `voxnexus-mt-cli` | VoxNexus GGUF ကို run ပေးတဲ့ translation engine (subprocess) | `../third_party/voxnexus-mt.cpp/` |
| `pyidaungsu` | freococo ရဲ့ syllable-spaced output ကို စကားလုံးပြန်ခွဲ (rule-based, AI မဟုတ်) | `freococo_asr.py` `format_text()` |
| `misaki`, `num2words`, `spacy` (`en_core_web_sm`), `phonemizer-fork`, `espeakng-loader` | Kokoro / Nara English G2P (text → phoneme) | `kokoro.py`, `nara.py` |
| `ffmpeg` | audio file decode (WAV source / test) | `capture.py`, tests |
| AppKit helpers (`tools/SubtitleWindow.swift`, `tools/PTTWindow.swift`) | floating subtitle window, push-to-talk overlay — AI မဟုတ် | `ui.py` |
| `@pixiv/three-vrm` + `three` + `@react-three/fiber` (npm, `avatar/` Vite app) | 🎭 3D Avatar viewer — VRM model တင်၊ ပါးစပ် lip-sync (TTS `/pcm` audio level → viseme)၊ မျက်တောင်ခတ် / အသက်ရှူ / state pose / emotion expression — AI မဟုတ် (rule-based) | `avatar/src/components/Avatar.jsx`, `avatar/src/lipSync.js`, built → `avatar/dist/` (gitignored), served at `/avatar/` by `web.py` |
| `.cache/avatar/*.vrm` (user-supplied VRM model) | Avatar viewer ရဲ့ 3D model — repo ထဲ မပါ | `avatar.py` (`AVATAR_ASSETS`, `avatar_config()`), `/avatar-assets/<file>` route |
| `mlx`, `mlx-audio`, `mlx_qwen3_asr`, `torch` (MPS), `onnxruntime` | model runtime | parent `.venv` |
| `Ollama` server (ပြင်ပ app) | My Robots ရဲ့ LLM ကို HTTP (`/api/chat`, `/api/tags`) နဲ့ ခေါ် | `ollama_client.py` |

> `Qwen3-ForcedAligner-0.6B` က ဒီ project မှာ **မသုံးဘူး** (အဟောင်း ymdub
> အတွက်ပဲ)။ `--no-asr` / `--english-only` / `--no-window` တို့ဖြင့်
> model အချို့ကို ပိတ်ထားနိုင်တယ်။

## ၂။ Mode အလိုက် — ဘယ် model ကို ဘယ်အဆင့်မှာ သုံးသလဲ

### ၂.၁ EN → MY (`en2my`, default)

```
System audio (BlackHole 2ch) / mic
  → UtteranceChunker + VAD (vad.py — AI မဟုတ်)
  → Qwen3-ASR-0.6B-8bit (MLX)                    [asr.py: Transcriber]
  → VoxNexus-MT-0.6B-Q4_0 (GGUF, voxnexus-mt-cli) [translator.py: Translator]
  → English subtitle + Burmese subtitle (terminal / SubtitleWindow)
  → Howard-0.6B (MLX, reference voice)           [tts.py: HowardSpeaker / HowardFloatSpeaker]
  → LAN stream (web.py, :8765) / speakers / virtual mic
```

- CLI: `./run.sh --source blackhole [--web]` — `--web` မပေးရင် TTS မထုတ်ဘဲ
  စာသားပဲ (text-only default)။
- GUI: direction `en2my` — output checkbox (`stream` / `speakers` / `virtual`)
  ရွေးထားတာပေါ်မူတည်ပြီး TTS ထွက်တယ်။

### ၂.၂ MY → EN (`my2en`)

```
Mic (သို့) system audio
  → VAD pause + settle endpoint (my_pipeline.py — AI မဟုတ်)
  → ASR: freococo/myanmar_asr (default) | Raj-0.6B | Nara SAR
        [my_asr.py: make_my_asr() → FrecocoASR | RajStreamingASR | NaraSarASR]
  → Translator: VoxNexus-MT-0.6B (CLI default, make_my_translator())
                | MyanmarTranslator-210M-Pro (GUI saved / Both default)
                | MyTranslation-300M-Base
  → English subtitle + English TTS
        Kokoro-82M (default) | Howard-0.6B | Nara Mini v1
  → LAN stream / speakers / BlackHole virtual mic
```

- CLI: `./run.sh --direction my2en [--web]` → `make_my_asr()` (default
  `MY_ASR=frecoco`), `make_my_translator()` (default `MY_TRANSLATOR=voxnexus`),
  `KokoroSpeaker`။
- GUI: `.cache/custom_models.json` ထဲက နောက်ဆုံးရွေးထားတာ (လက်ရှိ
  `{source: my, target: en, asr: raj, translator: myanmar, tts: kokoro}`)။

### ၂.၃ Customize Models (`custom`)

- **Input language** (၃၀ — Qwen3 ရဲ့ ဘာသာစကားများ + မြန်မာ) နဲ့ **Output
  language** (၃၃ — VoxNexus ရဲ့ ဘာသာစကားများ) ရွေးပြီး အဲဒီဘာသာစကားတွေကို
  လုပ်နိုင်တဲ့ model ပဲ dropdown မှာ ပေါ်တယ် (`ASR_MODEL_LANGS` /
  `translator_supports()` / `tts_supports()`)။
- ASR: `qwen3` / `frecoco` / `raj` / `nara_sar` · Translator: `voxnexus` /
  `myanmar` / `mytranslation` / `off` · TTS: `howard` / `kokoro` / `nara` / `off`။
- ရွေးထားတာတွေကို ပြောင်းတိုင်း `.cache/custom_models.json` မှာ save
  လုပ်တယ်။

### ၂.၄ Both Customize (`both`) — EN→MY + MY→EN တစ်ပြိုင်တည်း

| Leg | ASR | Translator (default) | TTS (default) |
|---|---|---|---|
| EN→MY (သူများပြောတာ) | `qwen3` (Qwen3-ASR-0.6B) | `mytranslation` (MyTranslation-300M-Base) | `nara` (Nara Mini v1) |
| MY→EN (ကိုယ်ပြောတာ) | `frecoco` (freococo/myanmar_asr) | `myanmar` (MyanmarTranslator-210M-Pro) | `kokoro` (Kokoro-82M) |

- Model ၆ ခုလုံးကို process တစ်ခုတည်းမှာ တင်တယ် (ဒါကြောင့် lightweight
  default တွေ ရွေးထားတာ)။ Selection တွေကို `.cache/both_models.json` မှာ
  save လုပ်တယ်။

### ၂.၅ 🤖 My Robots (`robots`) — မြန်မာပြော → Ollama LLM → မြန်မာအသံ

```
PTT (mic) သို့ Write-to-talk (typed)
  → ASR (မြန်မာ): freococo (default) | Raj-0.6B | Nara SAR
  → Translator MY→EN: voxnexus (default) | myanmar | mytranslation
  → Ollama LLM: POST {url}/api/chat — model (default bonsai-2:4b), think=false
        system message = System prompt (အခြေခံ) + 🎭 Role-play (ရွေးထားရင်)
                         + mood-tag ညွှန်ကြားချက် (အမြဲ) — ပြန်စာအဆုံးမှာ
                         [mood:happy] စတဲ့ tag → avatar မျက်နှာအမူအရာ
        [ollama_client.py: OllamaClient.chat · robots.py: compose_system_prompt]
  → Translator EN→MY: voxnexus (default) | myanmar | mytranslation
        (LLM အဖြေမှာ မြန်မာစာသား ပါပြီးသားဆိုရင် ကျော်)
  → မြန်မာ TTS: howard (default) | nara — Audio output ခြစ်ထားမှ
  → boxes ၃ ခု (မြန်မာ / Robot EN / Robot မြန်မာ) + stream / speakers / virtual mic
```

- Translator နှစ်ခုကို သီးခြားစီ ရွေးတယ် — အမျိုးအစား တူတူ သို့မဟုတ် မတူတာ ရတယ်။
- Write window ရဲ့ `✓ ဘာသာပြန်` OFF ဆိုရင် ရိုက်တဲ့စာသားကို MY→EN
  translator မဖြတ်ဘဲ LLM ဆီ တိုက်ရိုက်ပို့တယ် (`RobotTranslator.translate_raw`)။
- Ollama model ကို ဒီ repo က မဒေါင်းဘူး — user ကိုယ်တိုင် `ollama pull <model>`
  လုပ်ထားရမယ်။
- **System prompt + 🎭 Role-play**: `system` message ကို `compose_system_prompt(prompt, roleplay)`
  နဲ့ ဖွဲ့တယ် — အခြေခံ prompt နောက်မှာ role-play စာသား (ရွေးထားရင်) ပေါင်းထည့်ပြီး
  Start တိုင်း/အလှည့်တိုင်း ပို့တယ်; နှစ်ခုလုံး `.cache/robots_models.json` (`prompt`,
  `roleplay`) မှာ auto-save ဖြစ်တယ်။
- **Mood tag → emotion**: `compose_system_prompt()` က mood-tag ညွှန်ကြားချက်ကို
  အမြဲ ပေါင်းထည့်တယ် — LLM က ပြန်စာအဆုံးမှာ `[mood:happy]` စတဲ့ tag (neutral /
  happy / sad / angry / surprised / relaxed) ထည့်တယ်; `robots.extract_mood()` က
  tag ကို ဖြတ်ထုတ်ပြီး emotion ကို `on_mood` → `avatar_state.update(emotion=...)`
  ဆီ ပို့တယ် (စာသား/အသံ/မှတ်တမ်းထဲ tag မပါ)။
- **🎭 3D Avatar viewer** (model မပါ — rule-based): My Robots session စတိုင်း
  `avatar_state` (`avatar.py`) ကို `mode` (idle/listening/thinking/speaking)၊
  `heard` (ကိုယ်ပြောတာ) နဲ့ `text` (Robot မြန်မာအဖြေ) ဖြင့် update လုပ်တယ်;
  `web.py` ရဲ့ `/events` SSE က အဲဒါကို viewer ဆီ push တယ်။ Viewer က
  `/pcm` (TTS output stream — အသံကို ကိုယ်တိုင်မထုတ်ဘဲ level ပဲ တွက်) ကို
  နားထောင်ပြီး (`/pcm?rate=1` — original TTS speed; speed slider မပါ) 40 ms
  frames → frame တစ်ခုချင်း `open` (အသံအတိုးအကျယ်) နဲ့ `round` (900 Hz
  low-pass energy ratio — သရသံ ဝိုင်း/ပြန့်) တွက်ပြီး mouth viseme ၅ မျိုး
  (`aa` + `ih/ee/oh/ou` ရောစပ်) နဲ့ ပါးစပ်ဖွင့်ပိတ်/ပုံသဏ္ဍာန်ပြောင်း၊ blink၊ breathing၊ state pose (idle/listening/
  thinking/speaking)၊ emotion expression (`happy/sad/angry/surprised/
  relaxed` — LLM mood tag နဲ့ ချိတ်ထားပြီး) နဲ့ emotion အလိုက် ခေါင်း/
  ကိုယ်/လက်ဟန် offset အနည်းငယ် (`EMO_BODY`) တို့ကို လုပ်တယ်။ လက်ဟန် gesture
  (code နဲ့ပဲ — `.vrma` မလို): session စတင် wave ~၂ စက္ကန့်၊ thinking
  မေးစေ့ဘက် လက်မြှောက်၊ speaking လက်နှစ်ဖက် ဗိုက်ရှေ့ လှုပ်ရှား၊ listening
  ခေါင်းညိတ်။ Model မရှိသေးရင် viewer ⚙️ Settings (သို့ empty-state overlay)
  က **📁 .vrm ဖိုင် ရွေးထည့်** နဲ့ upload လုပ်နိုင်တယ် (`.cache/avatar/` ထဲ
  သိမ်း); GUI ရဲ့ **🎭 Avatar model** dropdown က default model ကို
  `.cache/avatar_model.json` မှာ သိမ်းတယ်; viewer ⚙️ Settings က dropdown က
  browser တစ်ခုချင်းစီ ရွေးတယ်။ မကြိုက်တဲ့ model ကို viewer ⚙️ က 🗑 (confirm)
  သို့ GUI က confirm checkbox + 🗑 နဲ့ `.cache/avatar/` ထဲက ဖျက်နိုင်တယ်။ VRM 0.x နဲ့ 1.0
  နှစ်မျိုးလုံး ရ။ Model ကို `<workspace>/.cache/avatar/default.vrm` (သို့ `.vrm` တခြား) ထည့်ပါ။
  **တုံ့ပြန်သံ (poke reactions)** — avatar ကို click နှိပ်ရင် ပူဖောင်းစာသား
  (`AVATAR_REACTION_LINES`: head/face/body တစ်မျိုးကို ၂ ကြောင်း) + အမူအရာ
  (surprised/happy/angry) + ခန္ဓာကိုယ်လှုပ်ရှားမှုနဲ့ တုံ့ပြန်တယ်; အသံလည်း
  လိုချင်ရင် **Nara Mini v1** (`nara.py` `NaraSpeaker`, 24 kHz — သို့ Howard)
  နဲ့ `python -m myanmar_live_translator.avatar_voice --tts nara` ကို run
  လုပ်ပြီး `.cache/avatar/voice/<id>.wav` ၆ ဖိုင် (head_01/02, face_01/02,
  body_01/02) ထုတ်ထားရတယ်။ Viewer က အဲဒီ WAV ကို `Audio` → `AnalyserNode`
  နဲ့ ဖွင့်ပြီး RMS ကို lip-sync level အဖြစ် ထည့်တယ် (`/avatar-voice/<file>`
  route; model weight မဟုတ်၊ TTS output ဖိုင်လေးတွေသာ; git မထည့်)။
  **LLM poke reply (tier 3)** — poke လုပ်ပြီး ~၂–၅ စက္ကန့်အကြာမှာ My Robots
  သုံးနေတဲ့ **Ollama LLM** (`.cache/robots_models.json` က `url`/`model`/
  `prompt`/`roleplay` — အတူတူ) က ဇာတ်ကောင်အတိုင်း အင်္ဂလိပ်စကားတစ်ကြောင်း
  (၅–၁၂ လုံး + mood tag) ရေးတယ် → **EN→MY translator** (session ရှိရင်
  session ရဲ့ outbound translator — `robots.active_translator()
  .translate_out_shared()`; မရှိရင် သီးခြား `VoxNexus-MT-0.6B`) နဲ့ မြန်မာပြန်
  → **Nara Mini v1** နဲ့ အသံထုတ်ပြီး `.cache/avatar/voice/poke-<hash>.wav`
  (နောက်ဆုံး ၄၀ ဖိုင်) cache → viewer က canned ပူဖောင်းအစား အဝါရောင်
  ပူဖောင်း + အသံ + mood tag expression ပြ။ `AVATAR_POKE_LLM=0` /
  `AVATAR_POKE_TTS=off` နဲ့ ပိတ်နိုင်တယ်။

## ၃။ Default များ — အနှစ်ချုပ်

| နေရာ | ASR | Translator | TTS |
|---|---|---|---|
| CLI EN→MY | Qwen3-ASR-0.6B | VoxNexus-MT-0.6B | Howard (only `--web`) |
| CLI MY→EN | freococo/myanmar_asr (`MY_ASR`) | VoxNexus-MT-0.6B (`MY_TRANSLATOR`) | Kokoro-82M |
| GUI EN→MY (default) | Qwen3-ASR-0.6B | VoxNexus-MT-0.6B | Howard |
| GUI MY→EN | `.cache/custom_models.json` (လက်ရှိ `raj`) | လက်ရှိ `myanmar` | လက်ရှိ `kokoro` |
| Both EN→MY | Qwen3-ASR-0.6B | MyTranslation-300M-Base | Nara Mini v1 |
| Both MY→EN | freococo/myanmar_asr | MyanmarTranslator-210M-Pro | Kokoro-82M |
| My Robots | freococo/myanmar_asr | MY→EN: VoxNexus-MT-0.6B · LLM: Ollama `bonsai-2:4b` (`think=false`) · EN→MY: VoxNexus-MT-0.6B | Howard-0.6B |
| Avatar poke reply (tier 3) | — | LLM: My Robots ရဲ့ Ollama `bonsai-2:4b` (`robots_models.json`) · EN→MY: session translator / VoxNexus-MT-0.6B | Nara Mini v1 (cached `poke-*.wav`) |

`make_my_asr()` default ကို ပြောင်းချင်ရင် `my_asr.py` ရဲ့
`os.environ.get("MY_ASR", "frecoco")` ကို၊ `make_my_translator()` default ကို
`my_translator.py` ရဲ့ `os.environ.get("MY_TRANSLATOR", "voxnexus")` ကို
ကြည့်ပါ။ GUI default များက `gui.py` ရဲ့ `BOTH_DEFAULT_MODELS` နဲ့
`.cache/*.json` ဖိုင်များမှာ ရှိတယ်။

## ၄။ Model တစ်ခုချင်းစီ — ဘယ်လို run လုပ်သလဲ

- **MLX models** (`qwen3`, `raj`, `howard`, `kokoro`): Apple Silicon GPU ပေါ်
  `mlx` / `mlx-audio` / `mlx_qwen3_asr` နဲ့ run; RAM ပိုစားတယ်။
- **PyTorch MPS models** (`myanmar`, `mytranslation`): `torch` MPS backend
  (`bf16`/`fp16`); `MY_TRANSLATOR_DEVICE`, `MY_TRANSLATOR_DTYPE` နဲ့ override
  လုပ်နိုင်တယ်။
- **ONNX CPU models** (`nara_sar`, `nara` TTS): `onnxruntime` CPU
  (`threads=4`); GPU မလိုဘူး၊ RAM နည်းတယ်။
- **GGUF CLI** (`voxnexus`): `voxnexus-mt.cpp` build ကို subprocess တစ်ခုအနေနဲ့
  ဖွင့်ထားပြီး stdin/stdout နဲ့ စာကြောင်းတစ်ကြောင်းချင်း ဘာသာပြန်တယ်။
- **freococo/myanmar_asr**: `model.py` ကို `importlib` နဲ့ load ပြီး CPU
  ပေါ် run; output ကို `pyidaungsu` နဲ့ ပြန်ခွဲတယ်။

## ၅။ Env override နှင့် ဖိုင်တည်နေရာ

| Env var | Default (workspace relative) |
|---|---|
| `HF_HOME` | `../.cache/huggingface` (`run.sh` က set) |
| `HOWARD_MODEL` / `HOWARD_REF_WAV` | `../.cache/models/mlx` / `../.cache/models/assets/voice-reference.wav` |
| `VOXNEXUS_MODEL` / `VOXNEXUS_CLI` | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` / `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` |
| `FREOCOCO_ASR_MODEL` | `../.cache/models/myanmar-asr-freococo` |
| `RAJ_MLX_MODEL` | `../.cache/models/raj-0.6b-mlx/mlx` |
| `NARA_SAR_MODEL` | `../.cache/models/nara-sar` |
| `MY_TRANSLATOR_MODEL` | `../.cache/models/myanmar-translator-210m` |
| `MYTRANSLATION_MODEL` | `../.cache/models/mytranslation-300m` |
| `KOKORO_MODEL` | `../.cache/models/kokoro-82m` |
| `NARA_MODEL` | `../.cache/models/nara-mini-v1` |
| `MY_ASR` | `frecoco` (သို့ `raj`, `nara_sar`) |
| `MY_TRANSLATOR` | `voxnexus` (သို့ `myanmar`, `mytranslation`) |
| `robots_models.json` / `robots_routing.json` (`.cache/`) | My Robots ရွေးချယ်မှု — URL/model/prompt/memory ပါ (env var မဟုတ်) |

Model ဖိုင်တွေ ဒေါင်းလုဒ်လုပ်နည်း အသေးစိတ်ကို `MODELS.md` §၃ (runbook)
နဲ့ §၄ (env overrides) မှာ ကြည့်ပါ။ ဒီ project ရဲ့ ဖိုင်တည်နေရာ / code
တာဝန်များကို `PROJECT_STATE.md` §2–§3 မှာ ကြည့်ပါ။

## ၆။ License အနှစ်ချုပ် (open source အတွက်)

- **ဒီ repo ရဲ့ source code** — [MIT License](LICENSE) (copyright:
  Win Htike)။ Docs နဲ့ code အားလုံး MIT အောက်မှာ။
- **Model weights repo ထဲ မပါဘူး** — `.cache/`, `third_party/`, `.venv/`
  အားလုံး `.gitignore` ထဲမှာ။ အသုံးပြုသူက `MODELS.md` အတိုင်း Hugging Face
  ကနေ ကိုယ်တိုင် download လုပ်ရတယ်။

| Model / component | License | ပြန်ဖြန့်လို့ရလား |
|---|---|---|
| Qwen3-ASR-0.6B-8bit (`mlx-community`) | Apache-2.0 | ✅ (attribution/license ထိန်း) |
| freococo/myanmar_asr | Apache-2.0 | ✅ |
| Raj-0.6B (`aungzaythant`) | Apache-2.0 | ✅ |
| Nara SAR (`YeeNyunn/nara-sar`) | Apache-2.0 | ✅ |
| MyanmarTranslator-210M-Pro (`freococo`) | Apache-2.0 | ✅ |
| MyTranslation_300M_Base (`freococo`) | Apache-2.0 | ✅ |
| Howard-0.6B (`aungzaythant`) | Apache-2.0 | ✅ |
| Kokoro-82M (`mlx-community/Kokoro-82M-4bit`, `hexgrad/Kokoro-82M`) | Apache-2.0 | ✅ |
| Nara Mini v1 (`YeeNyunn/nara-mini-v1`) | Apache-2.0 | ✅ |
| **VoxNexus-MT-0.6B-GGUF** (`voxnexusai`, gated) | **VoxNexus Community License 1.0 + Gemma Terms of Use** | ⚠️ **မရ** — weight ပြန်ဖြန့်ခြင်း မလုပ်ရ; HF ကနေ license လက်ခံပြီး download လုပ်သုံးရုံပဲ |
| `voxnexus-mt.cpp` engine (GitHub) | MIT | ✅ |
| Ollama + Ollama model (default `bonsai-2:4b` စသည်) | Ollama app — [ollama.com](https://ollama.com) license; model တစ်ခုချင်းရဲ့ license ကို `ollama show <model>` / model page မှာ စစ်ပါ | ⚠️ ဒီ repo ထဲ မပါဘူး — user ကိုယ်တိုင် `ollama pull` လုပ်တယ်; model ရဲ့ license အတိုင်း သုံးရမယ် |
| `mlx`, `mlx-audio`, `mlx_qwen3_asr`, `torch`, `onnxruntime`, `gradio`, `pyidaungsu`, `misaki`, `spacy`, `ffmpeg`, `BlackHole` | သီးခြား open-source / third-party licenses | — |

> License တွေကို Hugging Face API ကနေ 2026-12-19 မှာ စစ်ထားတယ်။ Model
> repo တစ်ခုရဲ့ license ပြောင်းသွားရင် ဒီဇယားကို update လုပ်ပါ။ Model
> weight များကို ဒီ repo ထဲ ဘယ်တော့မှ မထည့်ပါနဲ့ — repo ကို public ချရင်
> code (MIT) နဲ့ weights (သီးခြား license) ရောမသွားအောင် ဒီအခြေအနေအတိုင်း
> ထားပါ။
