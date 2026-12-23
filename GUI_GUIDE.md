# GUI_GUIDE.md — Web GUI အသုံးပြုနည်း (Gradio UI)

**Myanmar Live Translator** ရဲ့ Web GUI ကို browser ကနေ ဖွင့်ပြီး Start/Stop, direction,
model, audio output, subtitle, diagnostics အားလုံးကို ထိန်းချုပ်နိုင်တယ်။
ဒီဖိုင်က အဆင့်လိုက် အသုံးပြုနည်း လမ်းညွှန်ချက်ပါ။

## ၁။ ဖွင့်နည်း

```bash
cd myanmar-live-translator
./start.sh              # GUI ဖွင့်မယ် (no flags)
# သို့မဟုတ်
./run.sh --gui
```

- `live` command ထည့်ထားရင် (`./start.sh --install` တစ်ခါ run ပြီးသား) ဘယ်
  folder ကနေမဆို `live` ရိုက်ရုံနဲ့ GUI ဖွင့်တယ်။
- Browser မှာ **http://127.0.0.1:7860/** ဖွင့်ပါ (terminal မှာ URL ကို
  ပြပေးတယ်)။
- ပထမဆုံး Start နှိပ်ရင် model တွေ တင်ရလို့ ~20–40 s ကြာနိုင်တယ် (status
  box မှာ အဆင့်တိုင်း ပြမယ်)။

## ၂။ မျက်နှာပြင် အပေါ်မှ အောက်သို့

1. **📖 အသုံးပြုနည်း / Help ပြရန်** — နှိပ်ရင် mode ရှင်းလင်းချက်နဲ့ Setup
   guide ပေါ်လာမယ်; ပြန်နှိပ်ရင် (`✖ အသုံးပြုနည်း ပိတ်ရန်`) ပြန်ပိတ်မယ်။
   ပုံမှန်အခါ ဖျောက်ထားလို့ UI ရှင်းနေတယ်။
2. **Direction** (radio) — ရွေးချယ်စရာ ၅ မျိုး:
   - **English → မြန်မာ** — EN→MY (သူများပြောတဲ့ English ကို မြန်မာစာသား +
     အသံ)
   - **မြန်မာ → English** — MY→EN (မြန်မာစကားကို English စာသား + အသံ)
   - **🧩 Customize Models** — ဘာသာစကား + ASR/Translator/TTS ကိုယ်တိုင်ရွေး
   - **🔀 Both Customize (EN→MY + MY→EN)** — နှစ်ဖက်တစ်ပြိုင်တည်း
   - **🤖 My Robots (မြန်မာပြော → AI ဖြေ)** — မြန်မာလိုပြော/ရိုက် → Ollama
     LLM ဖြေ → မြန်မာအသံ (PTT / Write-to-talk နဲ့ပဲ)
3. **🧩 Customize Models** (direction = Customize ရွေးမှ ပေါ်) —
   Input language / Output language ရွေးပြီး ASR · Translator · TTS ရွေး
   (ဘာသာစကားနဲ့ ကိုက်တဲ့ model ပဲ dropdown မှာ ပေါ်တယ်)။ ရွေးတိုင်း
   `.cache/custom_models.json` မှာ အလိုအလျောက် save ဖြစ်တယ်။
4. **🔀 Both Customize Models** (direction = Both ရွေးမှ ပေါ်) —
   EN→MY leg အတွက် ASR/Translator/TTS နဲ့ MY→EN leg အတွက်
   ASR/Translator/TTS (စုစုပေါင်း ၆ dropdown)။ `.cache/both_models.json` မှာ
   save ဖြစ်တယ်။
4b. **🤖 My Robots** (direction = My Robots ရွေးမှ ပေါ်) —
   - **Robot · ASR (MY)** — `freococo` / `Raj` / `Nara SAR`
   - **Robot · Translator MY→EN (LLM ဆီဝင်)** — `VoxNexus` /
     `MyanmarTranslator` / `MyTranslation-300M`
   - **Robot · Translator EN→MY (LLM ထွက်)** — အထက်ပါ ၃ မျိုးထဲက ရွေး
     (နှစ်ခု တူတူ ဖြစ်ချင်လည်း ရ၊ မတူတာလည်း ရ)
   - **Robot · TTS (MY)** — `Howard` / `Nara Mini v1`
   - **Ollama URL** — default `http://127.0.0.1:11434` (LAN/တခြား machine
     ကလည်း ရ)
   - **Ollama model (think=false)** — default `bonsai-2:4b`; ကိုယ်တိုင်
     ရိုက်ထည့်လည်း ရ။ ဘေးက **🔄 စစ်ဆေး / မော်ဒယ်စာရင်း** နှိပ်ရင် server
     ပေါ်က model စာရင်းနဲ့ ✅/⚠️ ချိတ်ဆက်မှု အခြေအနေ ပြမယ်။
   - **System prompt** — Robot ရဲ့ အခြေခံ ညွှန်ကြားချက် (default က English နဲ့
     အတိုအထွာ ဖြေဖို့/TTS နဲ့ ကိုက်ဖို့ သတ်မှတ်ထားတယ်; Start တိုင်း LLM ဆီ
     ပါသွားတယ်)
   - **🎭 Role-play** — ဇာတ်ကောင် / အခြေအနေ ကြိုရေးရန် text field (ဥပမာ
     `You are a pirate captain…`); **Start တိုင်း System prompt နောက်မှာ
     အလိုလို ပေါင်းထည့်ပြီး LLM ဆီ ပို့တယ်**; နှစ်ခုလုံး auto-save (run နေစဉ်
     ပြောင်းလည်း နောက်အလှည့်က စသုံးတယ်)
   - **မှတ်မိမယ့် စကားအလှည့် (turns)** — 0–12 (default 6) — စကားပြောခဲ့တဲ့
     အလှည့်ဘယ်လောက် မှတ်မလဲ
   - ရွေးတိုင်း `.cache/robots_models.json` / `.cache/robots_routing.json` မှာ
     save ဖြစ်တယ်။ Robot mode မှာ Source က mic ပဲဖြစ်ရမယ် (Source radio
     မပေါ်ဘူး) — ပြောရန် PTT / Write-to-talk ပဲ သုံးတယ်။
