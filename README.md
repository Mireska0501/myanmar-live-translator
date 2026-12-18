# Live subtitle — English → မြန်မာ

Chrome မှာ အသံဖွင့်ထားတုန်း **system audio ကို ဖမ်းပြီး English → မြန်မာ စာသားကို terminal နဲ့ floating window မှာ ပြပေးတယ်**။ **Default က စာသားပဲ — အသံမပါဘူး။** အသံလိုရင် `--web` နဲ့ LAN audio stream ကို ဖွင့်ပါ။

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

Model ဖိုင်တွေ (Qwen3-ASR, Howard-0.6B, VoxNexus-MT) ကို repo ထဲ မထည့်ထားပါဘူး။ Fresh machine မှာ အလွယ်တကူ သွင်းဖို့ (AI agent တွေ run ရုံနဲ့ ရအောင်) command အားလုံးကို **[MODELS.md](MODELS.md)** မှာ စုထားပါတယ်။

## စမ်းသပ်ချက်

```bash
PYTHONPATH=src pytest -q
```
