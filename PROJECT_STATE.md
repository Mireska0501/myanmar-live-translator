# PROJECT_STATE.md — live_subtitle current state

Snapshot for AI agents (last updated: 2026-12-19 00:55, Asia/Yangon).
Read this first. Deeper reference: `AGENTS.md` (full design + history, Burmese),
`MODELS.md` (model install runbook), `README.md` (Burmese user guide).

## 1. What this project is

`live_subtitle` is a macOS (Apple Silicon) **real-time speech translation** app
with a Gradio GUI and a CLI. Three directions:

| Direction | Flow |
|---|---|
| **EN → MY** (`en2my`, default) | system audio (BlackHole 2ch) or mic → `UtteranceChunker` → **Qwen3-ASR-0.6B (MLX)** → translator (default **VoxNexus-MT-0.6B GGUF** via persistent CLI) → Burmese subtitles (terminal + always-on-top AppKit window) → optional TTS (**Howard 0.6B MLX**) streamed to LAN browser (`/pcm`, `/stream`) and/or local speakers / virtual mic. |
| **MY → EN** (`my2en`) | mic or system audio → `make_my_asr()` (**freococo/myanmar_asr** CPU default, or **Raj-0.6B MLX streaming** via `MY_ASR=raj` / GUI) → `run_my_to_en()` VAD pause+settle endpoint → **MyanmarTranslator-210M-Pro** (or VoxNexus) → English subtitles → **Kokoro-82M** TTS (or Howard/Nara) → LAN stream and/or local speakers / BlackHole virtual mic. |
| **Customize Models** (`custom`) | User picks input language, output language, ASR, translator, TTS; language-aware choices; settings saved on every change and restored on next visit. |

Default for CLI is text-only; audio is opt-in (`--web` / output modes). In the
GUI the default output mode is `stream` (browser audio), stored in
`.cache/output_settings.json`.

## 2. Repo layout and git state

Workspace root: `/Volumes/LEGION_SSD/PycharmProjects/Realtime Translation/`

```
.venv/                 Python 3.13 venv (gradio 6.33.1, torch, transformers, mlx, mlx_audio, mlx_qwen3_asr, onnxruntime ...)
.cache/                models, HF cache, saved GUI settings, compiled window binary (NOT in git)
third_party/           voxnexus-mt.cpp source/build (NOT in git)
.workbuddy-ai/memory/  agent work logs (daily md + MEMORY.md)
live_subtitle/         the project — its own standalone git repo (branch main)
```

`live_subtitle/` git: last commit `1b53338 Add Gradio GUI and harden live EN->MY pipeline`;
many uncommitted modifications/new files (all current work). **Do not commit,
push, release or upload anything unless the user explicitly asks.**

### Source files (`live_subtitle/src/live_subtitle/`)