5. **Source** (radio) — `System audio (BlackHole)` သို့မဟုတ် `Microphone`။
   - **System audio** = BlackHole 2ch (Multi-Output Device ကနေ ယူ) — EN→MY
     အတွက် သူများပြောတဲ့အသံ/Chrome/player အသံ။
   - **Microphone** = ရွေးထားတဲ့ mic (အောက်က **Microphone input** dropdown
     ပေါ်လာမယ်; `Auto (system default input)` သို့မဟုတ် တစ်ခ်ခု)။
   - Both mode မှာ Source radio ကို ဖျောက်ထားပြီး mic / speaker / virtual
     dropdown ကို အမြဲ ရွေးလို့ရတယ် (EN→MY က BlackHole 2ch ကနေ ဖမ်းမယ်,
     MY→EN က ရွေးထားတဲ့ mic ကနေ ဖမ်းမယ်)။
6. **Audio output** (checkbox — လိုချင်တာ အားလုံး တစ်ခါတည်း ခြစ်နိုင်တယ်):
   - **Browser Stream (LAN page)** — default။ TTS အသံကို LAN page
     (`http://<Mac-IP>:8765/`) ကနေ နားထောင်။
   - **Speakers / Device** — Mac output device (AirPods, MacBook Air Speakers,
     Bluetooth …) ကနေ တိုက်ရိုက်ထုတ်။ `Speaker / Output device` dropdown
     ပေါ်လာမယ်။
   - **🎙 Virtual mic (BlackHole)** — TTS အသံကို BlackHole ထဲ ပို့ပြီး
     OmeTV/OBS/Zoom တို့ရဲ့ microphone အဖြစ် သုံး။ `Virtual mic device
     (BlackHole)` dropdown ပေါ်လာမယ် (input သုံးနေတဲ့ BlackHole ကို ဖယ်ထားတယ်;
     မတူတဲ့ device လိုတယ် — BlackHole 16ch လိုရင်
     `brew install --cask blackhole-16ch`)။
   - ဘာမှ မခြစ်ရင် TTS မတင်ဘဲ စာသားပဲ ပြမယ်။ ရွေးထားတာတွေကို
     `.cache/output_settings.json` မှာ save ထားတယ်။
7. **▶ Start / ■ Stop** (toggle button တစ်ခုတည်း) — Start နှိပ်ရင် model
   တွေ တင်ပြီး capture စတယ်; run နေစဉ် ခလုတ်က **■ Stop** ဖြစ်သွားတယ်,
   ပြန်နှိပ်ရင် ချက်ချင်းရပ်တယ် (queue ထဲက အသံတွေ လွှင့်ပစ်တယ်)။
   **🔄 Refresh device list (mic + output)** — AirPods/Bluetooth/mic အသစ်
   ထိုးပြီး စာရင်း မပြင်ရင် နှိပ်ပါ (dropdown တစ်ခုချင်းစီမှာလည်း refresh
   button ရှိတယ်)။
8. **Status / အခြေအနေ** — လက်ရှိ အခြေအနေ (model တင်နေတယ် / listening /
   PTT …)။
9. **စာသား box များ** — ပုံမှန် mode: English box + မြန်မာ box။ Both mode:
   box နှစ်စုံ — **🔊 သူများပြောတာ (EN→MY)**: English မူရင်း → မြန်မာ
   ဘာသာပြန်; **🎤 ကိုယ်ပြောတာ (MY→EN)**: မြန်မာ မူရင်း → English ဘာသာပြန်။
   My Robots mode: box ၃ ခု — **🎤 ကိုယ်ပြောတာ (မြန်မာ)** →
   **🤖 Robot (English)** → **🤖 Robot (မြန်မာ)**, နဲ့ **🧹 Robot မှတ်တမ်း
   ရှင်းရန်** button (box + စကားပြောမှတ်တမ်း ရှင်းတယ်)။
