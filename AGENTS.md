# AGENTS.md — live_subtitle (English → မြန်မာ real-time subtitles)

ဒီဖိုင်က ဒီ project ကို ဆက်လုပ်မယ့် AI agent အတွက် handoff ဖြစ်ပါတယ်။ စကနေ ပြန်ရှင်းပြစရာ မလိုအောင် လက်ရှိအခြေအနေ အားလုံးကို ဒီမှာ မှတ်ထားတယ်။

## ၁။ Project က ဘာလုပ်တာလဲ

macOS (Apple Silicon) ပေါ်မှာ လုပ်ဆောင်တဲ့ **real-time English → မြန်မာ live subtitle system** ဖြစ်တယ်။

- Chrome မှာ ဖွင့်ထားတဲ့ English video ရဲ့ **system audio** ကို BlackHole 2ch loopback နဲ့ ဖမ်းတယ်။
- Qwen3-ASR-0.6B (MLX) နဲ့ English စာသားထုတ်တယ်။
- VoxNexus-MT-0.6B (GGUF, persistent process) နဲ့ မြန်မာပြန်တယ်။
- မြန်မာစာသားကို **ချက်ချင်း** (delay မထည့်ဘဲ) terminal + always-on-top floating window (mouse နဲ့ ရွှေ့လို့ရ) မှာ ပြတယ်။
- `--web` ပေးထားရင် Mac ပေါ်က **Howard 0.6B TTS** နဲ့ မြန်မာအသံထုတ်ပြီး LAN browser ကို **audio-only stream** (`/pcm`, `/stream`) ပို့တယ်။ Browser မှာ model ဘာမှ မတင်ရဘူး။

**Default က စာသားပဲ — အသံမပါဘူး။** အသံလိုရင် `--web` ကို ကိုယ်တိုင်ထည့်ရတယ်။

## ၂။ လက်ရှိအခြေအနေ (Status)

- ✅ အလုပ်လုပ်ပြီးသား၊ real Chrome video နဲ့ စမ်းပြီး အောင်မြင်တယ်။
- ✅ **Tests: 59/59 pass** (clean env နဲ့ အောက်မှာ command ရှိတယ်)။
- ✅ Git: `live_subtitle/` က **သီးခြား standalone repo** (branch `main`, commit `95a8778` + ဒီ doc)။ Parent folder `Realtime Translation/` က ဒီ folder ကို `.gitignore` နဲ့ ignore ထားတယ်။
- ✅ ဟောင်းတဲ့ movie-recap `ymdub` code အားလုံး parent repo ကနေ ဖျက်ပြီး (commit `308c3eb`)။
- ⏳ လက်ရှိ မလုပ်ရသေးတာ / optional: TTS queue ပြည့်ရင် စာကြောင်းကျော်တဲ့ ကိစ္စ၊ Howard ရဲ့ mixed English+မြန်မာ စာသား အရည်အသွေး စမ်းသပ်ခြင်း၊ remote push (remote မရှိသေးဘူး)။

## ၃။ Data flow

```
BlackHole/system audio (48k) ──sounddevice──▶ 16k mono PCM blocks (100 ms)
  └─ UtteranceChunker (RMS VAD, silence 350ms, overlap 400ms, max 4s)
       └─ dedup_text (overlap စကားလုံးတွေ ဖျက်)
            └─ Qwen3-ASR-0.6B (MLX) ─▶ English
                 ├─ terminal: [HH:MM:SS] EN: ...
                 ├─ VoxNexus-MT-0.6B ─▶ မြန်မာ
                 │    ├─ terminal: [HH:MM:SS] MY: ...
                 │    ├─ SubtitleWindow (AppKit floating, draggable)
                 │    └─ StreamTTSWorker ─▶ Howard streaming (0.25s chunks)
                 │         └─ StreamHub ─▶ /pcm (raw s16le 24k) / /stream (MP3)
                 └─ (--web မပေးရင် ဒီအထိပဲ)
```

## ၄။ File map (`live_subtitle/`)