| File | Role |
|---|---|
| `cli.py` | argparse + EN→MY main loop (`run`, `_handle_chunk`); `--direction {en2my,my2en}`; `--gui`; `--english-only`; `--virtual-device`; rejects same input/output device. |
| `gui.py` (2421 lines) | Gradio UI on `127.0.0.1:7860`: direction radio (`en2my`/`my2en`/`custom`), unified controls, audio output checkboxes (`stream`/`speakers`/`virtual`, order `AUDIO_MODE_ORDER`), device refresh, Start/Stop toggle, Customize Models accordion, `Session` thread + `gr.Timer(0.5)` polling, settings persistence (`CUSTOM_MODELS_PATH`, `OUTPUT_SETTINGS_PATH`). |
| `capture.py` | `SoundDeviceSource` (bounded queue maxsize 50, drop-oldest), `WavFileSource` (ffmpeg), `list_devices()`, `reload_devices()`, `virtual_output_devices()`, `find_virtual_output()`. |
| `vad.py` | `VoiceActivityDetector` (20 ms frames, threshold 0.003, adaptive noise floor, hangover 200 ms), `UtteranceChunker`, `pcm_rms`. |
| `asr.py` | `Transcriber` (Qwen3-ASR-0.6B-8bit MLX), `MockTranscriber`. |
| `translator.py` | `Translator` (persistent VoxNexus CLI subprocess, stdin/stdout protocol) + `warm_burmese()` final-particle fix. |
| `my_asr.py` | `RajStreamingASR` (mlx_qwen3_asr streaming, `chunk_size_sec=1.0`, `settle_sec=1.5`, `emit_while_speaking=True`, `finish_utterance()` restarts session), `make_my_asr(backend=None)` env `MY_ASR`. |
| `freococo_asr.py` | `FrecocoASR` (23.8M Conformer CTC, CPU, re-decode every 0.4 s, `settle_sec=0.0`, `emit_while_speaking=False`, `format_text()` via pyidaungsu). |
| `my_translator.py` | `MyanmarTranslator` (210M-Pro, MPS bf16, `translate(text, direction=...)`), `VoxNexusMyTranslator`, `make_my_translator()`. |
| `mytranslation.py` | `MyTranslationTranslator` (freococo/MyTranslation_300M_Base, MPS fp16, EN↔MY). |
| `my_pipeline.py` (647 lines) | `run_my_to_en()` + `StreamingSegmenter`, `split_sentences`, `SentenceBuffer`, `collapse_repetitions()`, `is_repetition_loop()`. Contains VAD pause+settle endpoint, **VAD no-voice discard**, repetition-loop guard, monologue cap (12 s), bounded `jobs` queue (8, drop-oldest), Stop drain. |
| `tts.py` | `HowardSpeaker`, `HowardFloatSpeaker`, `TTSWorker`, `LocalSpeakerSink` (persistent output stream, `MAX_BACKLOG_SEC=20`, `close(drain=...)`). |
| `kokoro.py` | `KokoroSpeaker` (Kokoro-82M 4bit MLX, `am_liam`, 24 kHz) + `KokoroStreamSpeaker` PCM adapter. |
| `nara.py` | `NaraSpeaker` (YeeNyunn/nara-mini-v1 ONNX CPU, voice `shoon`, 24 kHz; Burmese + English) and `NaraStreamSpeaker` (int16 PCM). |
| `ui.py` + `tools/SubtitleWindow.swift` | AppKit floating subtitle window; stdin `english\tburmese\tprimary`; `primary="my"` (EN→MY) vs `"en"` (MY→EN, English top). Auto-compiles to `.cache/bin/SubtitleWindow`. |
| `web.py` (586 lines) | `StreamHub` (subscriber queues maxsize 20), `StreamTTSWorker` (queue maxsize 3, drop-new), HTTP server (`/`, `/subtitle`, `/pcm` raw s16le 24 kHz, `/stream` MP3), `PAGE` JS player with `MAX_BACKLOG_SEC=4` backlog drop + auto-reconnect + `↻ Restart connection`. |
| `dedup.py` | overlap word de-duplication. |
| `run.sh` | wrapper: parent `.venv/bin/python`, `PYTHONPATH=src`, `HF_HOME=../.cache/huggingface`, `LANG=en_US.UTF-8`. |

Tests: `tests/test_{vad,dedup,translator,ui,tts,pipeline,web,gui,my_pipeline,new_models}.py`
(175 tests total). `MODELS.md`, `AGENTS.md`, `README.md`, `PROJECT_STATE.md` are docs.

### Saved settings / runtime state (parent `.cache/`)

- `.cache/custom_models.json` — **current:** `{"source":"my","target":"en","asr":"raj","translator":"myanmar","tts":"nara"}`
- `.cache/output_settings.json` — **current:** `{"modes":["stream"],"speaker_device":"auto","virtual_device":"2"}`
- `.cache/gui-history.json`, `.cache/huggingface/`, `.cache/models/`, `.cache/bin/`, `live_subtitle/.cache/bin/`.

## 3. Models and paths (weights live outside git)