10. **Options / ရွေးချယ်စရာများ**:
    - **English only** (EN→MY) / **မြန်မာစာသားပဲ ပြ** (MY→EN) — ဘာသာပြန်
      မလုပ်ဘဲ မူရင်းစာသားပဲ ပြ (အသံမထုတ်)။
    - **Floating subtitle window** — always-on-top floating subtitle window
      ဖွင့် (Both mode မှာ window နှစ်ခု — EN→MY နဲ့ MY→EN — တစ်ခုနဲ့တစ်ခု
      မထပ်အောင် ရွှေ့ထားတယ်; mouse နဲ့ ဆွဲရွှေ့လို့ရတယ်)။ **🤖 My Robots**
      mode မှာတော့ ဒီ checkbox ကို ဖျောက်ထားပြီး floating window မပေါ်ဘူး
      (စာသားကို robot box ၃ ခု + avatar bubble မှာ ပြတယ်)။
    - **🎤 Push-to-talk overlay (MY→EN / Customize — ဖိထားမှ ဖမ်း)** — default
      ပိတ်။ ခြစ်ထားပြီး **▶ Start** နှိပ်မှ စတဲ့အခါ ညာဘက်အပေါ်ထောင့်မှာ
      ခလုတ်လေး ပေါ်လာမယ်; ဖိထားစဉ်ပဲ mic ကို နားထောင်ပြီး လွှတ်လိုက်တာနဲ့
      ချက်ချင်း ဘာသာပြန်ပို့တယ် (pause/settle စောင့်စရာမလို)။ **MY→EN**
      leg နဲ့ **Customize Models (Source = Microphone — ဘယ် input/output
      language မဆို)** တို့မှာ အလုပ်လုပ်တယ်; ပုံမှန် EN→MY mode က မထိဘူး
      (ဆက်နားထောင်နေတယ်)။ စကားမပြောဘဲ နှိပ်မိရင် ဘာမှ မပို့ဘဲ ပစ်တယ်။
      Checkbox က `.cache/ui_settings.json` မှာ save ဖြစ်တယ်။ **နေရာရွှေ့ရန်:**
      ခလုတ်ရဲ့ အပေါ်ဘက်က အစက်လေး ၃ ခုပါ bar ကို ဖိဆွဲပြီး လိုချင်တဲ့နေရာ ရွှေ့ပါ
      (ခလုတ်ကို ဖိတာက ဖမ်းတာ၊ bar ကို ဖိတာက ရွှေ့တာ)။ ရွှေ့ထားတဲ့ နေရာကို
      မှတ်ထားပြီး နောက် session မှာ အတိုင်းပြန်ပေါ်တယ် (`.cache/ptt_window.json`)။
    - **⌨️ Write-to-talk window (MY→EN / Customize — စာသားရိုက်ပြီး ပို့)** —
      default ပိတ်။ ခြစ်ထားပြီး **▶ Start** နှိပ်မှ သီးခြား text-field window
      တစ်ခု (PTT နဲ့ မတူတဲ့ window အသစ်) ပေါ်လာမယ် — စာသားရိုက်ပြီး Enter နှိပ်ရင်
      ချက်ချင်းပို့တယ် (mic မဖမ်းဘဲ၊ ASR မသုံးဘဲ)။ **MY→EN** leg (Both ရဲ့
      MY→EN leg အပါ) နဲ့ **Customize Models (Source = Microphone — ဘယ်
      language pair မဆို)** တို့မှာ အလုပ်လုပ်တယ်; ပုံမှန် EN→MY နဲ့ system audio
      (BlackHole) session တွေမှာ မပေါ်ဘူး။ Window ထဲက **✓ ဘာသာပြန်** checkbox
      (default ON) — ON ဆိုရင် ရွေးထားတဲ့ input language → output language
      ဘာသာပြန်ပြီး TTS ဖတ်မယ်; OFF ဆိုရင် ရိုက်ထားတဲ့စာသားကို output
      language အတိုင်း တိုက်ရိုက်ဖတ်မယ် (ဘာသာမပြန်)။ Enter နှိပ်ပြီးရင် focus က
      text field ထဲမှာပဲ ဆက်ရှိမယ် (ဆက်ရိုက်လွယ်အောင်); Esc သို့မဟုတ် အပြင်
      နှိပ်မှ focus လွှတ်မယ်။ ပို့ပြီးရင် `⏳ …` → `✓ ပို့ပြီး` (မပို့ရင်
      `⚠️ မပို့ရ`) ခဏပြမယ်။ PTT နဲ့ Write ကို တွဲခြစ်လည်း ရတယ် (window
      နှစ်ခု သီးခြားပေါ်မယ်); Write ခြစ်ပြီး PTT မခြစ်ရင် session တစ်ခုလုံး mic
      ကို လုံးဝမဖမ်းဘူး — ရိုက်ထည့်တဲ့စာသားပဲ ပို့မယ်။ နေရာရွှေ့ရန်: အပေါ်က
      အစက်လေး ၃ ခုပါ bar ကို ဖိဆွဲပါ (`.cache/write_window.json` မှာ မှတ်ထား);
      checkbox အခြေအနေကို `.cache/write_settings.json` မှာ မှတ်ထားတယ်။
    - **Advanced diagnostics / အဆင့်မြင့် တိုင်းတာချက်** — ဖွင့်ရင် p95 latency,
      queue depth, error count, uptime စတဲ့ အသေးစိတ် box ပေါ်လာမယ် (default
      ပိတ်)။
    - **TTS speed / အသံအမြန်နှုန်း** — Browser Stream အတွက်ပဲ (0.5–2.0,
      default 1.25); Speakers က natural speed။
11. **LAN page link** — Browser Stream ဖွင့်ထားရင် `http://<Mac-IP>:8765/`
    ကို ပြပေးမယ်။
12. **History / မှတ်တမ်း** — စာကြောင်းတိုင်း (`EN:`/`MY:`; Both mode မှာ
    `[en2my]`/`[my2en]` တပ်ပြီး)။