| ဖိုင် | တာဝန် |
|---|---|
| `src/live_subtitle/cli.py` | argparse + main loop (`run`, `_handle_chunk`) |
| `capture.py` | `SoundDeviceSource` (BlackHole/mic), `WavFileSource` (ffmpeg → 16k mono), `list_devices()`, `reload_devices()` (`sd._terminate(); sd._initialize()` — PortAudio device list cache ကို refresh, AirPods/Bluetooth အသစ် တက်လာတာ မြင်ရ; stream မဖွင့်ထားချိန်မှာပဲ ခေါ်ရ) |
| `vad.py` | `UtteranceChunker` — RMS VAD chunker (`threshold=0.003`, `noise_factor=1.5`, `silence_ms=350`, `overlap_ms=400`, `chunk_max=4.0`, `min_seconds=0.5`), `pcm_rms` |
| `dedup.py` | overlap window ကြောင့် ထပ်နေတဲ့ စကားလုံးတွေ ဖျက် |
| `asr.py` | `Transcriber` (Qwen3-ASR-0.6B-8bit, MLX; `mlx_audio.stt.load`), `MockTranscriber` |
| `translator.py` | `Translator` — VoxNexus CLI process တစ်ခုတည်း အမြဲဖွင့်ထား (stdin/stdout line protocol, `--n-gpu-layers -1`, first timeout 90s, later 30s, `eng_Latn`→`mya_Mymr`) + `warm_burmese()` — **စာကြောင်းအဆုံး** က `"သည်"` (နောက်မှာ `။` သို့မဟုတ် စာသားအဆုံး) ကို `"ပါတယ်"` အစားထိုး: `သည်(\s*။|\s*$)` → `ပါတယ်\1`; စာကြောင်းအလယ်က `သည်` မထိ; `cli._handle_chunk` က emit/window/TTS မတိုင်မီ ဖြတ်တယ် |
| `tts.py` | `HowardSpeaker` (MLX Howard 0.6B, ref wav + `REF_TEXT`), `synthesize()` / `synthesize_stream()` (stream=True, `streaming_interval=0.25`, `_trim` final chunk ပဲ), `TTSWorker` (local device — web မှာ မသုံးတော့) |
| `ui.py` + `tools/SubtitleWindow.swift` | AppKit borderless floating window helper; `swiftc -O` နဲ့ `.cache/bin/SubtitleWindow` ကို on-demand compile; tab-separated `english\tburmese` lines ကို stdin ကနေဖတ်။ Window က စာသားအလျားအလိုက် **dynamic width/height** (min 240×56, max width 1100, English/Burmese နှစ်ခုလုံး အကန့်အသတ်မရှိ wrap — စာသားအားလုံး ပြည့်ပြည့်စုံစုံ မြင်ရ၊ bottom edge fixed + center) — NSTextField မဟုတ်ဘဲ `SubtitleTextView` (custom NSView) + `TextLayout` (NSTextStorage/NSLayoutManager/NSTextContainer, lineFragmentPadding 0, `.byCharWrapping`) နဲ့ တိုင်း/ဆွဲတာမို့ measurement နဲ့ drawing ကိုက်တယ်; wrapped width = contentMax, height = usedRect + 8pt slack |
| `web.py` | `StreamHub` (subscribers + `set_text`/`snapshot_text` for spoken sentence), `StreamHandler` (`/`, `/subtitle` JSON `{text, seq}`, `/pcm`, `/stream`), `QuietHTTPServer`, `start_server`, `StreamTTSWorker` (hub optional; optional `local` sink for speakers; streaming chunks → `hub.set_text` on first chunk + `hub.publish` and/or `local.write`), `PAGE` (Web Audio player + bottom `#subtitle` polling `/subtitle` every 200 ms — shows the sentence TTS is speaking, independent of the Swift overlay) |
| `gui.py` | Gradio UI (`./run.sh --gui` → `127.0.0.1:7860`): `Session` background thread + `gr.Timer(0.5)` polling; **single toggle button** (`▶ Start` ↔ `■ Stop` via `gr.update(value=..., variant=...)`, `on_toggle` starts/stops `Session`, `refresh()` is 6th output), Start/Stop, Source (**blackhole/mic only** — no file upload, realtime only), **mic input dropdown** (`input_devices()` lists sounddevice inputs with `max_input_channels>0`, `Auto` default, 🔄 refresh, visible only when Source=mic; `parse_mic_choice` → index), **Audio output radio** (default **`stream`** / `off` / `speakers` / `both`) + **speaker dropdown** (`output_devices()` lists outputs with `max_output_channels>0` excluding BlackHole/Multi-Output, `auto` → `local_output_device()`, 🔄 refresh, visible when speakers/both; `parse_speaker_choice`), always-visible **🔄 Refresh device list (mic + speakers)** button → refreshes both dropdowns via `merge_choices()` (keeps current value if still present; `refresh=not session.running()` နဲ့ `reload_devices()` ခေါ်ပြီး AirPods အသစ် ပြ; Source=mic / audio_mode=speakers,both ပြောင်းချိန်မှာလည်း choices refresh), `Session._run` အစမှာ `reload_devices()` + `caffeinate -ims`; stop ရင် `hub.close()` + `server.shutdown()` + `server.server_close()`, `StreamTTSWorker(hub, speaker, local=sink)` streams once to hub and/or local `LocalSpeakerSink` (`tts.py`: persistent high-latency OutputStream + queue pump + `resample_pcm` to device `default_samplerate`, no open/close per sentence); English only, window, TTS speed (stream only); `cli.run(..., should_stop=...)` |
| `run.sh` | wrapper: parent `.venv/bin/python` + `PYTHONPATH=src`, `HF_HOME=../.cache/huggingface`, `LANG=en_US.UTF-8` |
| `tests/` | `test_vad`, `test_dedup`, `test_translator`, `test_ui`, `test_tts`, `test_pipeline`, `test_web`, `test_gui` |

