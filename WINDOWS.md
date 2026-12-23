# WINDOWS.md — Myanmar Live Translator on Windows (port)

This is a **Windows port** of
[kowinhtike/myanmar-live-translator](https://github.com/kowinhtike/myanmar-live-translator)
(MIT, macOS Apple Silicon only upstream). It is a feasibility / working-port
attempt, not a finished release. Windows port maintained at
Mireska0501/myanmar-live-translator; upstream issues/PRs belong to the
original repo.

Tested in a Linux sandbox (see §7 for what was actually proven there and
what still needs a real Windows PC).

## 1. What changed vs upstream

| macOS-only piece | Windows replacement |
|---|---|
| Qwen3-ASR-0.6B MLX (EN ASR) | **Whisper tiny** (openai-whisper, PyTorch CPU, ~72 MB download on first use, incl. tokenizer) — same `transcribe(pcm)` interface, `make_transcriber()` picks it off macOS |
| Raj-0.6B MLX (MY ASR) | Not ported — `load()` raises a clear error; use freococo (default) or Nara SAR (`MY_ASR=nara_sar`) |
| Howard-0.6B MLX (MY TTS) / Kokoro-82M MLX (EN TTS) | **Nara Mini v1** (ONNX CPU, voice `shoon`, MY + EN) — the default TTS off macOS; MLX loads raise a clear error |
| BlackHole virtual audio | **VB-Cable** (or Stereo Mix) — `--source loopback` finds `CABLE Output (VB-Audio Virtual Cable)` first, then Stereo Mix |
| Swift subtitle / PTT windows (`tools/*.swift`, compiled with `swiftc`) | **Tkinter** overlay (`ui.py`, `_TkSubtitleWindow` / `_TkPTTOverlay`) — same public names, same `lock_busy` semantics, draggable, position saved to `.cache/` |
| `start.sh` / `run.sh` (zsh) | **`start.bat`** / **`start.ps1`** (same flags: no args → GUI, args → CLI, `--setup`, `--help`) |
| `select.select` on the VoxNexus subprocess pipe (`translator.py`) | Reader thread + queue — `select` only works on sockets on Windows |
| GUI defaults | EN ASR `whisper`, TTS `nara` off macOS (Mac keeps `qwen3` / `howard` / `kokoro`). Mac-only models stay visible in the dropdowns with a `(macOS only)` label and fail at load with a clear message if picked. |

Not changed: the pipeline logic (ASR → translation → TTS), the Burmese/English
models that already run on CPU (freococo, Nara SAR, MyanmarTranslator,
MyTranslation, VoxNexus GGUF), the Gradio GUI, Ollama Robots mode.

## 2. Setup on Jeff's PC (Windows 11)

### 2.1 Prerequisites (install once)

- **Python 3.11 or 3.12** from python.org — tick **"Add python.exe to PATH"**.
- **Git for Windows** (`git --version`).
- **ffmpeg**: `winget install Gyan.FFmpeg` (needed for `/pcm`, `/stream` and file sources), then reopen the terminal.
- **Visual Studio Build Tools 2022** — workload **"Desktop development with C++"**
  (needed to build the VoxNexus C++ engine with CMake/MSVC). Check: `cmake --version`.
- **VB-Cable** (free): https://vb-audio.com/Cable/ — install, **reboot**.
- Optional: **Ollama** (https://ollama.com) + `ollama pull bonsai-2:4b` — only for My Robots mode.

### 2.2 Workspace layout

The code finds models/venv relative to the repo's parent, so keep this exact
shape (pick any drive/folder, e.g. `C:\Users\yeykh\translator`):

```
C:\Users\yeykh\translator\                  <- workspace
├── .venv\                                  <- created by start.bat --setup
├── .cache\
│   ├── huggingface\                        <- HF cache (HF_HOME)
│   └── models\                             <- model weights (see §2.4)
├── third_party\
│   └── voxnexus-mt.cpp\                    <- VoxNexus engine source + build (§2.5)
└── myanmar-live-translator\                <- THIS repo (the ported tree)
    ├── start.bat / start.ps1
    └── src\myanmar_live_translator\...
```

Copy the ported repo folder to
`C:\Users\yeykh\translator\myanmar-live-translator\` (the folder name does
not matter to the code; the parent folder is what matters).

### 2.3 Python packages

```bat
cd C:\Users\yeykh\translator\myanmar-live-translator
start.bat --setup
```

That creates `..\.venv` and runs `pip install -e .[windows]`
(torch CPU, openai-whisper, onnxruntime, sentencepiece, transformers,
misaki, num2words, spacy, phonemizer-fork, espeakng-loader,
gradio). First run takes several minutes. `spacy`'s `en_core_web_sm` model
is a separate download if Nara TTS needs it:
`..\.venv\Scripts\python.exe -m spacy download en_core_web_sm`.

> `pyidaungsu` (Burmese word segmentation) is intentionally NOT installed
> on Windows: it pulls in `fasttext`, which has no prebuilt wheel for
> Python 3.12 on Windows and fails to build from source with MSVC. The
> code handles its absence — Burmese ASR text is shown with syllables
> joined (readable, just not split into words).

### 2.4 Model weights (download only what you need)

From a terminal in the workspace, with the venv active
(`..\.venv\Scripts\activate`) or using `..\.venv\Scripts\hf.exe`:

```bat
set WORKSPACE=C:\Users\yeykh\translator
mkdir %WORKSPACE%\.cache\models

:: MY->EN ASR, default, ~95 MB -- download FIRST, proves the MY path
..\.venv\Scripts\hf.exe download freococo/myanmar_asr --local-dir %WORKSPACE%\.cache\models\myanmar-asr-freococo

:: MY->EN translator, ~424 MB
..\.venv\Scripts\hf.exe download freococo/MyanmarTranslator-210M-Pro --local-dir %WORKSPACE%\.cache\models\myanmar-translator-210m

:: EN->MY translator (VoxNexus GGUF), ~346 MB -- GATED: accept the license first at
:: https://huggingface.co/voxnexusai/VoxNexus-MT-0.6B-GGUF , then: hf auth login
..\.venv\Scripts\hf.exe download voxnexusai/VoxNexus-MT-0.6B-GGUF VoxNexus-MT-0.6B-Q4_0.gguf --local-dir %WORKSPACE%\.cache\models

:: Nara Mini v1 TTS (voice shoon, MY + EN), ~190 MB -- default TTS on Windows
..\.venv\Scripts\hf.exe download YeeNyunn/nara-mini-v1 README.md LICENSE NOTICE config.json inference_config.json requirements.txt synthesize.py "frontend/*" "onnx/shoon/*" --local-dir %WORKSPACE%\.cache\models\nara-mini-v1

:: Optional: Nara SAR ASR (MY + EN, ONNX CPU), ~450 MB
..\.venv\Scripts\hf.exe download YeeNyunn/nara-sar --include "onnx/acoustic.onnx" --include "language.lm" --include "sar.json" --include "tokenizer.model" --include "sar_decoder.py" --include "sar_syllables.py" --include "sar_acoustic.py" --include "transcribe.py" --include "config.json" --local-dir %WORKSPACE%\.cache\models\nara-sar

:: Optional: MyTranslation-300M-Base (EN<->MY, Customize Models), ~600 MB
..\.venv\Scripts\hf.exe download freococo/MyTranslation_300M_Base config.json configuration_mytranslation.py generation_config.json model.safetensors modeling_mytranslation.py special_tokens_map.json tokenizer.model tokenizer_config.json --local-dir %WORKSPACE%\.cache\models\mytranslation-300m
```

Do NOT download the MLX models (Qwen3-ASR, Raj, Howard, Kokoro) — they
cannot run on Windows. Whisper tiny (~72 MB) downloads itself on first use
into `%USERPROFILE%\.cache\whisper`.

### 2.5 VoxNexus engine build (MSVC, once)

```bat
cd C:\Users\yeykh\translator
git clone --depth 1 https://github.com/VoxNexusAI/voxnexus-mt.cpp third_party\voxnexus-mt.cpp
cmake -S third_party\voxnexus-mt.cpp -B third_party\voxnexus-mt.cpp\build -DCMAKE_BUILD_TYPE=Release
cmake --build third_party\voxnexus-mt.cpp\build --config Release --target voxnexus-mt-cli
dir third_party\voxnexus-mt.cpp\build\bin\Release\voxnexus-mt-cli.exe
```

The port's `cli_path()` finds `build\bin\Release\voxnexus-mt-cli.exe`
(and falls back to `build\bin\voxnexus-mt-cli.exe`). If the build fails,
the error names the missing tool — install it and re-run the build only.

## 3. Sound setup (VB-Cable)

1. Install VB-Cable, reboot.
2. **To translate a YouTube / video call you are listening to:**
   Windows Settings → System → Sound → Output → set **Default** to
   **CABLE Input (VB-Audio Virtual Cable)**. App audio now flows into the
   cable; the translator captures it from **CABLE Output**.
   (Your real speakers go silent while the cable is default — switch the
   default back to your speakers when you are done, or use a second cable.)
3. **To speak into another app (virtual mic):** install a second cable
   (VB-Cable A+B) or use the GUI's **Virtual mic** output; set the other
   app's microphone to the second cable's input.
4. **Stereo Mix alternative:** enable it in Sound → Recording → right-click
   → Show Disabled Devices → enable **Stereo Mix**; the translator finds it
   if no cable is present.

Verify Windows sees the devices first:

```bat
start.bat --list-devices
```

You should see `CABLE Output (VB-Audio Virtual Cable)` as an input and
`CABLE Input (VB-Audio Virtual Cable)` as an output.

## 4. Run it

```bat
:: GUI (http://127.0.0.1:7860)
start.bat

:: CLI: Myanmar mic -> English (default MY ASR freococo, Nara TTS)
start.bat --direction my2en

:: CLI: English system audio (VB-Cable) -> Burmese subtitles + TTS
start.bat --direction en2my --source loopback

:: CLI: mic only, no TTS (text subtitles)
start.bat --direction en2my --source mic
```

First EN→MY run downloads Whisper tiny (~72 MB) and loads it on CPU
(~10–30 s on a Surface-class i7; the sandbox transcribed 33.6 s of English
in ~8 s of decode after load).

## 5. What works / what doesn't (Windows)

Works (proven in the Linux sandbox, §7 — Windows behaviour is the same
code path except where noted):
- Whisper tiny EN ASR on CPU; freococo MY ASR on CPU (real Burmese decoded).
- Nara TTS / Nara SAR paths (ONNX CPU) — code paths tested, weights not
  downloaded in the sandbox.
- VoxNexus translator via the reader-thread (tested with a fake CLI).
- Gradio GUI import + full test suite (338 passed, see §7).
- Tkinter subtitle + PTT overlay (tested under Xvfb in the sandbox;
  on Windows it uses the real display).

Needs Jeff's PC to verify (cannot be tested in the sandbox):
- VB-Cable / Stereo Mix capture and the virtual-mic output (real devices).
- `start.bat` / `start.ps1` themselves (batch/PowerShell only run on Windows).
- The MSVC build of `voxnexus-mt-cli.exe` (`cmake` + VS Build Tools).
- Real end-to-end run: VB-Cable audio → Whisper → VoxNexus → Nara TTS.
- The avatar viewer (`avatar/`) — needs `npm install && npm run build`;
  not part of this port test.

Known limits (by design, not bugs):
- MLX models (Qwen3-ASR, Raj, Howard, Kokoro) are macOS-only. They stay in
  the GUI with a `(macOS only)` label; picking one fails at load with a
  clear error telling you the Windows alternative.
- Whisper tiny is less accurate than Qwen3-ASR-0.6B and chunk-based; if it
  is too slow/inaccurate, `base` is the next step up (not `small` on CPU).
- `local_output_device()` never picks a virtual cable as the local speaker.

## 6. Files changed in this port (all local, uncommitted)

- **NEW** `src/myanmar_live_translator/platform_support.py` — platform
  flags + defaults (`default_en_asr_id`, `default_tts_for_target`,
  audio help text).
- **NEW** `tests/test_windows_port.py` — 16 tests for the port.
- `src/.../asr.py` — `WhisperTranscriber` + `make_transcriber()` factory.
- `src/.../translator.py` — reader thread + queue replaces `select.select`.
- `src/.../capture.py` — Windows `find_system_audio_input()` (VB-Cable /
  Stereo Mix / loopback).
- `src/.../my_asr.py`, `tts.py`, `kokoro.py` — MLX loads fail with a clear
  error when MLX cannot be imported off macOS (import-first, so tests can
  still inject fakes).
- `src/.../tts.py` — `local_output_device()` skips virtual-cable sinks.
- `src/.../cli.py`, `gui.py` — platform-aware defaults, `--source loopback`,
  Nara TTS off macOS, `(macOS only)` labels, `BOTH_EN_ASR` allows `whisper`.
- `src/.../ui.py` — Tkinter subtitle + PTT overlay (Swift kept for macOS).
- `tests/test_ui.py` — Swift-backend tests now target `_Swift*` classes
  directly; `tests/test_gui.py`, `tests/test_robots.py` — default
  assertions made platform-aware (Mac behaviour unchanged).
- `pyproject.toml` — `[windows]` extra.
- **NEW** `start.bat`, `start.ps1`, `WINDOWS.md` (this file).

## 7. Sandbox evidence (Linux, Dec 23, 2026)

Venv `~/.mlt-port-venv` (Python 3.12): numpy, pytest, sounddevice
(libportaudio2 via apt), onnxruntime, sentencepiece, pyidaungsu, gradio,
torch 2.16.0+cpu, openai-whisper, transformers 5.27.1.

- All imports OK (`numpy, pytest, sounddevice, onnxruntime, sentencepiece,
  torch, whisper, gradio`); `torch 2.16.0+cpu`, `gradio 6.34.0`.
- `python -m myanmar_live_translator --help` works; `--source` now offers
  `auto, blackhole, loopback, mic, file`.
- Full suite: **338 passed, 5 skipped, 1 failed** (`xvfb-run pytest
  tests/ -q`). Pristine upstream code in the same venv: 323 passed, 2
  failed. The 1 remaining failure is also a pristine failure:
  `test_launcher_passes_cli_flags_through` — `start.sh --list-devices`
  returns empty output because the sandbox has **zero audio devices**;
  on a PC with real devices it prints the list.
- **freococo**: loaded in 5.6 s; zero-audio decode `''` in 0.70 s; the
  model repo's own `example.mp3` (3.1 s Burmese) decoded in 0.18 s to
  `စစ် ကောင် စီ အ တွက် လေ ယာဉ် ဆီ ရောင်း ချ ဖြန့် ဖြူး ပေး နေ တဲ့ လူ`
  (syllable-spaced raw decode; `format_text` re-groups it into words).
  Weights: `freococo/myanmar_asr` `model.safetensors` 90.6 MB (curl;
  `hf download` timed out once on the sandbox's slow egress).
- **Whisper tiny**: `make_transcriber(language="English")` →
  `WhisperTranscriber`; 33.6 s of English Harvard sentences transcribed
  correctly in 29.1 s total (incl. ~14 s first-time model download of
  72.1 MB + load; decode itself ~8 s, ~4× realtime on a 1.5-CPU sandbox).
- Tk overlay tests pass under `xvfb-run` (subtitle show, PTT press/release,
  busy-lock).
- Translator reader-thread tests pass (echo lines + timeout with a fake CLI).
- Sandbox quirk (not a port bug): the sandbox `NO_PROXY` contains bracketed
  IPv6 (`[::1]`) which newer `httpx` chokes on at `import gradio` time;
  tests were run with `NO_PROXY=localhost,127.0.0.1`. No such variable
  exists on a normal Windows PC.