13. **Diagnostics / အခြေအနေ တိုင်းတာချက်** — ASR · Translate · TTS latency
    (ms), drop count (TTS queue, translate queue, speaker backlog, browser
    queue, no-voice, loop guard), input RMS + VAD noise floor, လက်ရှိ/အမြင့်ဆုံး
    memory (RSS)။ Session အသစ် Start တိုင်း ပြန်စတယ်။

## ၃။ အသုံးများတဲ့ flow များ

### A. EN → MY — Chrome / player ရဲ့ English အသံကို မြန်မာလို နားထောင်

1. Direction = **English → မြန်မာ**
2. Source = **System audio (BlackHole)** (BlackHole 2ch + Multi-Output Device
   ချိန်ထားရမယ် — `README.md` "သင်ကိုယ်တိုင် လုပ်ရမယ့် အရာ" ကြည့်ပါ)
3. Audio output = **Browser Stream** (default) / **Speakers** / **Virtual mic**
   — လိုတာ ခြစ်
4. **▶ Start** → LAN page ကို ဖွင့်ပြီး အသံနားထောင် (autoplay တားထားရင်
   screen တစ်ချက်တို့ပါ)
5. ရပ်ချင်ရင် **■ Stop**

### B. MY → EN — မြန်မာလိုပြောပြီး English အသံထွက်

1. Direction = **မြန်မာ → English**
2. Source = **Microphone** → **Microphone input** ရွေး (Auto သို့မဟုတ်
   mic တစ်ခ်ခု)
3. Audio output = **Virtual mic (BlackHole 16ch)** (OmeTV/Meet ရဲ့ mic အဖြစ်
   သုံးရန်) သို့မဟုတ် **Speakers** / **Browser Stream**
4. လိုရင် Options → **🎤 Push-to-talk overlay** / **⌨️ Write-to-talk window**
   ခြစ် (တစ်ခုတည်း သို့မဟုတ် နှစ်ခုလုံး)
5. **▶ Start** → စကားပြော (PTT ဆိုရင် ညာဘက်အပေါ်ထောင့်က ခလုတ်ကို ဖိထားပြီး
   ပြော၊ လွှတ်လိုက်ရင် English ထွက်မယ်)။ Write-to-talk ဆိုရင် ပေါ်လာတဲ့
   window ထဲမှာ မြန်မာစာသား ရိုက်ပြီး Enter နှိပ်လိုက်ရင် English ထွက်မယ်
   (တိတ်ဆိတ်ချိန်/ညဘက် စာရိုက်ပြီး ပြောချင်ရင် သုံးရန်)။

### C. Customize Models — ဘာသာစကား/model ကိုယ်တိုင်ရွေး

1. Direction = **🧩 Customize Models**
2. **Input language** → **Output language** ရွေး
3. **ASR** · **Translator** · **TTS** ရွေး (ဘာသာစကားနဲ့ မကိုက်တဲ့ model
   မပေါ်ဘူး; Translator = Off ဆိုရင် ဘာသာမပြန်ဘဲ စာသားပဲ; ဘာသာစကားတူဆိုရင်
   TTS က မူရင်းစာသားကို ဖတ်မယ်)
4. Source / Audio output ရွေး → **▶ Start** (ရွေးချယ်မှုတိုင်း save ဖြစ်ပြီး
   နောက်တစ်ခါ ဝင်ရင် အတိုင်းပြန်ပေါ်တယ်)
5. **🎤 Push-to-talk** လိုရင် Options → **🎤 Push-to-talk overlay** ခြစ်ပြီး
   Source = **Microphone** ရွေးပါ → Start နှိပ်ရင် ညာဘက်အပေါ်ထောင့်
   ခလုတ်လေး ပေါ်လာမယ်; ဖိထားစဉ်ပဲ mic နားထောင်ပြီး လွှတ်လိုက်တာနဲ့
   ရွေးထားတဲ့ output language ကို ချက်ချင်း ဘာသာပြန်ပေးမယ် (default ပိတ် —
   ခြစ်ထားပြီး Start နှိပ်မှ အလုပ်လုပ်တယ်)
6. **⌨️ Write-to-talk** လိုရင်လည်း Source = **Microphone** နဲ့ Options →
   **⌨️ Write-to-talk window** ခြစ်ပါ → Start နှိပ်ရင် text-field window
   ပေါ်လာမယ်; ရိုက်ပြီး Enter နှိပ်ရင် ရွေးထားတဲ့ output language ကို
   ဘာသာပြန်ပြီး (checkbox ON) TTS ဖတ်မယ်; checkbox OFF ဆိုရင် ရိုက်ထားတာ
   အတိုင်း output voice နဲ့ ဖတ်မယ်။ PTT နဲ့ တွဲသုံးလို့လည်း ရတယ်။

### D. Both Customize — EN→MY + MY→EN တစ်ပြိုင်တည်း (OmeTV/Meet)

1. Direction = **🔀 Both Customize (EN→MY + MY→EN)**
2. Model ၆ ခု ရွေး (default — EN→MY: Qwen3-ASR + MyTranslation-300M-Base +
   Nara Mini v1; MY→EN: freococo + MyanmarTranslator-210M-Pro + Kokoro-82M)