## ၅။ Run ပုံ

Prerequisites (တစ်ခါပဲ လုပ်ရမယ်):
- BlackHole 2ch + Multi-Output Device (MacBook Air Speakers + BlackHole) → System audio output ကို Multi-Output ရွေး; Terminal/App ကို Microphone permission ပေး။
- `ffmpeg` (MP3/atempo/WAV အတွက်) — `/opt/homebrew/bin` မှာ ရှိပြီးသား။
- Python venv: `../.venv` (parent folder) — numpy, sounddevice, mlx_audio, pytest စတာတွေ ပါတယ်။

Commands (folder က `live_subtitle/` ထဲမှာ run ပါ):

```bash
./run.sh --gui                               # Gradio UI → http://127.0.0.1:7860/
./run.sh --source blackhole                  # English + မြန်မာ စာသား (window ပါ)
./run.sh --source blackhole --no-window      # terminal ပဲ
./run.sh --source blackhole --english-only   # English ပဲ
./run.sh --source blackhole --web            # + LAN audio stream (Howard)
./run.sh --source file --file /path/clip.wav # audio file နဲ့ စမ်း
./run.sh --list-devices
./run.sh --source mic --no-asr               # model မတင် measurement
```

CLI flags အဓိကတွေ — `--source {auto,blackhole,mic,file}`, `--file`, `--device`, `--threshold` (0.003), `--noise-factor` (1.5), `--silence-ms` (350), `--overlap-ms` (400), `--chunk-max` (4.0), `--min-seconds` (0.5), `--model` (ASR), `--language` (English), `--vox-cli`, `--vox-model`, `--no-window`, `--font` (Myanmar Sans Pro), `--web`, `--web-host` (0.0.0.0), `--web-port` (8765), `--tts-speed` (1.25, clamp 0.5–2.0), `--debug`, `--english-only`, `--no-asr`။
**`--web-engine` မရှိတော့ဘူး** (saga/howard ရွေးစရာ မရှိ၊ Howard ပဲ)။

## ၆။ Models / paths (parent folder `Realtime Translation/` မှာ သိမ်းထား)

**Model သွင်းနည်း အသေးစိတ် (fresh machine / အခြား AI agent အတွက်) — `MODELS.md` ကို ကြည့်ပါ။** Repo ထဲမှာ model မပါဘူး။

| Model | Path | Env override |
|---|---|---|
| ASR Qwen3-ASR-0.6B-8bit (MLX, HF cache) | `../.cache/huggingface` (`HF_HOME` in run.sh) | `--model` |
| Translation VoxNexus-MT-0.6B Q4_0 GGUF | `../.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` | `VOXNEXUS_MODEL` / `--vox-model` |
| VoxNexus CLI | `../third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` | `VOXNEXUS_CLI` / `--vox-cli` |
| Howard 0.6B MLX (`aungzaythant/Howard-0.6B`) | `../.cache/models/mlx` | `HOWARD_MODEL` |
| Howard reference voice wav | `../.cache/models/assets/voice-reference.wav` | `HOWARD_REF_WAV` |
| Compiled subtitle helper | `.cache/bin/SubtitleWindow` (auto) | — |