| Purpose | Model | Path (relative to workspace root) |
|---|---|---|
| ASR (EN + 30 langs) | `mlx-community/Qwen3-ASR-0.6B-8bit` | `.cache/huggingface/` (`HF_HOME`) |
| TTS Burmese (EN→MY default) | `aungzaythant/Howard-0.6B` + `assets/voice-reference.wav` | `.cache/models/mlx/`, `.cache/models/assets/voice-reference.wav` |
| Translator (any of 33 langs) | `VoxNexus-MT-0.6B-Q4_0.gguf` (gated) | `.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` |
| VoxNexus engine CLI | `voxnexus-mt.cpp` | `third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` |
| MY→EN ASR (fast, default in `make_my_asr`) | `freococo/myanmar_asr` | `.cache/models/myanmar-asr-freococo` |
| MY→EN ASR (streaming MLX) | `aungzaythant/Raj-0.6B` | `.cache/models/raj-0.6b-mlx/mlx` |
| Translator MY↔EN | `freococo/MyanmarTranslator-210M-Pro` | `.cache/models/myanmar-translator-210m` |
| Translator EN↔MY | `freococo/MyTranslation_300M_Base` | `.cache/models/mytranslation-300m` |
| TTS English | `mlx-community/Kokoro-82M-4bit` (`am_liam`) | `.cache/models/kokoro-82m` |
| TTS Burmese + English | `YeeNyunn/nara-mini-v1` (voice `shoon` only) | `.cache/models/nara-mini-v1` |

Install steps / env overrides: `MODELS.md`.

## 4. Key behaviours and invariants (do not regress)

1. **Subtitle latency first** — never delay subtitle display to wait for TTS.
2. **CLI default = text only**; audio is opt-in. GUI default output mode = `stream`.
3. **No browser-side TTS**, no Whisper, no legacy ymdub movie-recap code,
   no local-device CDP pause-and-speak loop (see `AGENTS.md` §9).
4. **Customize Models saves on every change** (every handler writes
   `.cache/custom_models.json` atomically); restored in `build_ui()` /
   `on_load_custom`. Custom dropdowns use `allow_custom_value=True` so stale
   browser values never raise Gradio choice errors; handlers resolve them.
5. **MY→EN endpointing**: `pause_sec=0.8` (VAD) + ASR `settle_sec`
   (Raj 1.5 s / freococo 0.0 s); fallback `silence_sec=3.0`;
   `max_utterance_sec=12.0` forces finalize for all ASRs; `emit_while_speaking=False`
   (freococo) emits only at pause.
6. **Runaway guards (MY→EN)** — added 2026-12-19 after Raj hallucination loop
   piled RAM/CPU:
   - VAD no-voice discard: if ASR text arrives while `heard_voice` is False,
     `discard_utterance()` drops it (no subtitle/translation/TTS) and restarts
     the ASR session; `finalize_utterance()` and end-of-stream flush also
     require `heard_voice`.
   - Repetition-loop guard: `collapse_repetitions()` / `is_repetition_loop()`;
     loop text finalizes once, collapsed phrase emitted once, same phrase
     suppressed for 20 s.
   - Bounded queues everywhere: `jobs` maxsize 8 (drop-oldest),
     `StreamTTSWorker` maxsize 3 (drop-new), `StreamHub` subscriber 20 (drop-new),
     `LocalSpeakerSink` 20 s backlog (drop-oldest), browser 4 s backlog drop,
     capture queue 50.
7. **BlackHole caveat**: one device cannot be input and output in the same
   process (PortAudio `-10863`). MY→EN system-audio source needs a second
   device (BlackHole 16ch) as output; GUI/CLI reject input == output.
8. **Nara (`shoon`)** is an optional TTS for Burmese + English in Customize
   Models; earlier removal note in `AGENTS.md` §9 refers to the old standalone
   shoon integration — Nara Mini v1 was re-added 2026-12-18 and is supported.
   (The old claim that shoon cannot read mixed Burmese+English text is
   superseded by the Nara integration; verify quality if issues arise.)
9. **User conventions**: reply in Burmese; never publish/upload artifacts or
   create GitHub releases without an explicit request in that turn.

## 5. Run / test commands

From `live_subtitle/`:

```bash
./run.sh --gui                                  # Gradio UI → http://127.0.0.1:7860/
./run.sh --source blackhole                     # EN→MY subtitles + window
./run.sh --source blackhole --web               # + LAN audio stream (Howard)
./run.sh --direction my2en                      # MY→EN mic → English → BlackHole
./run.sh --direction my2en --web                # + LAN English stream (Kokoro)
./run.sh --source file --file /path/clip.wav    # file smoke test
./run.sh --list-devices
```

CLI flags: `--source {auto,blackhole,mic,file}`, `--file`, `--device`,
`--threshold` (0.003), `--noise-factor` (1.5), `--silence-ms` (350),
`--overlap-ms` (400), `--chunk-max` (4.0), `--min-seconds` (0.5), `--model`,
`--language`, `--vox-cli`, `--vox-model`, `--no-window`, `--font`, `--web`,
`--web-host` (0.0.0.0), `--web-port` (8765), `--tts-speed` (1.25, 0.5–2.0),
`--debug`, `--english-only`, `--no-asr`, `--direction {en2my,my2en}`,
`--virtual-device`, `--gui`.

Tests (clean env; 175 pass in ~12 s):

```bash
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_<fresh>
# then: rm -rf .pytest_tmp_<fresh>
```

GUI server in agent environment (background task, clean env, no `nohup &`):

```bash
cd live_subtitle && env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 HF_HOME="$PWD/../.cache/huggingface" ./run.sh --gui
# readiness:
curl -s --retry 40 --retry-delay 1 --retry-connrefused -o /dev/null -w "gui=%{http_code}\n" http://127.0.0.1:7860/
# smoke: gradio_client Client("http://127.0.0.1:7860/").predict(api_name="/on_load_custom")
```

The server task running in the current agent session is `9ZMphv` (started
2026-12-19 00:44 with the VAD-guard code). Background tasks do not survive
the session; restart as above if the GUI is unreachable.

## 6. Recent changes (newest first)

- **2026-12-19 — VAD no-voice guard** (`my_pipeline.py`): `heard_voice`
  gating + `discard_utterance()`; tests 173 → **175**; docs + memory updated.
- **2026-12-19 — MY→EN runaway fix** (Raj streaming repetition loop):
  collapse/loop guard, monologue cap for all ASRs, bounded queues, browser /
  speaker / capture backlog caps, `allow_custom_value=True` on custom
  dropdowns; tests 167 → 173. Root cause confirmed as Raj silence
  hallucination loop, **not** a Nara leak (Nara memory stable: 200 synth →
  488 MB plateau, 100 stream → 420 MB plateau).
- **2026-12-18 — Customize Models save on every change**: every handler writes
  `.cache/custom_models.json`; restored on page load; tests 165 → 167.
- **2026-12-18 — New models**: MyTranslation-300M-Base translator,
  Nara Mini v1 (shoon) TTS; language-aware Customize Models (33 languages,
  model compatibility filtering, `speak_source` for same-language TTS);
  tests → 165.
- **2026-12-18 — MY→EN quality**: audio-pause + settle endpoint,
  clause-final cuts, `FrecocoASR` default, `MyanmarTranslator` integration,
  GUI direction + virtual mic output.

## 7. Known limitations / gotchas

- **Raj-0.6B** is a streaming model and can hallucinate on silence/noise; the
  VAD guard catches no-voice text, the loop guard catches repeated text, and
  `max_utterance_sec` caps runaway sessions. During the settle window after
  speech (voice was heard), a hallucinated replacement can still slip
  through — treat Raj output with care; freococo is the safer fast default in
  `make_my_asr()`, while saved GUI selection currently uses Raj + Nara.
- `StreamTTSWorker` queue (3) drops new sentences silently when full; not yet
  discussed with user.
- Howard cold load ~30 s, warm ~5 s; TTS latency ~1.5 s accepted by user.
- 16 GB RAM: do not load EN→MY and MY→EN model sets simultaneously.
- MacBook Air mic ambient RMS ~0.003–0.057; VAD threshold 0.003 may not pause —
  `silence_sec` fallback handles it.
- Full history and rationale: `AGENTS.md` (very long, Burmese) and
  `.workbuddy-ai/memory/2026-12-17.md`, `2026-12-18.md`.