3. Device တွေ ရွေး — **Mic** (ကိုယ့်အသံအတွက်), **Speaker / Output device**
   (AirPods/Headphone — EN→MY မြန်မာအသံ), **Virtual mic** (BlackHole 16ch —
   MY→EN English အသံကို ဟိုဘက်က ကြားမယ်)။ ⚠️ **နားကြပ်သုံးပါ** — speaker
   ကနေ ထွက်တဲ့ မြန်မာအသံ mic ထဲ ပြန်ဝင်ရင် echo ဖြစ်တယ်။ BlackHole 2ch
   (system input) နဲ့ virtual mic (BlackHole 16ch) မတူရမယ်။
4. **▶ Start** → စာသား box နှစ်စုံ၊ floating window နှစ်ခု (ခြစ်ထားရင်) နဲ့
   history `[en2my]`/`[my2en]` tags တွေ တွေ့ရမယ်။ Options က **🎤 PTT** /
   **⌨️ Write-to-talk** popup တွေကတော့ **MY→EN (mic) leg** ကိုပဲ သက်ရောက်တယ်
   (EN→MY leg က ဆက်နားထောင်နေတယ်)။

### E. 🤖 My Robots — မြန်မာလိုပြောပြီး Ollama AI နဲ့ စကားပြော

1. (တစ်ကြိမ်) Ollama ကို ဖွင့်ထားပြီး model ဆွဲထားပါ — ဥပမာ
   `ollama pull bonsai-2:4b` (Ollama က local `http://127.0.0.1:11434` မှာ
   run နေရမယ်; တခြား machine ဆိုရင် URL ပြောင်းထည့်ပါ)
2. Direction = **🤖 My Robots (မြန်မာပြော → AI ဖြေ)**
3. **🤖 My Robots** accordion ထဲမှာ ASR · Translator MY→EN · Translator
   EN→MY · TTS ရွေး; **Ollama URL** / **Ollama model** ထည့်ပြီး **🔄 စစ်ဆေး /
   မော်ဒယ်စာရင်း** နှိပ်ပြီး ✅ ဖြစ်ကြောင်း စစ်ပါ (System prompt နဲ့ memory
   turns ကိုလည်း ညှိနိုင်တယ်)။ **Role-play** လုပ်ချင်ရင် **🎭 Role-play**
   field ထဲမှာ ဇာတ်ကောင်/အခြေအနေ ကြိုရေးထားပါ — Start တိုင်း System prompt
   နောက်မှာ ပေါင်းထည့်ပြီး LLM ဆီ ပို့မယ်; auto-save ဖြစ်တယ်။
4. Options မှာ **🎤 Push-to-talk overlay** နဲ့/သို့မဟုတ် **⌨️ Write-to-talk
   window** ခြစ်ပါ (Write မခြစ်ထားရင် PTT ကို အလိုလို ဖွင့်ပေးတယ်) — Robot
   mode မှာ ဒီနှစ်ခုထဲက တစ်ခုခုနဲ့ပဲ ပြောလို့ရမယ် (mic ကို အမြဲ မဖမ်းဘူး)
5. Audio output ရွေး (Stream / Speakers / Virtual mic — ဘာမှ မခြစ်ရင်
   စာသားပဲ) → **▶ Start**
6. ပြောရန် — PTT ခလုတ်ကို ဖိထားပြီး မြန်မာလိုပြော၊ လွှတ်လိုက်ရင်
   Robot ဆီ ပို့မယ်; သို့မဟုတ် Write window ထဲမှာ စာရိုက်ပြီး Enter။
   Write window ရဲ့ **✓ ဘာသာပြန်** — ON = ဘာသာပြန်ပြီး LLM ဆီပို့; OFF =
   ရိုက်တဲ့စာသားအတိုင်း LLM ဆီ တိုက်ရိုက်ပို့ (ဥပမာ English လို ရိုက်ပြီး
   LLM ကို တိုက်ရိုက်မေးချင်ရင်)။
7. Robot ဖြေနေချိန် (status **🤖 ဖြေနေတယ် — ခဏစောင့်ပါ …**, PTT panel က
   🤖 ပြပြီး ဖိလည်း မရ) ထပ်ပို့ရင် **ignore** ဖြစ်မယ် — အဖြေပြီးမှ
   ပြန်ပို့ပါ။ Box ၃ ခုမှာ ကိုယ့်စကား / Robot English / Robot မြန်မာ
   ပြမယ်။