## ၇။ Web audio stream အသေးစိတ်

- `--web` → `http://<Mac-LAN-IP>:8765/` — page ဖွင့်တာနဲ့ အသံ auto-play စမ်းတယ် (ခလုတ် မရှိ; browser autoplay policy တားရင် အောက်မှာ hint ပြ + screen ကို တစ်ချက်တို့ → စ); stream ပြတ်ရင် 1.5s တစ်ခါ auto-reconnect; ညာဘက်အပေါ်ထောင့်မှာ **↻ Restart connection** button (`restartConnection()` → `start(true)`, AbortController + generation counter နဲ့ ဟောင်းတဲ့ stream/ctx ကို ပိတ်); session ရပ်ရင် `hub.close()` + `server.shutdown()` + `server.server_close()` ကြောင့် `/pcm` connection တွေ ချက်ချင်း ပိတ်ပြီး browser က အသစ်ပြန်ချိတ်တယ်; `wakeLock` (သို့) hidden looping `<video>` နဲ့ client device screen မပိတ်အောင် ထိန်း; `visibilitychange` ရင် wake lock/subtitle/ctx resume; spoken subtitle က screen အလယ် (x,y center flex, 34px), controls က အောက်ခြေ fixed။ Mac ဘက်မှာ session run နေစဉ် `caffeinate -ims` (screen ပိတ်လည်း pipeline/stream ဆက် run)။
- `/pcm`: raw `s16le` 24 kHz mono PCM။ Browser က `fetch('/pcm')` + `ReadableStream` + `AudioContext.createBufferSource` (30 ms lead, odd-byte carry) နဲ့ ချက်ချင်းဖောက်တယ်။ `speed != 1.0` ဆိုရင် server ဘက်က ffmpeg `atempo` ဖြတ်ပြီး PCM ပြန်ထုတ်တယ်။
- `/stream`: MP3 fallback (ffmpeg `-f mp3 -write_xing 0 -id3v2_version 0`, optional `atempo`)။
- Subscribe လုပ်တာနဲ့ 0.3 s silence (14400 bytes) ကို queue ထဲ ထည့်တယ်။ `StreamHub` subscriber queue maxsize 20 (ပြည့်ရင် chunk လွှတ်)။
- `StreamTTSWorker`: queue maxsize 3, `warm()` ကို ASR ပြီးနောက် ခေါ် (model load ကို ASR နဲ့ တစ်ပြိုင်တည်း မလုပ်ရ — "Tokenizer not loaded" error ဖြစ်ဖူးတယ်); စာကြောင်းတစ်ခုချင်း `speaker.synthesize_stream(text)` ကနေ chunk တွေ `hub.publish()`။
- Latency (သင် အတည်ပြုထားတဲ့ အတိုင်း): Howard streaming first chunk ~0.4s + ASR/translate → **စုစုပေါင်း TTS နောက်ကျမှု ~1.5s** လောက်။ Subtitle ပြချိန်ကို ဘယ်တော့မှ မနှောင့်နှေးစေရ။
- Mac ပေါ်က browser နဲ့ဖွင့်ရင် BlackHole ပြန်ဖမ်းမိနိုင်တယ် — LAN device က ပိုကောင်း။
- `QuietHTTPServer.handle_error` က connection reset/broken pipe/OSError ကို ငြိမ်ငြိမ်မျိုတယ်။

## ၈။ Tests

```bash
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_<fresh>
```

- လက်ရှိ: **59 passed**။ `test_web.py` က real HTTP server (port 0) နဲ့ `/pcm`, `/stream` bytes စစ်တယ်; `/saga`, `/text`, `/classic` တို့ 404 ဖြစ်ကြောင်းလည်း စစ်တယ်။ `test_tts.py` က Howard `_trim`, `TTSWorker`, `local_output_device` စစ်တယ် (sounddevice mock)။ `test_gui.py` က Session line parsing, `--gui` flag, `build_ui()` construct, file upload မပါကြောင်း, mic dropdown/`parse_mic_choice`/`input_devices`, `output_devices`/`parse_speaker_choice`/`merge_choices`, `FanoutTTS` စစ်တယ်။ `test_translator.py` က `warm_burmese` (အဆုံး `သည်။`/`သည်` → `ပါတယ်`, space variant, အလယ်က `သည်` မထိ, `သည်း`/`သည့်` no-op) စစ်တယ်; `test_pipeline.py` က `run()` က warm လုပ်ပြီးမှ emit/window/TTS ပို့တာ စစ်တယ်။

