# Myanmar Live Translator — English ⇄ Burmese real-time speech translation

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/myanmar-live-translator.svg)](https://pypi.org/project/myanmar-live-translator/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests: 325 passed](https://img.shields.io/badge/tests-325%20passed-brightgreen.svg)](#tests)
[![Platform: macOS Apple Silicon](https://img.shields.io/badge/platform-macOS%20Apple%20Silicon-black.svg)](#requirements)
[![GUI: Gradio](https://img.shields.io/badge/GUI-Gradio-orange.svg)](http://127.0.0.1:7860)

**Speak English → hear Burmese. Speak Burmese → hear English.** A local,
real-time speech translation app for macOS (Apple Silicon) with a Gradio web
GUI and a CLI — live subtitles, spoken translation through your speakers, a
virtual microphone or a LAN browser stream — plus **🤖 My Robots**, a Burmese
voice-chat mode with a local **Ollama** LLM and a **🎭 3D VRM avatar** that
answers with audio-driven lip-sync, emotions and poke reactions.

![Myanmar Live Translator — 3D avatar demo](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/demo.gif)

*Demo: idle → thinking → speaking with the Burmese caption bar → poke reaction → the **Unitree G1** humanoid-robot VRM.*

| 🎭 Avatar + Burmese caption bar | 👆 Poke reaction (LLM in-character reply) |
|:---:|:---:|
| ![Avatar speaking with caption](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/avatar-caption.png) | ![Poke reaction bubble](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/avatar-poke.png) |
| 🤖 **Any VRM — e.g. the Unitree G1 robot** | 👄 **Audio-driven lip-sync** |
| ![Unitree G1 robot avatar](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/unitree-g1.png) | ![Lip-sync frames](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/lipsync.gif) |

> Burmese guide: [README.md](README.md) · GUI usage (Burmese):
> [GUI_GUIDE.md](GUI_GUIDE.md) · Models & licenses: [MODELS_USAGE.md](MODELS_USAGE.md) ·
> Model install runbook: [MODELS.md](MODELS.md)

> **Project status:** personal **open-source (MIT)** project, shared as-is;
> support and fixes are best-effort. The GitHub repository is **public** —
> clone/fork freely; issues and pull requests are welcome.

### Web GUI

![Myanmar Live Translator — Web GUI](https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/screenshot.png)

## Why it's different

- **Fully local & private** — speech recognition, translation and TTS run on
  your Mac; no account, no cloud upload. Models download once, then it works
  offline.
- **Both directions** — English ⇄ Burmese live, plus a parallel **Both
  Customize** mode (EN→MY and MY→EN at the same time on one Mac).
- **Pluggable models** — 3 Burmese ASR options (freococo / Raj / Nara SAR),
  3 translators (VoxNexus-MT / MyanmarTranslator / MyTranslation-300M) and
  3 TTS voices (Nara Mini v1 / Howard / Kokoro) — pick in the GUI.
- **🤖 My Robots** — talk to a local Ollama LLM in Burmese with Push-to-talk
  or Write-to-talk, a custom System prompt + 🎭 Role-play, and conversation
  memory.
- **🎭 3D Avatar** — works with any `.vrm` model (anime characters, the
  **Unitree G1** humanoid robot…): lip-sync from the TTS audio, emotions,
  procedural gestures, camera controls, and poke reactions with LLM replies.
- **One command** — `./start.sh` (or `live`) opens the GUI; 325 automated
  tests keep the pipeline honest.

## Use cases

- **Language learners** — speak Burmese and get English text + voice
  instantly (speaking / pronunciation practice); watch English YouTube,
  podcasts and movies with Burmese subtitles + Burmese voice (listening);
  **Both Customize** for two-way conversation practice (one side speaks
  English, you reply in Burmese); **Write-to-talk** to type a phrase and
  see/hear its translation without using the mic.
- **Video / content creators** — turn a Burmese voice-over into English voice
  + text for an international audience (BlackHole virtual mic → OBS); go live
  on TikTok / YouTube / OmeTV and speak Burmese while foreign viewers hear
  English; dub English videos or lectures with a Burmese voice; type instead
  of speaking at night (Write-to-talk).
- **Talking to the world** — in Zoom / Google Meet / Discord calls, speak
  Burmese through the virtual mic and the other side hears English; OmeTV /
  video chat / client calls / interview practice; freelancers and online
  sellers; a travel interpreter.
- **Education, family and children** — teachers explain in Burmese and output
  English text + voice; bilingual family / diaspora conversations; **children**
  can watch international videos (songs, cartoons, educational channels,
  English storybooks) with Burmese subtitles + Burmese voice via EN→MY, even
  before they know English; early readers can follow the floating subtitle
  window; no account, no cloud — the child's voice and viewing stay on the
  device.
- **Accessibility / daily life** — live subtitles for the hard of hearing
  (floating window); Write-to-talk lets people who have difficulty speaking
  (or prefer not to use their voice) type and have the app speak for them;
  Burmese speakers who don't know English can speak Burmese and get English.
- **Work / information** — follow English lectures, webinars and meetings
  with Burmese subtitles; listen to Burmese news / YouTube in English
  (MY→EN); interview notes (with consent).
- **Talking to a local AI in Burmese (🤖 My Robots)** — hold push-to-talk (or
  type in Write-to-talk) and speak Burmese to an Ollama model (e.g.
  `bonsai-2:4b`, no think mode); the robot's English answer is translated to
  Burmese and spoken aloud — a Burmese voice assistant / practice partner
  that runs on your own machine.
- **Privacy / offline** — audio and text never leave the machine → safe for
  work, medical or legal conversations; runs without internet once models
  are downloaded; LAN stream (`:8765`) to a phone or other device.

## Features

- **EN → MY**: system audio (BlackHole) or mic → Qwen3-ASR-0.6B (MLX) →
  VoxNexus-MT-0.6B (GGUF) → subtitles (terminal + floating AppKit window) →
  Howard-0.6B TTS (MLX) → LAN stream / speakers / virtual mic.
- **MY → EN**: mic or system audio → ASR (**freococo/myanmar_asr** CPU
  default, **Raj-0.6B** MLX streaming, or **Nara SAR** ONNX CPU Burmese +
  English) → translator (VoxNexus-MT-0.6B / MyanmarTranslator-210M-Pro /
  MyTranslation-300M-Base) → English subtitles → Kokoro-82M / Howard / Nara
  Mini v1 TTS → LAN stream / speakers / BlackHole virtual mic.
- **Customize Models**: pick input language (30) + output language (33) and
  language-aware ASR / translator / TTS; selections saved automatically.
- **Both Customize**: run EN→MY and MY→EN in parallel on one Mac (two text
  box pairs, two floating subtitle windows, per-leg `[en2my]`/`[my2en]`
  history tags).
- **🤖 My Robots**: Burmese ASR → MY→EN translator → **Ollama LLM** (URL +
  model configurable, `think=false`; the two translators can be the same or
  different model types) → EN→MY translator → Burmese TTS. Talk via
  Push-to-talk and/or Write-to-talk only — the mic is closed while the robot
  answers (no echo); in the Write window `✓ ဘာသာပြန်` OFF sends the typed text
  as-is straight to the LLM. **System prompt + 🎭 Role-play** text fields let
  you define the robot's character/scenario (pre-written, auto-saved, combined
  and sent to the LLM on every Start; edits apply from the next turn). While
  the robot is busy, new input is ignored (v1). Three boxes show မြန်မာ input /
  Robot English / Robot မြန်မာ; settings saved automatically. The floating
  subtitle window is always off in robot mode (its checkbox is hidden) — the
  robot boxes and avatar bubbles show the text instead.
- **🎭 3D Avatar viewer (My Robots)**: while a My Robots session is running,
  open `http://127.0.0.1:8765/avatar/` to see a VRM avatar whose lips visibly
  move with the robot's TTS audio (mouth opening follows the loudness and the
  blend shapes change with the vowel colour — `aa` + `ih/ee/oh/ou`; the
  viewer reads `/pcm?rate=1`, the original TTS speed that the Mac speakers /
  virtual mic play), blinks, breathes and switches idle / listening /
  thinking / speaking poses (the reply text arriving switches it to
  `speaking`), with heard/reply text pushed over SSE (`/events`). **Subtitles are off by default** — open the ⚙️ Settings
  button (top-right) and turn on **💬 စာတန်း · Show subtitles** to show the
  AI reply in a subtitle-style caption bar at the bottom of the page (with
  the heard line as a small pill above it); the choice is saved in the
  browser (`localStorage`). Hand gestures are procedural (no `.vrma` clips):
  a ~2 s wave when the session starts, hand-to-chin while thinking, soft
  two-handed beats while speaking, and slow nods while listening. **No VRM
  model yet?** `.vrm` files are not bundled with the repo — open ⚙️ Settings
  (or the empty-state overlay) and use **📁 .vrm ဖိုင် ရွေးထည့်** to upload
  one from your computer; it is stored in `.cache/avatar/`, and the same
  panel lets you switch between installed models (per-browser choice) or
  delete one you no longer want with the 🗑 button (asks for confirmation). The
  GUI's My Robots section also has a **🎭 Avatar model** dropdown that saves
  the default for every viewer (`.cache/avatar_model.json`) plus a 🗑 delete
  button that requires ticking the confirm checkbox first. The viewer is a separate Vite app in `avatar/`
  (React + three.js + `@pixiv/three-vrm`, built to `avatar/dist`, auto-built
  by `run.sh` when npm is available) served by the same `:8765` server. Drop
  your own model into `<workspace>/.cache/avatar/default.vrm` (or any `.vrm`
  there; `?model=<name>` switches). Any VRM model works — anime-style
  characters as well as the **Unitree G1** humanoid-robot VRM (the model
  files themselves are not bundled with the repo). The viewer never plays the robot's audio
  itself (it only lip-syncs to `/pcm`); the only sound it can play is the
  short cached reaction clip when you poke the avatar (see below).
  **Camera**: left-drag orbits, right-drag pans, wheel zooms, double-click
  (or Settings → `⟲ ကြည့်ပုံ ပြန်ထားရန်`) resets the view — purely visual,
  it never affects the robot. **Interactive poke reactions**: hover over the
  avatar and the eyes + head follow your cursor; click (without dragging) on
  its **head / face / body** and it reacts — `surprised` / `happy` / `angry`
  expression + a small body accent + a short Burmese speech bubble. If
  reaction voice clips exist in `.cache/avatar/voice/` the matching clip is
  played right in the browser and the lips move with it (generate them
  locally with `PYTHONPATH=src python -m myanmar_live_translator.avatar_voice
  --tts nara`; without clips the reaction is text/expression only).
  **LLM poke reply**: about 2–5 s after the canned line, the same Ollama model
  My Robots uses (same URL, model, System prompt and 🎭 Role-play from
  `.cache/robots_models.json`) writes one short in-character English sentence
  (5–12 words); the server translates it to Burmese (with the session's
  EN→MY translator, or a standalone VoxNexus when no session is running),
  caches a Nara voice clip (`poke-<hash>.wav` in `.cache/avatar/voice/`) and
  the viewer swaps the bubble for an amber-tinted one, plays the clip with
  lip-sync and applies the reply's mood tag as the expression. Pokes are
  skipped while the robot is thinking; disable with `AVATAR_POKE_LLM=0`
  (no LLM) or `AVATAR_POKE_TTS=off` (no voice clip).
  **Emotion**: every LLM reply ends with a mood tag (e.g. `[mood:happy]`,
  one of neutral / happy / sad / angry / surprised / relaxed) that is stripped
  before translation, TTS and history and drives the avatar's facial
  expression plus small per-mood head / torso / arm posture changes (resets
  to neutral on a new turn). Hand motion is a future step.
- **☕ Donate link in the viewer**: the avatar page shows a **☕ လက်ဖက်ရည်တိုက်ရန်** button at the top-right (next to ⚙️) and a support link inside ⚙️ Settings; both open <https://donate-win.netlify.app/> in a new tab. Donations are optional — everything stays free.
- **Push-to-talk overlay** for MY→EN and Customize Models with a mic source
  (hold the top-right button to talk, release to translate immediately;
  opt-in via the Options checkbox, off by default; drag its top bar to move
  it, position remembered).
- **Write-to-talk window** for MY→EN and Customize Models with a mic source
  (a separate always-on-top text-field popup: type a line, press Enter to
  send it without capturing the mic; a `✓ ဘာသာပြန်` checkbox chooses
  translate-then-speak vs speak-the-typed-text-as-is, default on; can be
  combined with push-to-talk; drag bar + remembered position; opt-in, off by
  default).
- **Observability**: Diagnostics box (stage latencies, drop counters, queue
  depths, input RMS, process RSS) with optional advanced panel.
- **Runaway guards**: VAD no-voice discard, repetition-loop guard, bounded
  queues, 12 s monologue cap — RAM/CPU stay bounded on silence/noise.
- **One-command launcher**: `./start.sh` (GUI by default, CLI with flags),
  `--setup`, and `--install` for a short `live` command.
- **325 tests** (`pytest`) covering VAD, dedup, translator, UI, TTS,
  pipeline, web stream, GUI wiring, MY→EN pipeline, models, metrics, launcher,
  My Robots (Ollama client, robot chain, busy gating, role-play prompt) and
  the avatar state/routes (`test_avatar.py`).

## Requirements

- macOS 13.5+ on Apple Silicon (arm64), 16 GB RAM recommended
- ~6 GB free disk for models; Python 3.11+; `ffmpeg`; Xcode CLT (`swiftc`)
- [BlackHole](https://existential.audio/blackhole/) 2ch (and 16ch for
  simultaneous system-audio input + virtual mic output)
- Optional for **🤖 My Robots**: [Ollama](https://ollama.com) running on this
  Mac or on the LAN (`ollama pull bonsai-2:4b` — or any chat model you pick
  in the GUI)
- Optional for the **🎭 3D Avatar viewer**: Node.js 20+ / `npm` (used by
  `run.sh` to build `avatar/` into `avatar/dist`; not needed for anything else)
- Optional for the avatar: a `.vrm` model file in
  `<workspace>/.cache/avatar/` (e.g. `default.vrm`) — not shipped with the repo

## Quick start

```bash
# 1. Python environment (parent-level .venv) + packages
./start.sh --setup

# 2. Download model weights (see MODELS.md for the full runbook)
#    Qwen3-ASR-0.6B-8bit, Howard-0.6B, VoxNexus-MT-0.6B-GGUF + CLI build,
#    and optional MY→EN / Customize models

# 3. Run
./start.sh                      # Web GUI → http://127.0.0.1:7860/
./start.sh --direction my2en    # CLI: mic → English → virtual mic
./start.sh --install            # adds the `live` command to ~/.local/bin
```

> 📦 **PyPI:** `pip install myanmar-live-translator` (or `uv tool install myanmar-live-translator`) installs the Python core + CLI. Model weights, the `avatar/` viewer, the `run.sh` / `live` launchers and the floating subtitle window are **not** included — clone the repo and use `./start.sh` for the full app.

Model weights are **not** in this repository (`.cache/`, `third_party/`,
`.venv/` are git-ignored). See [MODELS.md](MODELS.md) for download commands
and [MODELS_USAGE.md](MODELS_USAGE.md) for what each model does, where it is
used (mode / pipeline stage / code file), and its license.

## Tests

```bash
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_check
rm -rf .pytest_tmp_check
```

## Security / privacy

- Everything runs locally on your Mac; audio and text are not sent to any
  cloud service. Only model downloads use the network (Hugging Face).
- **🤖 My Robots** sends the translated text to the Ollama URL you enter in
  the GUI (default `http://127.0.0.1:11434`, local). If you point it at a
  LAN/remote server, that server receives your conversation text.
- The Gradio UI listens on `127.0.0.1:7860` (local only).
- The optional LAN audio stream (`--web`, port 8765) has **no
  authentication** — enable it only on a trusted local network. See
  [SECURITY.md](SECURITY.md).

## License

Source code: [MIT](LICENSE). Model weights are not included and remain under
their own licenses — all current models are Apache-2.0 except
VoxNexus-MT-0.6B (VoxNexus Community License 1.0 + Gemma Terms of Use,
gated; do not redistribute weights). Full table: [MODELS_USAGE.md](MODELS_USAGE.md)
§6.

## Support

Built by **Win Htike**. This project took a lot of time to build. If you find
it useful, you can treat me to a cup of tea (လက်ဖက်ရည်) — the page collects
the usual Myanmar payment methods, so you can pay whatever you can:

> **Author & Maintainer:** Win Htike · Code written with AI assistance
> (WorkBuddy AI — mainly DeepSeek-V4.1-Flash-1214, ~80%, and Hy4 Flash) —
> idea, design decisions, testing and maintenance by Win Htike · built over
> 4 days.

👉 **https://donate-win.netlify.app/**

- Donations are **completely optional** — the app and all its features stay
  free under the [MIT License](LICENSE); nothing is locked behind a payment.
- The page may require a **VPN** to open from some networks.
- Not sure? Skip it — bug reports and feedback help just as much.

## Links — Win Htike

- **GitHub** — <https://github.com/kowinhtike>
- **TikTok** — <https://www.tiktok.com/@itbywinhtikeofficial>
- **YouTube** — <https://www.youtube.com/@itbywinhtikeofficial>
- **Facebook** — <https://www.facebook.com/share/19mqnRka3D/>
- **Telegram** — <https://t.me/winailab>

## Docs map

| File | Contents |
|---|---|
| [README.md](README.md) | Burmese user guide (full) |
| [GUI_GUIDE.md](GUI_GUIDE.md) | Burmese step-by-step Web GUI guide |
| [MODELS_USAGE.md](MODELS_USAGE.md) | Every AI model → where/how used, runtime, defaults, licenses |
| [MODELS.md](MODELS.md) | Model download/install runbook + env overrides |
| [PROJECT_STATE.md](PROJECT_STATE.md) | Architecture, file map, invariants, recent changes, agent handoff |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute, add models, run tests |
| [SECURITY.md](SECURITY.md) | Security notes and vulnerability reporting |
| [docs/RELEASE.md](docs/RELEASE.md) | PyPI packaging + release checklist |