8. **🎭 3D Avatar ကြည့်ရန်** — My Robots Start လုပ်ထားချိန် (LAN server
   `:8765` ဖွင့်နေချိန်) browser မှာ **`http://127.0.0.1:8765/avatar/`**
   ဖွင့်ပါ (GUI ရဲ့ link ကိုလည်း နှိပ်လို့ရတယ်)။ VRM avatar က Robot ရဲ့
   စကားသံနဲ့ ပါးစပ် **lip-sync** လုပ်မယ် (အသံအတိုးအကျယ်နဲ့ သရသံအလိုက်
   ပါးစပ်ပွင့်/ပိတ် + ပုံသဏ္ဍာန် ပြောင်း — `aa` နဲ့ `ih/ee/oh/ou` ရောစပ်;
   Mac speakers / virtual mic ကြားရတဲ့ အသံနဲ့ အမီလိုက်အောင် viewer က
   `/pcm?rate=1` ကို သုံးတယ်၊ TTS speed slider က Browser Stream အတွက်ပဲ)၊
   နားထောင်နေတယ် / စဉ်းစားနေတယ် / **ပြောနေတယ်** (Robot အဖြေစာသား
   ရောက်တာနဲ့ ပြောင်း) ဟန် ပြောင်းမယ်။ **စာတန်း (subtitle) က default ပိတ်ထားတယ်** —
   ညာဘက်အပေါ်ထောင့်က **⚙️** ကို နှိပ်ပြီး **💬 စာတန်း · Show subtitles**
   ကို ဖွင့်မှ Robot အဖြေ စာသားကို **အောက်ခြေက caption bar** ကြီးထဲမှာ
   (🤖 AI badge နဲ့)၊ ကိုယ်ပြောတာကို အဲဒီအပေါ်က pill လေးမှာ ပြမယ်
   (ရွေးချယ်မှုကို browser မှာ သိမ်းထားတယ်) (viewer က Robot ရဲ့ အသံကို
   မထုတ်ဘူး — အဲဒါကို Audio output ကနေ သီးခြားနားထောင်ရတယ်; avatar ကို
   click နှိပ်လိုက်ရင် တုံ့ပြန်သံ တိုလေး ဖွင့်တာတစ်ခုပဲ viewer က
   အသံထုတ်တယ်)။
   **ကင်မရာ** — mouse left button ဖိဆွဲ = avatar ကို ပတ်လည်လှည့်ကြည့်၊
   right button ဆွဲ = ဘေးတိုက်ရွှေ့ကြည့် (pan)၊ scroll = zoom၊ double-click
   (သို့ ⚙️ Settings → **⟲ ကြည့်ပုံ ပြန်ထားရန် (Reset view)**) = မူလကြည့်ပုံ
   ပြန်ထားရန်။ အားလုံး ကြည့်ပုံသက်သက်သာ — Robot ရဲ့ direction/အခြေအနေကို
   လုံးဝ မသက်ရောက်ဘူး။
   **Avatar ကို mouse နဲ့ ထိရင် တုံ့ပြန်** — cursor ကို avatar ပေါ် ရွှေ့ထားရင်
   မျက်လုံးနဲ့ ခေါင်းက cursor ဘက်လိုက်ကြည့်တယ် (cursor က လက်ခလယ်လေး
   ဖြစ်သွားမယ်)။ Drag မလုပ်ဘဲ **click တစ်ချက်** နှိပ်ရင် နေရာအလိုက် —
   **ခေါင်း** (ထိတ်လန့် surprised + နောက်သို့လန့်ခနဲ)၊ **မျက်နှာ** (ရှက်ကာ
   happy + ခေါင်းစောင်း)၊ **ကိုယ်** (မနှောက်ပါနဲ့ angry + တုန်ခါ) — အမူအရာ
   + ခန္ဓာကိုယ်လှုပ်ရှားမှုနဲ့အတူ မြန်မာစာသား **ပူဖောင်းလေး** (ဥပမာ
   "ဟယ်! လန့်သွားတယ်" / "ရှက်သွားတယ် နော်" / "မနှောက်ပါနဲ့ဦး") ပေါ်ပြီး
   ~၁.၈ စက္ကန့်အကြာ ပြန်ငြိမ်တယ်။ `.cache/avatar/voice/` ထဲမှာ
   တုံ့ပြန်သံ ဖိုင်တွေ (head_01.wav … body_02.wav) ရှိရင် အဲဒီအသံကို viewer
   ထဲမှာ ချက်ချင်းဖွင့်ပြီး ပါးစပ်က အသံနဲ့အတူ လိုက်ရွှေ့တယ် (lip-sync)။
   အသံဖိုင်တွေကို ဒီလို ကိုယ်တိုင်ထုတ်နိုင်တယ် —
   `PYTHONPATH=src python -m myanmar_live_translator.avatar_voice --tts nara`
   (`--tts howard` / `--force` လည်း ရ)။ အသံဖိုင် မရှိရင် ပူဖောင်းစာသား +
   အမူအရာပဲ ပြမယ် (အသံမထွက်ဘူး)။
   **ဉာဏ်ရည်တုနဲ့ ကိုယ်ပိုင်တုံ့ပြန်စကား (LLM poke reply)** — click နှိပ်ပြီး
   ~၂–၅ စက္ကန့်အကြာမှာ အရင် canned စာသားအစား My Robots သုံးနေတဲ့ Ollama
   model (URL / model / System prompt / 🎭 Role-play အတူတူ) က ဇာတ်ကောင်နဲ့
   ကိုက်ညီတဲ့ အင်္ဂလိပ်စကားတစ်ကြောင်း (၅–၁၂ လုံး) ရေးပြီး မြန်မာပြန်ထားတဲ့
   **အဝါရောင် ပူဖောင်း** (`poke-llm`) နဲ့ အစားထိုးပြမယ်; အသံကို Nara နဲ့
   ထုတ်ပြီး `.cache/avatar/voice/poke-<hash>.wav` မှာ cache လုပ်ထားတယ်
   (lip-sync ပါ လိုက်ရွှေ့)၊ reply ရဲ့ `[mood:…]` tag က အမူအရာကို ချိန်တယ်။
   Robot က စဉ်းစားနေချိန် (🤖 ဖြေနေတယ်) မှာ poke လုပ်ရင် ကျော်သွားတယ်။
   ပိတ်ချင်ရင် app ကို မတင်ခင် `AVATAR_POKE_LLM=0` (LLM မသုံး၊ canned ပဲ)
   သို့ `AVATAR_POKE_TTS=off` (အသံ clip မထုတ်၊ စာသားပဲ) ပေးပါ။ My Robots
   session မဖွင့်ထားရင် EN→MY အတွက် VoxNexus ကို သီးခြား အလိုအလျောက် တင်တယ်
   (ပထမတစ်ခါ ~စက္ကန့်အနည်းငယ် ကြာနိုင်တယ်)။
   Robot ရဲ့ ခံစားချက် (mood) ကိုလည်း LLM ပြန်စာအဆုံးမှာ ထည့်တဲ့
   `[mood:happy]` စတဲ့ tag (neutral / happy / sad / angry / surprised /
   relaxed) ကနေ avatar မျက်နှာအမူအရာ ပြောင်းပေးတယ် — tag ကို
   စာသား/အသံ/မှတ်တမ်းထဲ မထည့်ဘူး၊ အလှည့်အသစ်စတိုင်း neutral ပြန်။
   Emotion အလိုက် ခေါင်းလှည့်/ကိုယ်ဟန်/လက်ဟန် အနည်းငယ်လည်း ပြောင်းတယ်
   (happy = ခေါင်းမော့ + လက်ဖွင့် + ခေါင်းညိတ်သလို၊ sad = ခေါင်းငုံ့ +
   ပခုံးငိုက် + လက်တွင်းသိပ်၊ surprised = ခေါင်းမော့ + လက်ဖွင့်၊
   angry = ခေါင်းကိုင်း + တုန်ခါမှုအနည်းငယ်၊ relaxed = ခေါင်းစောင်း
   အေးဆေး)။
   **လက်ဟန် (code နဲ့ပဲ — `.vrma` ဖိုင် မလို)** — session စတင်ချိန် ညာလက်ကို
   ခေါင်းဘေးမြှောက်ပြီး **လက်ပြ (wave)** ~၂ စက္ကန့်၊ စဉ်းစားနေချိန်
   **လက်ကို မေးစေ့ဘက်မြှောက် (thinking)**၊ ပြောနေချိန် **လက်နှစ်ဖက်
   ဗိုက်ရှေ့မှာ စကားနဲ့အတူ လှုပ်ရှား (talking)**၊ နားထောင်နေချိန်
   ခေါင်းညိတ်။
   **🎭 Avatar model** — robots accordion ထဲက **🎭 Avatar model** dropdown က
   `.cache/avatar/*.vrm` ဖိုင်တွေထဲက 3D viewer မှာ ပြမယ့် model ကို
   ရွေးတယ် (default အဖြစ် `.cache/avatar_model.json` မှာ သိမ်းတယ်)။
   repo ထဲမှာ model ဖိုင် မပါဘူး — model မရှိသေးရင် browser viewer ရဲ့
   **⚙️ Settings → 🎭 Avatar model → 📁 .vrm ဖိုင် ရွေးထည့်** ကနေ
   `.vrm` ဖိုင် upload လုပ်နိုင်တယ် (`.cache/avatar/` ထဲ သိမ်းပြီး
   viewer မှာ ချက်ချင်းပြ)။ Upload ပြီးရင် GUI က **🔄 ဖိုင်စာရင်း ပြန်စစ်**
   နှိပ်ပြီး dropdown မှာ အသစ်ပေါ်လာတာကို ရွေးလို့ရတယ်။ Viewer ရဲ့
   ⚙️ Settings ထဲက dropdown နဲ့လည်း model ရွေးလို့ရတယ် (အဲဒါက browser
   တစ်ခုချင်းစီ မှတ်ထားတယ်)။ မကြိုက်တဲ့ model ကို ဖျက်ရန် — viewer ⚙️ Settings
   ထဲက dropdown ဘေးက **🗑** ခလုတ် (confirm မေးမယ်)၊ သို့မဟုတ် GUI မှာ
   **🗑 ရွေးထားတဲ့ model ဖိုင် အပြီးဖျက်မှာ သေချာပါတယ်** checkbox ကို
   အရင်ခြစ်ပြီး **🗑 ရွေးထားတဲ့ model ဖျက်** ကို နှိပ်ပါ — ဖိုင်က
   `.cache/avatar/` ထဲကနေ အပြီးဖျက်ပါမယ်။
   ကိုယ်ပိုင် VRM model ကို `<workspace>/.cache/avatar/` ထဲမှာ
   `default.vrm` (သို့ တခြား `.vrm`) ထည့်ထားရင် သုံးမယ်; model မရှိရင်
   "VRM model မတွေ့ပါ" ပြမယ်။ URL မှာ `?model=<filename.vrm>` ထည့်ရင်
   folder ထဲက တခြား model ကို ရွေးလို့ရတယ်။ Viewer app ကို `avatar/`
   folder က Vite app က ဆောက်ပေးတာ (`./run.sh` က dist မရှိရင် အလိုလို
   build လုပ်တယ်; Node.js/npm မရှိရင် `cd avatar && npm install && npm run
   build` ကို ကိုယ်တိုင်လုပ်ရမယ်)။