## ၉။ ဆုံးဖြတ်ထားပြီး ပြန်မလုပ်ရတော့တာတွေ (Do NOT re-add)

1. **Local-device TTS / CDP pause-and-speak loop** — ဖျက်ထားပြီး။ User က local speaker/AirPods routing နဲ့ Chrome pause loop ကို လုံးဝ မလိုချင်ဘူး။ အသံက browser stream ပဲ။
2. **Browser-side TTS (SagaPyaw, `--web-engine saga`, `/saga`, `/text`, `/classic`)** — ဖျက်ထားပြီး။ Browser ထဲ model မတင်ရ။ `third_party/SagaPyaw` မရှိတော့ဘူး။
3. **shoon (nara-mini-v1 ONNX) server-side TTS** — စမ်းကြည့်ပြီးမှ ဖျက်လိုက်တယ်။ **အကြောင်းရင်း: shoon က English + မြန်မာ ရောစပ်ထားတဲ့ စာသားကို မဖတ်နိုင်လို့**။ User က **Howard 0.6B (`aungzaythant/Howard-0.6B`) ကိုပဲ TTS အတွက် သုံးမယ်**။ `.cache/shoon`, `shoon.py`, `tools/shoon_tts.mjs`, `vendor/shoon/` အားလုံး ဖျက်ပြီး။
4. **Whisper** — မသုံးဘူး; ASR က Qwen3-ASR-0.6B MLX ပဲ။
5. **Default TTS ON** — မဖြစ်ရ။ default က စာသားပဲ; အသံက `--web` နဲ့ opt-in။
6. **Subtitle ပြချိန် နောက်ကျစေတဲ့ ပြင်ဆင်မှု** — မလုပ်ရ။ "မြန်မာစာကို ပြတာက ဒီအတိုင်းထား" (user)။
7. **ymdub movie-recap code** — parent repo ကနေ ဖျက်ပြီး။ ပြန်မထည့်ရ။

## ၁၀။ Caveats / Known limitations

- Howard model load: cold ~30s, warm ~5s; `warm()` ကို ပထမ ASR ပြီးမှ ခေါ်တာမို့ app စဖွင့်ပြီး ပထမ sentence မှာ load ကြာနိုင်တယ်။
- `StreamTTSWorker` queue (3) ပြည့်ရင် အသစ်လာတဲ့ စာကြောင်းကို လျှောက်ပစ်တယ် (silent)။ User က ဒါကို မတိုင်ပင်ရသေးဘူး — ပြင်မယ်ဆိုရင် user ကို အရင်မေးပါ။
- TTS latency ~1.5s က user လက်ခံထားတဲ့ အတိုင်း; ပိုမြန်ချင်ရင် `--tts-speed` ဒါမှမဟုတ် `streaming_interval` (0.25) ကို tune လုပ်နိုင်တယ် (0.15 က chunk သေးလွန်း၊ 0.45 က နောက်ကျ).
- `SubtitleWindow.swift` ပြင်ရင် `.cache/bin/SubtitleWindow` ကို mtime နဲ့ ပြန် compile လုပ်တယ် (`ui.ensure_binary`).
- Test run ပြီးရင် `.pytest_tmp_*` folder ကို ဖျက်ပေးပါ (gitignore ပါပြီး)။
- Project memory log: `../.workbuddy-ai/memory/2026-12-17.md` (အသေးစိတ် history အားလုံး)။

## ၁၁။ နောက်ဆက်လုပ်လို့ရတဲ့ အလုပ်များ (optional)

- Howard နဲ့ English+မြန်မာ ရောစာသား အရည်အသွေး စမ်းသပ်ခြင်း။
- TTS queue full ဖြစ်ရင် policy ရွေးချယ်ခြင်း (drop oldest vs drop newest vs log)။
- Latency/streaming tuning; LAN device ကနေ ပြန်စမ်းသပ်ခြင်း။
- Git remote ချိတ်ပြီး push (user ခွင့်ပြုချက်နဲ့ပဲ)။
