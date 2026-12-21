# Myanmar Live Translator — English ⇄ Burmese real-time speech translation

A local, real-time speech translation app for macOS (Apple Silicon) with a
Gradio web GUI and a CLI. It translates **English → Burmese** and
**Burmese → English** live, shows subtitles, and speaks the translation
through your speakers, a virtual microphone, or a LAN browser stream.

> Burmese guide: [README.md](README.md) · GUI usage (Burmese):
> [GUI_GUIDE.md](GUI_GUIDE.md) · Models & licenses: [MODELS_USAGE.md](MODELS_USAGE.md) ·
> Model install runbook: [MODELS.md](MODELS.md)

> **Project status:** personal **open-source (MIT)** project, shared as-is;
> support and fixes are best-effort. The GitHub repository is **public** —
> clone/fork freely; issues and pull requests are welcome.

![Myanmar Live Translator — Web GUI](docs/screenshot.png)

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
- **260 tests** (`pytest`) covering VAD, dedup, translator, UI, TTS,
  pipeline, web stream, GUI wiring, MY→EN pipeline, models, metrics, launcher.

## Requirements

- macOS 13.5+ on Apple Silicon (arm64), 16 GB RAM recommended
- ~6 GB free disk for models; Python 3.11+; `ffmpeg`; Xcode CLT (`swiftc`)
- [BlackHole](https://existential.audio/blackhole/) 2ch (and 16ch for
  simultaneous system-audio input + virtual mic output)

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