## ၄။ LAN page (`http://<Mac-IP>:8765/`) — Browser Stream

- Browser Stream ခြစ်ထားရင် TTS အသံကို LAN page ကနေ နားထောင်တယ်
  (ဖုန်း/တခြား device ကနေလည်း ရ; Mac နဲ့ တစ်ခုတည်းသော network ပေါ်မှာ)။
- Page ဖွင့်တာနဲ့ အသံ auto-play စမ်းတယ် (browser က တားထားရင် screen ကို
  တစ်ချက်တို့ပါ)။ စာသားက screen အလယ်မှာ ပြတယ်။
- ဖုန်း screen မပိတ်အောင် wake lock ထိန်းထားပြီး Mac ဘက်မှာ `caffeinate`
  နဲ့ နိုးနေစေတယ်။
- ၄ စက္ကန့်ထက် နောက်ကျနေတဲ့ audio backlog ကို ပစ်ပြီး auto-reconnect လုပ်တယ်
  (လိုရင် `↻ Restart connection` နှိပ်လို့ရတယ်)။
- Stream port 8765 မှာ authentication မရှိလို့ ယုံကြည်ရတဲ့ local network
  မှာပဲ ဖွင့်ပါ။

## ၅။ Settings သိမ်းရာ ဖိုင်များ (parent `.cache/`)

| ဖိုင် | ဘာသိမ်းသလဲ |
|---|---|
| `.cache/custom_models.json` | Customize Models ရွေးချယ်မှု (source, target, asr, translator, tts) |
| `.cache/both_models.json` | Both Customize model ၆ ခု |
| `.cache/both_routing.json` | Both mode device ရွေးချယ်မှု (mic, speaker, virtual) |
| `.cache/output_settings.json` | Audio output checkbox + speaker/virtual device |
| `.cache/ui_settings.json` | Push-to-talk + Write-to-talk checkbox (`ptt`, `write`) |
| `.cache/ptt_window.json` | PTT panel ရွှေ့ထားတဲ့ နေရာ |
| `.cache/write_window.json` | Write-to-talk window ရွှေ့ထားတဲ့ နေရာ |
| `.cache/write_settings.json` | Write-to-talk `✓ ဘာသာပြန်` checkbox အခြေအနေ |
| `.cache/robots_models.json` | My Robots ရွေးချယ်မှု (ASR, translator_in, translator_out, tts, url, model, prompt, memory_turns) |
| `.cache/robots_routing.json` | My Robots device ရွေးချယ်မှု (mic, speaker, virtual) |
| `.cache/avatar/*.vrm` | 3D Avatar viewer အတွက် VRM model ဖိုင်များ (repo ထဲ မပါ; user ကိုယ်တိုင်ထည့်ရန် — `default.vrm` သို့မဟုတ် ဖိုင်အမည်အလိုက်) |

Page reload / app restart လုပ်လည်း အတိုင်းပြန်ပေါ်တယ်။

## ၆။ ပြဿနာများ (အမြန်ရှာနည်း)

- **Status မှာ BlackHole မတွေ့ဘူး** → `brew install --cask blackhole-2ch` +
  Multi-Output Device ချိန် (`README.md` ကြည့်ပါ)။
- **AirPods/mic အသစ်ထိုးပြီး dropdown မပြင်** → **🔄 Refresh device list**
  နှိပ်ပါ။
- **Virtual mic dropdown မှာ BlackHole 16ch မရှိ** →
  `brew install --cask blackhole-16ch`။
- **Input နဲ့ output device တူနေရင်** → System audio အတွက် BlackHole 2ch ကို
  input သုံးပြီး output ကို BlackHole 16ch ရွေးပါ (PortAudio error တက်တယ်)။
- **TTS အသံ မထွက်** → Audio output checkbox ခြစ်ထားရဲ့လား၊ Browser Stream
  ဆိုရင် LAN page ဖွင့်ထားရဲ့လား၊ TTS = Off မဟုတ်ရဲ့လား စစ်ပါ။
- **First Start နှေးတယ်** → model တင်နေတာ (~20–40 s ပထမအကြိမ်)။
- **My Robots: History မှာ `⚠️` error** → Ollama ဖွင့်ထားရဲ့လား
  (`http://127.0.0.1:11434`), model ဆွဲထားရဲ့လား (`ollama pull <model>`),
  URL/model အမှန်ရိုက်ထားရဲ့လား စစ်ပါ; **🔄 စစ်ဆေး / မော်ဒယ်စာရင်း** နှိပ်ရင်
  ✅/⚠️ ပြမယ်။
- **My Robots: ပြောလို့မရ / Start မရ** → PTT သို့မဟုတ် Write-to-talk
  checkbox တစ်ခုခု ခြစ်ထားရဲ့လား စစ်ပါ (Robot mode က အဲဒါတွေနဲ့ပဲ ပြောတယ်);
  Robot ဖြေနေချိန် ထပ်ပို့ရင် ignore ဖြစ်တာ ပုံမှန်ပါ။
- **Myanmar text မထွက် / error** → Diagnostics box နဲ့ History ကို ကြည့်ပါ;
  model ဖိုင်တွေ ရှိမရှိ `MODELS.md` §၃ runbook နဲ့ စစ်ပါ။
- အသေးစိတ် CLI/GUI အခြေအနေ — `PROJECT_STATE.md` §0 (handoff) နဲ့ §6
  (recent changes); model အသုံးပြုပုံ — `MODELS_USAGE.md`။
