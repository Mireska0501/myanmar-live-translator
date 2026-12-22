# PROJECT_STATE.md — Myanmar Live Translator current state

Snapshot for AI agents (last updated: 2026-12-23 03:42, Asia/Yangon).
**Read this file first** — §0 is the one-screen handoff. Deeper reference:
`MODELS_USAGE.md` (every AI model → where/how it is used: mode, pipeline
stage, code file, runtime, default), `MODELS.md` (model install runbook),
`GUI_GUIDE.md` (step-by-step Web GUI usage: screens, modes, options, LAN
page, settings, troubleshooting), `README.en.md` (English quick start),
`LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md` (full design
+ history, Burmese), `README.md` (Burmese user guide), `.workbuddy-ai/memory/`
(daily work logs).

## 0. Status at a glance (handoff for the next agent)

**Overall: feature-complete and working on macOS (Apple Silicon).** Every
requested feature is implemented, covered by tests (**311 passed**, ~24 s)
and smoke-tested live in the GUI. Everything through 2026-12-23 — the
**🤖 My Robots** mode (see §6, 2026-12-23), its 🎭 Role-play / System prompt
field, the **🎭 3D Avatar viewer** (`avatar/`, see §6) and the **LLM mood tag
→ avatar expression** link (uncommitted, see §6) — is implemented. The
committed+pushed HEAD is `8b19b10` (previous push `f274567`, 2026-12-21);
the mood-tag change is **not committed yet**. Model weights
and settings live in `../.cache/` (outside git) — run `MODELS.md` steps if a
model is missing.

| Feature | Status | Where |
|---|---|---|
| EN→MY real-time (Qwen3-ASR → VoxNexus → subtitles → Howard TTS → stream/speakers) | Done, live-tested | `pipeline.py`, `asr.py`, `tts.py`, `web.py` |
| MY→EN real-time (freococo / Raj / Nara SAR → MyanmarTranslator / VoxNexus → Kokoro / Howard / Nara) | Done, live-tested | `my_pipeline.py`, `my_asr.py`, `nara_sar_asr.py` |
| Customize Models (input/output language + language-aware ASR/translator/TTS, saved on change) | Done | `gui.py` |
| Both Customize (EN→MY + MY→EN in parallel, two box pairs, two floating subtitle windows) | Done, smoke-tested | `gui.py` (`Session.start_both`) |
| 🤖 My Robots (Burmese ASR → MY→EN translator → **Ollama LLM** (URL, `think=false`) → EN→MY translator → Burmese TTS; PTT / Write-to-talk input, busy = ignore; **System prompt + 🎭 Role-play text fields**, auto-saved, sent every Start; **mood tag** `[mood:happy]` → avatar expression; **no floating subtitle window**) | Done, 35 tests; role-play/avatar committed, mood tag + window/emotion tweaks uncommitted | `robots.py`, `ollama_client.py`, `gui.py`, `my_pipeline.py`, `tools/PTTWindow.swift` |
| 🎭 3D Avatar viewer for My Robots (separate R3F/three-vrm page at `:8765/avatar/`; VRM from `.cache/avatar/*.vrm`; state via SSE `/events`; silent lip-sync from `/pcm`; **⚙️ Settings** panel: subtitle toggle (default OFF, localStorage `avatar_settings_v1`) + **🎭 model picker + `.vrm` upload** (`POST /avatar-upload`); **GUI dropdown** `🎭 Avatar model` saves `.cache/avatar_model.json`; bottom caption bar for the AI reply + heard pill; idle/listening/thinking/speaking poses + procedural hand gestures (wave / thinking hand-to-chin / talking beats / listening nod); blink/breathing; **LLM mood tag → emotion expression + head/torso/arm body language**) | Done, 16 tests; live-tested in browser; committed (mood, body language, gestures, model picker uncommitted) | `avatar/` (Vite+React+R3F+three-vrm), `avatar.py`, `web.py` (`/avatar/`, `/avatar-config`, `/avatar-assets/`, `/avatar-upload`, `/events`), `gui.py` (hooks + selector), `run.sh` (auto-build) |
| Floating subtitle window (AppKit helper, 2 windows in Both mode) | Done | `ui.py`, `tools/SubtitleWindow.swift` |
| LAN audio stream + subtitle page (`:8765`, `/pcm`, `/stream`, `/subtitle`) + avatar routes | Done | `web.py` |
| Push-to-talk overlay (MY→EN + Customize Models with mic source; hold to talk, off by default; drag its top bar to move, position remembered) | Done, live-tested | `tools/PTTWindow.swift`, `ui.py` (`PTTOverlay`), `cli.py` (`run(gate=...)`), `my_pipeline.py` |
| Write-to-talk window (separate text-field popup for mic sessions in MY→EN / Customize / Both MY→EN leg; Enter sends typed text, `✓ ဘာသာပြန်` checkbox default on; drag bar + remembered position; off by default; combinable with PTT) | Done, live-smoke-tested | `tools/PTTWindow.swift`, `ui.py` (`PTTOverlay` mode/`say`), `cli.py` (`run(typed_queue=...)`, `_handle_text`), `my_pipeline.py` (`typed_queue`), `gui.py` (`Session.submit_text`) |
| Diagnostics box (latencies, drops, queues, RSS) behind Options switch | Done | `metrics.py`, `gui.py` |
| Help panel toggle (decluttered UI) | Done | `gui.py` (`on_help_toggle`) |
| One-command launcher `./start.sh`, `live` command (`--install`/`--uninstall`/`--setup`) | Done | `start.sh`, `tests/test_launcher.py` |
| Nara SAR ASR option (Burmese+English, ONNX CPU) | Done; latency tuned (background partial decode, own 0.6 s pause) | `nara_sar_asr.py` |
| Runaway guards (VAD no-voice discard, repetition loop guard, bounded queues, 12 s cap) | Done, invariant — do not regress | §4 |

**What "done" means here:** the user can run `live` (or `./start.sh`) and use
all four GUI modes with real models on this Mac. No known blocking bugs.

**Open-source release (prepared 2026-12-19, re-checked 2026-12-21; repo
made **public** 2026-12-21):**
MIT `LICENSE`; `README.en.md`; `CONTRIBUTING.md`; `SECURITY.md` (LAN stream
has no auth — documented); `MODELS_USAGE.md` §6 license table (all models
Apache-2.0 except gated VoxNexus-MT: VoxNexus Community License 1.0 + Gemma
Terms, weights must not be redistributed); weights never in git (`.gitignore`
also blocks `*.gguf`/`*.onnx`/`*.safetensors`/`.env`); no secrets or personal
paths in tracked files or git history (re-scanned 2026-12-21); repo is ~2 MB.
Public-release prep done: all docs read as a public repo (no "private"/invite
wording), GitHub description + topics set, `.github/FUNDING.yml` Sponsor link,
support + author links + use cases + model credits in READMEs and GUI.
`docs/screenshot.png` (headless-Chrome capture of the Web GUI) is embedded in
both READMEs. Optional leftovers: a demo GIF; re-check model licenses if a
model repo's license changes.

**Open / watch items (not blocking):**
- One-off GUI process SIGSEGV (exit 139) after Howard TTS load on 2026-12-19;
  not reproducible — treat as intermittent MLX/Metal crash, restart GUI.
- Raj streaming can hallucinate in the settle window (guards reduce it);
  freococo is the safe default in `make_my_asr()`.
- Both mode: Burmese TTS from speakers re-enters the mic → use AirPods /
  headphones (GUI only warns).
- Nara SAR is utterance-level: background partial decode is display-only
  (never emit partial text mid-speech — it duplicated audio/lost subtitles);
  final decode runs at its 0.6 s pause (or 12 s monologue cap).
- Heavy Both-mode combinations (e.g. Howard + Raj + VoxNexus) untested on
  16 GB RAM; the light default stack measured ~1.7–2.0 GB RSS.

**If you pick this up:**
1. Run the clean-env test suite (§5) — expect 311 passed.
2. Start the GUI (§5) if you need to smoke-test; in the agent environment it
   must be a background task (no `nohup &`), check `curl 127.0.0.1:7860/`.
3. Read §4 (invariants) before touching `pipeline.py` / `my_pipeline.py`;
   read §6 (recent changes) for what was just changed and why.
4. Do not commit/push/release/upload unless the user explicitly asks.
5. Reply to the user in Burmese.

## 1. What this project is

**Myanmar Live Translator** is a macOS (Apple Silicon) **real-time speech translation** app
with a Gradio GUI and a CLI. Four modes:

| Direction | Flow |
|---|---|
| **EN → MY** (`en2my`, default) | system audio (BlackHole 2ch) or mic → `UtteranceChunker` → **Qwen3-ASR-0.6B (MLX)** → translator (default **VoxNexus-MT-0.6B GGUF** via persistent CLI) → Burmese subtitles (terminal + always-on-top AppKit window) → optional TTS (**Howard 0.6B MLX**) streamed to LAN browser (`/pcm`, `/stream`) and/or local speakers / virtual mic. |
| **MY → EN** (`my2en`) | mic or system audio → `make_my_asr()` (**freococo/myanmar_asr** CPU default, **Raj-0.6B MLX streaming** via `MY_ASR=raj` / GUI, or **Nara SAR** ONNX CPU Burmese+English via `MY_ASR=nara_sar` / GUI) → `run_my_to_en()` VAD pause+settle endpoint → translator (**VoxNexus-MT-0.6B** is `make_my_translator()` default; **MyanmarTranslator-210M-Pro** is the saved GUI / Both MY→EN selection; MyTranslation-300M-Base also selectable) → English subtitles → **Kokoro-82M** TTS (or Howard/Nara) → LAN stream and/or local speakers / BlackHole virtual mic. |
| **Customize Models** (`custom`) | User picks input language, output language, ASR, translator, TTS; language-aware choices; settings saved on every change and restored on next visit. |
| **Both Customize** (`both`) | EN→MY and MY→EN run **in parallel on one machine**, each with its own translator/TTS instances, queues and input device: EN→MY = BlackHole 2ch → Qwen3-ASR → translator → TTS → speaker/headphone (AirPods); MY→EN = mic → freococo/Raj/Nara SAR → translator → TTS → virtual mic (BlackHole 16ch). History lines tagged `[en2my]`/`[my2en]`; combined status `EN→MY: … · MY→EN: …`; two box pairs (EN→MY: other person's English → Burmese; MY→EN: my Burmese → English); two floating subtitle windows when the option is on; models saved to `.cache/both_models.json`, routing to `.cache/both_routing.json`. |
| **🤖 My Robots** (`robots`) | Burmese speech/typed text → Burmese ASR (freococo / Raj / Nara SAR) → **MY→EN translator** (VoxNexus / MyanmarTranslator / MyTranslation) → **Ollama LLM** (`POST {url}/api/chat`, `think=false`, URL + model configurable, conversation history) → **EN→MY translator** → Burmese TTS (Howard / Nara) → stream / speakers / virtual mic + 3 robot boxes (မြန်မာ source / Robot EN / Robot မြန်မာ). Input only through **Push-to-talk** (default when Write is off) and/or **Write-to-talk** — the mic is never open while the robot thinks/speaks (no echo); Write window's `✓ ဘာသာပြန်` OFF sends the typed text as-is to the LLM (skips MY→EN translator; LLM reply still translated unless it already contains Burmese). While the robot is busy new PTT / typed input is ignored (v1, no barge-in). Settings saved to `.cache/robots_models.json` / `.cache/robots_routing.json`. Optional **🎭 3D Avatar** viewer at `http://127.0.0.1:8765/avatar/` (same HTTP hub, always started in robots mode): VRM model from `.cache/avatar/`, state via SSE `/events` (listening/thinking/idle + bubble text), silent lip-sync from `/pcm`, facial expression + head/torso/arm posture from the LLM's **mood tag** (`[mood:happy]` … — appended to every reply by the model, stripped before translate/TTS, resets to `neutral` on a new turn). Robot mode never opens the **floating subtitle window** (`show_window` forced `False` in `on_toggle` / `Session.start` / `_run_my2en`; the checkbox is hidden while direction is `robots`). |

Default for CLI is text-only; audio is opt-in (`--web` / output modes). In the
GUI the default output mode is `stream` (browser audio), stored in
`.cache/output_settings.json`.

## 2. Repo layout and git state

Workspace root: `<workspace>/` (e.g. `/path/to/Realtime Translation/`; this project lives in `<workspace>/myanmar-live-translator/`)

```
.venv/                 Python 3.13 venv (gradio 6.33.1, torch, transformers, mlx, mlx_audio, mlx_qwen3_asr, onnxruntime ...)
.cache/                models, HF cache, saved GUI settings, compiled window binary (NOT in git)
third_party/           voxnexus-mt.cpp source/build (NOT in git)
.workbuddy-ai/memory/  agent work logs (daily md + MEMORY.md)
myanmar-live-translator/         the project — its own standalone git repo (branch main)
myanmar-live-translator/avatar/  3D avatar viewer (Vite + React 19 + R3F 9 + @pixiv/three-vrm; dist/ built by run.sh, not in git)
```

`myanmar-live-translator/` git: branch `main`, remote `origin`
(`https://github.com/kowinhtike/myanmar-live-translator.git` — **public**
since 2026-12-21). Source code is [MIT](LICENSE);
model weights are not in git. Committed/pushed through `e586cff` (2026-12-19:
metrics, `start.sh` launcher, PTT overlay, Both Customize, Nara SAR ASR +
latency fix, wiring fix, docs, open-source prep). **Committed 2026-12-20:**
Customize Models push-to-talk support (`cli.run(gate=...)`, `_run` overlay
wiring, `UtteranceChunker.reset()`, tests, docs) and the draggable PTT panel
(top drag bar + position memory in `.cache/ptt_window.json`), pushed as
`d319b92`. **Committed/pushed 2026-12-21 (`6604871`):** Write-to-talk window
(separate text-field popup, typed text bypasses ASR/VAD/gate, PTT + Write
combinable, `PTT_MODE`, `typed_queue`, `_handle_text`, tests 239 → 260, docs)
and the overlay Edit-shortcut fix (`Cmd+A/C/V/X/Z` in the non-activating
write panel: Edit menu + `performKeyEquivalent`), plus README status note and
removed a duplicated README header line. **Renamed 2026-12-21:** project,
local folder, Python package and GitHub repo renamed from `live_subtitle` /
`live-subtitle` to **Myanmar Live Translator** / `myanmar-live-translator`
(GitHub `kowinhtike/myanmar-live-translator`, public; GitHub redirects the
old repo URL). Python package is now `myanmar_live_translator`; launcher
symlinks are `live` and `myanmar-live-translator`. Run `git log -1` for the
exact HEAD. **Committed/pushed 2026-12-23:** My Robots mode + role-play +
🎭 3D Avatar viewer — new `ollama_client.py`, `robots.py`, `avatar.py`,
`avatar/` viewer app (`dist/` and `node_modules/` gitignored),
`tests/test_robots.py`, `tests/test_avatar.py` + changes to `gui.py`,
`web.py`, `my_pipeline.py`, `ui.py`, `tools/PTTWindow.swift`, `run.sh`,
`.gitignore`, `tests/test_gui.py`, `tests/test_metrics.py`, docs.
**Do not commit, push, release or upload anything unless the user explicitly
asks.**

### Source files (`myanmar-live-translator/src/myanmar_live_translator/`)

| File | Role |
|---|---|
| `cli.py` | argparse + EN→MY main loop (`run`, `_handle_chunk`, `_handle_text`); `--direction {en2my,my2en}`; `--gui`; `--english-only`; `--virtual-device`; rejects same input/output device. `run(gate=...)` supports push-to-talk for the EN→MY-style pipeline (closed gate drops frames, press starts a fresh turn, release flushes held audio immediately; `UtteranceChunker.reset()`). `run(typed_queue=...)` starts a `typed-text` daemon thread: `(text, translate)` tuples from the Write-to-talk window go straight to `_handle_text` (no ASR/VAD/gate/de-dup; `translate=False` speaks the text as-is; a `translator_lock` serialises translator calls with `_handle_chunk`). |
| `gui.py` (~4180 lines) | Gradio UI on `127.0.0.1:7860`: direction radio (`en2my`/`my2en`/`custom`/`both`/`robots`), unified controls, audio output checkboxes (`stream`/`speakers`/`virtual`, order `AUDIO_MODE_ORDER`), device refresh, Start/Stop toggle, Customize Models accordion, Both Customize accordion (6 model pickers incl. EN→MY ASR + routing), **🤖 My Robots accordion** (robot ASR / MY→EN translator / EN→MY translator / TTS pickers, Ollama URL textbox, Ollama model dropdown (`allow_custom_value`) + `🔄 စစ်ဆေး / မော်ဒယ်စာရင်း` button, **System prompt textbox**, **🎭 Role-play textbox** (`ROBOTS_ROLEPLAY_PLACEHOLDER`, max 4000 chars), memory turns slider 0–12; 3 robot boxes + `🧹 Robot မှတ်တမ်း ရှင်းရန်` button; `on_robots_change` (9 inputs; `.change` on all pickers + `.blur` on both text fields)/`on_robots_check`/`on_load_robots` (10 outputs)/`on_clear_robot`), **Diagnostics box** (metrics), `Session` thread + `gr.Timer(0.5)` polling, settings persistence (`CUSTOM_MODELS_PATH`, `OUTPUT_SETTINGS_PATH`, `BOTH_MODELS_PATH`, `BOTH_ROUTING_PATH`, `ROBOTS_MODELS_PATH`, `ROBOTS_ROUTING_PATH`, `UI_SETTINGS_PATH`). `Session.start_both()`/`_run_both()` run two legs in parallel; thread-local `_tls.leg` + `_leg_emit()` tag lines/status per leg. Help panel hidden behind `help_btn` (`on_help_toggle`). Push-to-talk / Write-to-talk: `ptt`/`write` flags → `PTTOverlay` (mode `ptt`/`write`/`both`) + `_ptt_gate` (`_ptt_press`/`_ptt_release`, `set_leg_status`) + `_typed_queue` (`submit_text`, `_write_submit`); `_run_my2en` (MY→EN / Both MY→EN / custom MY→EN / **robots**) and `_run` (Customize Models with a mic source, EN→MY-style pipeline) both wire the overlay + gate + typed queue. Robots: `direction="robots"` forces mic source + `effective="my2en"` + robots resolved models; `Session._robots`, `_robot_busy`, `_robot_translator`, `_robot_wait_status`, `robot_user/robot_en/robot_my`; `_robot_started`/`_robot_finished` (pipeline `on_job_start`/`on_job_end`) flip busy + overlay `set_state("robot")`; busy blocks `_ptt_press` and `submit_text`; overlay gets `lock_busy=True` so the helper ignores presses in busy/robot state; `update_robot_prompt(prompt, roleplay)` pushes edited prompt/role-play to the running `RobotTranslator.set_prompt()` (live, next turn); `_robot_mood(emotion)` → `avatar_state.update(emotion=...)` (robots only; `on_mood` callback of `RobotTranslator`), and `_ptt_press`/`_ptt_release`/`submit_text`/`_robot_started` reset the avatar emotion to `neutral` for the new turn. Robots mode forces `show_window=False` (no floating subtitle window); `on_direction_change` now returns **23** updates — the last one hides the `show_window` checkbox while direction is `robots` (`direction.change` outputs 23). |
| `ollama_client.py` (new) | Stdlib `urllib.request` Ollama client: `normalize_url` (accepts `127.0.0.1:11434`, trims trailing `/` and pasted `/api/chat|/api/generate|/api/tags|/api`), `strip_thinking` (removes `<think>…</think>` incl. unclosed), `OllamaClient.chat(messages, *, think=False, temperature=None)` → `POST /api/chat` `{model, messages, stream:false, think:false, options:{temperature}}`; auto-retries without `think` on HTTP 400 mentioning "think"; `list_models()` / `fetch_models(url)` → `GET /api/tags` sorted names; Burmese error messages (`OllamaError`, `OllamaHTTPError`, model-not-found hint `ollama pull X`); `_urlopen` single test seam. Defaults `DEFAULT_URL="http://127.0.0.1:11434"`, `DEFAULT_MODEL="bonsai-2:4b"`, timeout 90 s. |
| `robots.py` (new) | `compose_system_prompt(prompt, roleplay)` = base prompt (fallback `DEFAULT_PROMPT`) + optional role-play block appended (sent as the `system` message on every turn). `RobotTranslator(translator_in, translator_out, url, model, prompt, roleplay, memory_turns, emit, on_status, ...)`: `translate(text)` = MY→EN translator (`make_my_translator(choice, source="mya_Mymr", target="eng_Latn")`) → Ollama chat (system prompt + last `2*memory_turns` history messages) → EN→MY translator (`warm_burmese()`) — **the two translators can be the same or different types**; `translate_raw(text)` skips the inbound translator (Write window `ဘာသာပြန်` OFF); if the LLM reply already contains Myanmar (regex `[\u1000-\u109f\uAA60-\uAA7f]`) the outbound translator is skipped; `set_prompt(prompt=None, roleplay=None)` updates the system prompt for the next turn (thread-safe, live edit); history kept in memory (locked, trimmed), `reset()` clears, `close()` closes translators; emits `ROBOT-EN: …` (the MY→EN pipeline then emits `ROBOT-MY: …` and the source `MY: …` line; GUI maps them to the 3 robot boxes) and `⚠️ …` on error (returns `""`); `metrics.record_stage("translate_in"|"llm"|"translate_out")`. `DEFAULT_PROMPT` (voice-assistant English, 1–2 sentences), `DEFAULT_MEMORY_TURNS=6`. **Mood tag**: `MOOD_INSTRUCTION` (always appended by `compose_system_prompt`) tells the model to end every reply with `[mood:<emotion>]` (one of `avatar.EMOTIONS`); `extract_mood(text)` strips every tag (`[mood:happy]`, `[[mood: happy]]`, `(mood=happy)`, `[mood=happy]`, case-insensitive) and returns `(clean_text, emotion)` (last valid wins, else `neutral`); `RobotTranslator(..., on_mood=...)` calls the callback with the emotion, stores `last_mood`, and uses the cleaned reply for `ROBOT-EN:` / history / translation / TTS (a tag-only reply is rejected with a warning). |
| `capture.py` | `SoundDeviceSource` (bounded queue maxsize 50, drop-oldest), `WavFileSource` (ffmpeg), `list_devices()`, `reload_devices()` (serialized with `_RELOAD_LOCK` for parallel legs), `virtual_output_devices()`, `find_virtual_output()`. |
| `vad.py` | `VoiceActivityDetector` (20 ms frames, threshold 0.003, adaptive noise floor, hangover 200 ms), `UtteranceChunker` (+ `reset()` for push-to-talk turns), `pcm_rms`. |
| `asr.py` | `Transcriber` (Qwen3-ASR-0.6B-8bit MLX), `MockTranscriber`. |
| `translator.py` | `Translator` (persistent VoxNexus CLI subprocess, stdin/stdout protocol) + `warm_burmese()` final-particle fix. |
| `my_asr.py` | `RajStreamingASR` (mlx_qwen3_asr streaming, `chunk_size_sec=1.0`, `settle_sec=1.5`, `emit_while_speaking=True`, `finish_utterance()` restarts session), `make_my_asr(backend=None)` env `MY_ASR` (`frecoco` default, `raj`, `nara_sar`). |
| `freococo_asr.py` | `FrecocoASR` (23.8M Conformer CTC, CPU, re-decode every 0.4 s, `settle_sec=0.0`, `emit_while_speaking=False`, `format_text()` via pyidaungsu). |
| `nara_sar_asr.py` | `NaraSarASR` (YeeNyunn/nara-sar: INT8 ONNX acoustic CPU + bundled LM beam decoder + syllable rules; utterance-level: partial re-decode every `decode_interval=1.0` s **in a background thread** (`feed()` never blocks; adaptive 2.5x last decode time; `wait_until_decoded()` for tests), display only — `stable_text=""`, `emit_while_speaking=False` because partial decodes are not prefix-stable (emitting them duplicated audio and lost subtitles); `threads=4` default; `settle_sec=0.0`, `pause_sec=0.6`, `finalize_on_pause=True`; `finish_utterance()` waits for any in-flight partial then decodes the full buffer at pause; trailing-silence trim, max 10 s chunks; `decoder=` injectable for tests). |
| `my_translator.py` | `MyanmarTranslator` (210M-Pro, MPS bf16, `translate(text, direction=...)`), `VoxNexusMyTranslator`, `make_my_translator()`. |
| `mytranslation.py` | `MyTranslationTranslator` (freococo/MyTranslation_300M_Base, MPS fp16, EN↔MY). |
| `my_pipeline.py` (~800 lines) | `run_my_to_en()` + `StreamingSegmenter`, `split_sentences`, `SentenceBuffer`, `collapse_repetitions()`, `is_repetition_loop()`. Contains VAD pause+settle endpoint, **VAD no-voice discard**, repetition-loop guard, monologue cap (12 s), bounded `jobs` queue (8, drop-oldest), Stop drain, and optional **`gate`** (Event/callable) for push-to-talk: closed gate drops mic frames before VAD/ASR, opening resets the ASR session, closing finalizes immediately (no pause/settle wait). `typed_queue` (optional) drains `(text, translate)` tuples in a `typed-text` thread: translate=True → emit source line + job `(text, "", True)`; translate=False → job `("", text, True)` spoken as-is, or `(text, "", True, True)` when the translator has `translate_raw` (robots: raw text straight to the LLM); `typed=True` jobs skip `collapse_repetitions` (user's exact words, no ASR/VAD/loop guards). Optional `on_job_start` / `on_job_end` callbacks bracket every job in the worker thread (robots busy gating). Per-ASR overrides: `settle_sec`, `emit_while_speaking`, `pause_sec` (Nara SAR 0.6), `finalize_on_pause` (finalize at VAD pause even before any partial text — needed when partial decode is async). |
| `metrics.py` (new) | Thread-safe runtime diagnostics: rolling stage timings (`asr`/`translate`/`tts`, last/avg/max/p95, window 40), drop counters (TTS queue, translate queue, speaker backlog, browser queue, browser backlog, no-voice, loop guard), current queue-depth gauges, error counters, uptime, smoothed input RMS + VAD noise floor, current/peak RSS via libSystem on macOS (`/proc/self/statm` on Linux, `resource` fallback). `reset()` on each new GUI session; `format_text()` = basic panel, `format_advanced_text()` = switch-gated panel. |
| `tts.py` | `HowardSpeaker`, `HowardFloatSpeaker`, `TTSWorker`, `LocalSpeakerSink` (persistent output stream, `MAX_BACKLOG_SEC=20`, `close(drain=...)`). |
| `kokoro.py` | `KokoroSpeaker` (Kokoro-82M 4bit MLX, `am_liam`, 24 kHz) + `KokoroStreamSpeaker` PCM adapter. |
| `nara.py` | `NaraSpeaker` (YeeNyunn/nara-mini-v1 ONNX CPU, voice `shoon`, 24 kHz; Burmese + English) and `NaraStreamSpeaker` (int16 PCM). |
| `ui.py` + `tools/SubtitleWindow.swift` + `tools/PTTWindow.swift` | `SubtitleWindow`: AppKit floating subtitle window; stdin `english\tburmese\tprimary`; `primary="my"` (EN→MY) vs `"en"` (MY→EN, English top). `PTTOverlay` (`mode="ptt"|"write"|"both"`, env `PTT_MODE`; `lock_busy` attr → `PTT_LOCK_BUSY=1`): small always-on-top hold-to-talk panel and/or separate Write-to-talk window (`PTTWindow.swift`, `NSPanel`/`KeyPanel` non-activating, floating, all-spaces/fullscreen), default top-right; each has a 20 pt top drag bar (three dots, `DragBar` → `performDrag(with:)`) that moves it anywhere; PTT position saved to `PTT_POSITION_PATH` = `<project>/.cache/ptt_window.json` via `PTT_POSITION_FILE`, Write window position to `WRITE_POSITION_PATH` = `<project>/.cache/write_window.json` via `WRITE_POSITION_FILE`, the `✓ ဘာသာပြန်` checkbox state to `WRITE_SETTINGS_PATH` = `<project>/.cache/write_settings.json` via `WRITE_SETTINGS_FILE` (all validated against connected screens). PTT prints `down`/`up` (stdout). **Robot state** (`PTTState.robot`): Python sends `robot` while the LLM answers → title `🤖 ဖြေနေတယ်… ခဏစောင့်ပါ`, presses/releases ignored until `idle`; with `lock_busy` the helper also ignores presses in `busy` state. Write window: single-line `NSTextField` (placeholder `စာသားရိုက်ပါ… (Enter = ပို့)`), Enter sends `say\t<0|1>\t<text>` (IME-safe: only when no marked text), focus stays in the field after Enter (Esc / clicking outside releases), checkbox `ဘာသာပြန်` default ON, status label shows `⏳ …` then `✓ ပို့ပြီး` (`ok`, 1.8 s) or `⚠️ မပို့ရ` (`err`, 2.2 s). Python accepts `idle`/`busy`/`robot`/`ok`/`err`/`quit` on stdin; closes on stdin EOF. Auto-compile to `.cache/bin/{SubtitleWindow,PTTWindow}`. |
| `avatar.py` (new) | Avatar bridge (stdlib only): `AvatarState` / `avatar_state` singleton — thread-safe `{enabled, mode, emotion, text, heard, seq}`; `update(...)` notifies subscribers (bounded `queue.Queue(maxsize=8)`, drop-oldest) only when something changed; `reset(enabled=...)`; `subscribe()`/`unsubscribe()`/`subscriber_count()`. Paths: `AVATAR_DIST = <repo>/avatar/dist` (built viewer), `AVATAR_ASSETS = <workspace>/.cache/avatar` (user VRM models, never in git). `list_avatar_models()` / `avatar_model_names()` (`.vrm` files), `avatar_config()` → `{model, name, models}` (default: GUI-saved `.cache/avatar_model.json` → `AVATAR_MODEL` env → `default.vrm` → first sorted), `load_avatar_model_choice()` / `save_avatar_model_choice(name)`, `add_avatar_model(filename, data, overwrite=)` + `AvatarUploadError(code, message)` (basename only, no separators/dotfiles, `.vrm` suffix, `glTF` magic check, 300 MB cap, atomic write). |
| `web.py` (700 lines) | `StreamHub` (subscriber queues maxsize 20), `StreamTTSWorker` (queue maxsize 3, drop-new), HTTP server: `/`, `/subtitle`, `/pcm` raw s16le 24 kHz, `/stream` MP3, **`/avatar` → 302 `/avatar/`**, **`/avatar/...`** static built viewer from `avatar/dist` (503 build-hint page when not built; `assets/*` immutable cache; traversal-safe), **`/avatar-config`** JSON, **`/avatar-assets/<file>`** user VRM/GLB/FBX assets from `.cache/avatar` (suffix allow-list, no subpaths), **`POST /avatar-upload?name=<file.vrm>[&overwrite=1]`** (raw `.vrm` body → `add_avatar_model`; 400 bad name/type/data/empty, 409 exists, 413 too large, 500 write; success JSON `{ok, name, url, config}`), **`/events`** SSE (initial snapshot, then every `avatar_state` change; `: ping` every 15 s; ends when `hub.closed`). `PAGE` JS player with `MAX_BACKLOG_SEC=4` backlog drop + auto-reconnect + `↻ Restart connection`. |
| `dedup.py` | overlap word de-duplication. |
| `run.sh` | wrapper: parent `.venv/bin/python`, `PYTHONPATH=src`, `HF_HOME=../.cache/huggingface`, `LANG=en_US.UTF-8`. Before exec, builds `avatar/` (`npm install` if `node_modules` missing + `npm run build`) when `avatar/dist/index.html` is missing or older than the viewer sources; failure is non-fatal (prints a warning; `/avatar/` shows the build hint). Skipped when `npm` is not on PATH. |
| `start.sh` (new) | One-command launcher, works from any cwd: no args → GUI; any CLI flag → CLI (`--cli`/`--gui` force mode); `--setup` creates parent venv + installs Python packages (not model weights); `--install` symlinks `live` + `myanmar-live-translator` into first writable PATH dir (`~/.local/bin`); `--uninstall` removes only symlinks pointing to this script; preflight checks venv/packages/ffmpeg with actionable errors. |

Tests: `tests/test_{vad,dedup,translator,ui,tts,pipeline,web,gui,my_pipeline,new_models,metrics,launcher,robots,avatar}.py`
(307 tests total). `MODELS.md`, `AGENTS.md`, `README.md`, `PROJECT_STATE.md` are docs.

### Avatar viewer app (`myanmar-live-translator/avatar/`, separate from the Python package)

Vite 6 + React 19 + `@react-three/fiber` 9 + `three` 0.173 + `@pixiv/three-vrm` 3.x
+ `zustand` (no drei/leva/Tailwind/MediaPipe — bundle ~1.31 MB JS / 359 KB gzip).
`base: "/avatar/"`, built into `avatar/dist` (gitignored), served by `web.py`.
`npm run dev` (port 5173) proxies `/events`, `/pcm`, `/avatar-config`,
`/avatar-assets`, `/avatar-upload` to the running app on `:8765`. Files: `src/main.jsx`,
`src/App.jsx` (Canvas + lights + config fetch + overlays; model choice =
`?model=<file.vrm>` → browser-saved `settings.model` → server `config.name`;
`<Avatar key={modelUrl}>` reloads on switch; empty-state overlay embeds the
picker + upload), `src/models.js` (`fetchConfig()`, `uploadModel(file,
{overwrite})` → `POST /avatar-upload`), `src/store.js` (zustand:
`{connected, enabled, mode, emotion, text, heard, speaking, settings
{subtitles, model}}` + `startEvents()` EventSource `/events`),
`src/lipSync.js` (fetch `/pcm` stream → 40 ms RMS frames scheduled on the
`performance.now()` clock → `getMouthLevel()` / `isSpeaking()`; never plays
audio, no AudioContext/autoplay; reconnects every 1.5 s; debug hooks
`window.__avatarLevel` / `window.__avatarLip`), `src/components/Avatar.jsx`
(`GLTFLoader` + `VRMLoaderPlugin`, `VRMUtils.removeUnnecessaryVertices/
combineSkeletons/combineMorphs/rotateVRM0`, auto head-height framing,
`useFrame`: lip-sync visemes `aa/oh/ee/ih/ou` cycled at 8 syllables/s,
random blink, emotion presets, breathing + state poses on normalized bones
neck/chest/spine, relaxed arms instead of T-pose — `sign = -1` for VRM 0.x
flips pitch/roll/arm axes; procedural gestures on upper arm / forearm Z /
wrist: wave on session start, thinking hand to chin, speaking hand beats,
listening nod; `vrm.update(delta)`), `src/components/Bubble.jsx`
(heard pill + subtitle-style caption bar, only when `settings.subtitles` is on, Myanmar font stack), `src/components/Settings.jsx`
(⚙️ settings panel: subtitle switch + `🎭 Avatar model` section, persisted in
`localStorage`), `src/components/ModelPicker.jsx` (model `<select>` from
`/avatar-config` + `📁 .vrm ဖိုင် ရွေးထည့်` upload button; 409 → confirm →
`overwrite=1`; shows ✅/⚠️ message), `src/components/StatusPill.jsx`
(mode pill + live indicator), `src/index.css`. VRM model files are NOT in the
repo: the user uploads a `.vrm` from the viewer (⚙️ Settings / empty-state
overlay), drops `.vrm` files into `<workspace>/.cache/avatar/`, or picks one
in the GUI `🎭 Avatar model` dropdown (`default.vrm` or `AVATAR_MODEL=<name>`
also work).

### Saved settings / runtime state (parent `.cache/`)

- `.cache/custom_models.json` — **current:** `{"source":"my","target":"en","asr":"raj","translator":"myanmar","tts":"nara"}`
- `.cache/output_settings.json` — **current:** `{"modes":["stream"],"speaker_device":"auto","virtual_device":"2"}`
- `.cache/ui_settings.json` — **current:** `{"ptt":true}` (older shape; next save writes `{"ptt":bool,"write":bool}` — Push-to-talk + Write-to-talk checkboxes; saved on every Start/Stop press; missing `write` → `false`)
- `.cache/both_models.json` — **current:** `{"en2my":{"asr":"qwen3","translator":"mytranslation","tts":"nara"},"my2en":{"asr":"frecoco","translator":"myanmar","tts":"kokoro"}}`
- `.cache/both_routing.json` — **current:** `{"mic":"default","speaker":"5","virtual":"2"}` (speaker 5 = MacBook Air Speakers from the smoke test; user picks AirPods in the GUI)
- `.cache/robots_models.json` — **current:** not created until first save; defaults `{"asr":"frecoco","translator_in":"voxnexus","translator_out":"voxnexus","tts":"howard","url":"http://127.0.0.1:11434","model":"bonsai-2:4b","prompt":DEFAULT_PROMPT,"roleplay":"","memory":6}` (`ROBOTS_DEFAULT_MODELS`)
- `.cache/robots_routing.json` — **current:** not created until first save; defaults `{"mic":"default","speaker":"auto","virtual":"2"}` (`ROBOTS_DEFAULT_ROUTING`)
- `.cache/avatar/` — user VRM models for the 3D avatar viewer (`*.vrm`, not in git; served at `/avatar-assets/<name>`; can be added from the viewer's ⚙️ Settings upload or dropped in by hand). Currently holds two test VRMs copied from the tutorial repo for local testing (replace with your own).
- `.cache/avatar_model.json` — **current:** not created until the GUI `🎭 Avatar model` dropdown is used; `{"model": "<name>.vrm"}` (default priority: this file → `AVATAR_MODEL` env → `default.vrm` → first sorted; browser picker in ⚙️ Settings is per-browser `localStorage`)
- `.cache/gui-history.json`, `.cache/huggingface/`, `.cache/models/`, `.cache/bin/`, `myanmar-live-translator/.cache/bin/`.

## 3. Models and paths (weights live outside git)

| Purpose | Model | Path (relative to workspace root) |
|---|---|---|
| ASR (EN + 30 langs) | `mlx-community/Qwen3-ASR-0.6B-8bit` | `.cache/huggingface/` (`HF_HOME`) |
| TTS Burmese (EN→MY default) | `aungzaythant/Howard-0.6B` + `assets/voice-reference.wav` | `.cache/models/mlx/`, `.cache/models/assets/voice-reference.wav` |
| Translator (any of 33 langs) | `VoxNexus-MT-0.6B-Q4_0.gguf` (gated) | `.cache/models/VoxNexus-MT-0.6B-Q4_0.gguf` |
| VoxNexus engine CLI | `voxnexus-mt.cpp` | `third_party/voxnexus-mt.cpp/build/bin/voxnexus-mt-cli` |
| MY→EN ASR (fast, default in `make_my_asr`) | `freococo/myanmar_asr` | `.cache/models/myanmar-asr-freococo` |
| MY→EN ASR (streaming MLX) | `aungzaythant/Raj-0.6B` | `.cache/models/raj-0.6b-mlx/mlx` |
| MY→EN ASR (Burmese + English, ONNX CPU) | `YeeNyunn/nara-sar` (INT8 ONNX + LM) | `.cache/models/nara-sar` |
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
10. **Both Customize** (`both`): two independent legs (never share a
    translator instance — one leg would block the other). EN→MY always uses
    system audio (BlackHole 2ch) + speaker/headphone output (AirPods
    recommended; echo warning only, not enforced); MY→EN always uses the
    selected mic + virtual mic output on a **different** BlackHole device
    (16ch; same device rejected). Audio-output checkboxes and Source radio
    are hidden in Both mode; mic/speaker/virtual pickers stay visible.
    Model/routing changes save on every change; `_leg_emit()` keeps leg
    tags on lines emitted from worker threads (MY→EN translation thread).
    EN→MY ASR is a dropdown too (`both_en_asr`); it lists only `qwen3` for
    now (`BOTH_EN_ASR` filter) so future EN→MY ASR models just need adding
    to `BOTH_EN_ASR` / `both_model_choices()`.
11. **Both mode boxes + floating windows**: the single English/မြန်မာ pair is
    hidden in Both mode and replaced by two pairs (EN→MY: English source →
    Burmese translation; MY→EN: Burmese source → English translation), fed
    by `Session.both_en_src` / `both_my_out` / `both_my_src` / `both_en_out`.
    With Floating subtitle window checked, Both opens **two** SubtitleWindow
    processes: EN→MY at the default position (`primary="my"`), MY→EN offset
    by `BOTH_MY2EN_WINDOW_OFFSET = (0, 300)` via `SUBTITLE_WINDOW_OFFSET`
    env (`primary="en"`). `refresh()`/timer outputs = 14; `on_direction_change`
    returns 19 updates.
12. **Help toggle (decluttered UI)**: all usage/instruction text lives in a
    hidden `help_group` column at the top (intro Markdown + `mode_note` +
    `Setup guide` accordion) toggled by the small `help_btn` button
    (`📖 အသုံးပြုနည်း / Help ပြရန်` ↔ `✖ အသုံးပြုနည်း ပိတ်ရန်`). State is
    `help_open = gr.Checkbox(value=False, visible=False)` (a `gr.State` is NOT
    exposed to `gradio_client`; the hidden checkbox is). No `info=` help
    strings on any component; labels are short (Direction, ASR, Translator,
    TTS, Both · …, Microphone input, Audio output, …). `on_help_toggle(opened)`
    returns `(show, gr.update(visible=show), gr.update(value=...))`.
13. **Push-to-talk overlay (MY→EN + Customize Models)**: Options checkbox
    `🎤 Push-to-talk overlay (MY→EN / Customize — ဖိထားမှ ဖမ်း)` (`ptt`,
    default `False`, persisted in `.cache/ui_settings.json`, `on_toggle`
    input #21) → when a session with `ptt=True` runs and the source is the
    mic:
    - MY→EN (fixed, Customize MY→EN, Both's MY→EN leg): `Session._run_my2en`
      starts `PTTOverlay` and passes `self._ptt_gate` (`threading.Event`) to
      `run_my_to_en(gate=...)`.
    - Customize Models with any other source language (EN→MY-style pipeline,
      e.g. English mic → Burmese): `Session.start()` sets
      `use_ptt = ptt and source_kind == "mic" and (effective == "my2en" or custom)`;
      `Session._run` starts `PTTOverlay`, uses `UtteranceChunker(min_seconds=0.2)`
      and passes the gate to `run_pipeline(gate=...)` (`cli.run`). Gate closed
      = frames dropped; press = fresh chunker + de-dup state; release =
      held audio flushed immediately (no silence wait); chunks > `chunk_max`
      (4 s) still emit while held.
    - The fixed EN→MY mode stays always-listening even with the checkbox on
      (unchanged).
    Overlay button press → stdout `down` → `_ptt_press` (gate set, status
    `● ဖမ်းနေတယ် — …`); release → `up` → `_ptt_release` (gate cleared,
    status `⏳ ဘာသာပြန်နေတယ် — …` then back to `🎤 PTT — ဖိထားပြီး ပြောပါ`
    after 3 s). Pipeline: gate closed = mic frames dropped before VAD/ASR;
    gate open = fresh turn / ASR session reset + normal feed; gate close =
    immediate finalize (no pause/settle wait; MY→EN discards if no voice).
    Overlay closes on session end / Stop (stdin EOF); each pipeline cleans up
    only its own overlay (Both's EN→MY `_run` never touches the MY→EN
    overlay). If the overlay helper fails to build/start, the leg falls back
    to normal always-listening (no gate). The panel is **draggable by its top
    bar** (three dots; 20 pt tall, full width; pressing the button area still
    records); the dragged position is saved to
    `<project>/.cache/ptt_window.json` (`PTT_POSITION_FILE` env, JSON
    `{"x","y"}` Cocoa coords) and restored on the next session (clamped to a
    connected screen; missing/invalid → default top-right).
14. **Write-to-talk window (separate text-field popup, MY→EN + Customize
    Models with mic source)**: Options checkbox
    `⌨️ Write-to-talk window (MY→EN / Customize — စာသားရိုက်ပြီး ပို့)` (`write`,
    default `False`, persisted in `.cache/ui_settings.json` alongside `ptt`;
    `on_toggle` input #22). Shown only when **Start is pressed** and the source
    is the **mic**: MY→EN (fixed / Customize MY→EN / Both's MY→EN leg) and
    Customize Models with any language pair (EN→MY-style pipeline). Fixed
    EN→MY and system-audio (BlackHole) sessions never open it. Both PTT and
    Write can be checked together (`PTT_MODE=both`: two independent windows);
    each alone gives `mode="ptt"` / `mode="write"`. The Write window is a
    separate always-on-top `KeyPanel` (`PTTWindow.swift`, 300×92, drag bar +
    single-line text field + checkbox `ဘာသာပြန်` + status label); Enter sends
    `say\t<0|1>\t<text>` (IME-safe) and focus stays in the field (Esc / click
    outside releases); checkbox default **ON** (ON = translate source→target
    then TTS; OFF = speak typed text as-is with the target TTS voice); status
    `⏳ …` then `✓ ပို့ပြီး` (ok) / `⚠️ မပို့ရ` (err). Python: `Session`
    creates `_typed_queue` (`queue.Queue(maxsize=8)`) when write is active,
    passes it to `run_pipeline`/`run_my_to_en(typed_queue=...)` and gives the
    overlay `on_text` → `Session._write_submit` → `submit_text` (whitespace
    collapsed, empty rejected, full queue drops oldest). The typed text
    bypasses ASR/VAD/gate/overlap de-dup/loop guard; `cli._handle_text` (and
    `my_pipeline` typed jobs) translate → TTS → subtitle window + stream +
    history; with TTS off / no audio outputs only subtitles + history. If the
    overlay helper fails to start, the session falls back to always-listening
    (no gate, no typed queue).     Position saved to
    `<project>/.cache/write_window.json` (`WRITE_POSITION_FILE`), checkbox
    state to `<project>/.cache/write_settings.json` (`WRITE_SETTINGS_FILE`).
    Text shortcuts ⌘A/⌘C/⌘V/⌘X/⌘Z work in the field: `AppDelegate.installMainMenu()`
    gives the accessory helper a minimal main menu with an Edit menu
    (Undo/Redo/Cut/Copy/Paste/Select All → responder chain), and
    `KeyPanel.performKeyEquivalent(with:)` maps those command keys directly
    to `selectAll:`/`copy:`/`paste:`/`cut:`/`undo:`/`redo:` on the field
    editor (needed because the app stays inactive / has no active menu bar
    while another app is frontmost; without it ⌘A and ⌘V were dropped).
    When Write is checked **without** PTT, the mic gate stays closed the whole
    session (no mic capture / ASR) — only typed text is sent; the status is
    `⌨️ Write — စာသားရိုက်ပြီး ပို့ · …`.

15. **🤖 My Robots (`robots`)**: chain = Burmese ASR → MY→EN translator →
    **Ollama LLM** (`POST {url}/api/chat`, `think=false`, `stream=false`,
    `options.temperature=0.7`) → EN→MY translator → Burmese TTS. The two
    translators are independent picks (same or different model types;
    `ROBOTS_TRANSLATORS = voxnexus/myanmar/mytranslation`); ASR
    `frecoco/raj/nara_sar`; TTS `howard/nara`. `RobotTranslator` replaces the
    translator inside `run_my_to_en` (returns the robot's Burmese reply so the
    pipeline's TTS speaks it); the pipeline emits `ROBOT-MY:` and `MY:` lines,
    `RobotTranslator` emits `ROBOT-EN:`. **Input is only PTT and/or
    Write-to-talk** — the session forces mic source, robots requires an active
    overlay (`RuntimeError` if neither PTT nor Write is on or the overlay
    helper fails → pipeline never runs ungated/always-listening); when Write
    is off PTT is forced on. Write window `✓ ဘာသာပြန်` ON = MY→EN translate
    then LLM; OFF = typed text sent as-is to the LLM (`translate_raw`, skips
    the inbound translator; the reply is still EN→MY translated unless it
    already contains Myanmar script). **Busy = ignore**: while a job runs
    (`on_job_start` → `on_job_end`) `_robot_busy` is True, `_ptt_press` and
    `submit_text` return without effect, the overlay is in `robot` state
    (`lock_busy=True` → helper ignores presses), status `🤖 ဖြေနေတယ် — ခဏစောင့်ပါ …`,
    then back to the waiting status. No audio outputs ticked = subtitles/boxes
    only (no TTS loaded). Conversation history lives in memory only (trimmed
    to `2*memory_turns` messages, `memory_turns` 0–12, capped at 20 when
    loading); `🧹 Robot မှတ်တမ်း ရှင်းရန်` clears boxes + history. **System
    prompt + 🎭 Role-play** (2026-12-23): two text fields — base System prompt
    (fallback `DEFAULT_PROMPT`, keeps English short TTS-friendly answers) and
    Role-play (character/scenario text, optional, max 4000 chars). Effective
    system message = `compose_system_prompt(prompt, roleplay)` = base +
    `"Role-play / character instructions ...:\n" + roleplay`; sent as the
    `system` message on **every** Start/turn. Both fields auto-save on
    `.change` and `.blur` (`on_robots_change` → `.cache/robots_models.json`,
    `roleplay` key) and are restored by `on_load_robots`; editing them while a
    session runs calls `Session.update_robot_prompt()` →
    `RobotTranslator.set_prompt()` so the next turn already uses the new text.
    `robots_note_markdown` shows `🎭 Role-play: …` (or `မထည့်ထားပါ`). Settings:
    `.cache/robots_models.json` / `.cache/robots_routing.json` saved on every
    change. Ollama errors are shown as `⚠️ …` lines in Burmese (connection
    refused, model not found → `ollama pull X`, HTTP error). Gradio wiring:
    `on_toggle` 31 inputs / 17 outputs, `direction.change` 22 outputs,
    `refresh` 17 outputs, `on_load_robots` 10 outputs.

16. **🎭 3D Avatar viewer (`avatar/`, `avatar.py`, `web.py` `/avatar*` + `/events`)**:
    a *dumb* viewer only — it never controls the pipeline and never captures
    audio/mic; all control stays in Gradio. **Robots-only state**: only
    `Session._robots` code paths call `avatar_state.update()` —
    `_ptt_press` → `listening` (ignored while busy), `_ptt_release` /
    `submit_text` / `_robot_started` → `thinking`, `_robot_finished` →
    `idle`, `add_line` `ROBOT-MY:` → `text`, `MY:` → `heard`,
    `clear_robot_history` → cleared, `Session.start()` →
    `reset(enabled=robots)`, `start_both()` and `_run_my2en` `finally` →
    `reset(enabled=False)`. Non-robots modes must not touch avatar state.
    **Hub always on in robots mode**: `_run_my2en` starts `StreamHub(mode=
    "my2en")` + `start_server` on `STREAM_PORT` (8765) when
    `"stream" in modes or robots`; `OSError` (port busy) is non-fatal (line
    `⚠️ Avatar/stream server မဖွင့်နိုင်ပါ …`, `hub=None`). In robots mode
    `Session.web_url = http://127.0.0.1:8765/avatar/` and `_web_markdown()`
    shows the avatar link; audio outputs (`speakers` / `stream`) still decide
    whether TTS loads — the avatar's lip-sync reads the same `/pcm` stream
    (`publish_hub`), so it animates whenever TTS audio is produced.
    **Lip-sync is silent**: the viewer computes RMS from `/pcm` in 40 ms
    frames, never plays audio, needs no AudioContext/autoplay gesture and no
    camera permission. **SSE**: `/events` sends the current snapshot on
    connect and every change; ends when `hub.closed` (session stop) and the
    viewer's EventSource reconnects. **Assets**: VRM models live only in
    `<workspace>/.cache/avatar/` (never committed — third-party model
    licenses); `/avatar-assets/` only serves plain file names with allowed
    suffixes; `/avatar/` only serves files inside `avatar/dist` (path
    traversal → 404). `avatar/dist` is built by `run.sh` (skipped without
    `npm`; `/avatar/` then returns a 503 build-hint page). Tests:
    `tests/test_avatar.py` (12) + robots test that the hub/server starts.

## 5. Run / test commands

From `myanmar-live-translator/` (recommended single command):

```bash
./start.sh                                      # one command → GUI (no flags needed)
./start.sh --direction my2en                    # any CLI flag → CLI mode
./start.sh --setup                              # first-time venv + packages
```

Lower-level equivalents:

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

Tests (clean env; **311 pass** in ~24 s):

```bash
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_<fresh>
# then: rm -rf .pytest_tmp_<fresh>
```

GUI server in agent environment (background task, clean env, no `nohup &`):

```bash
cd myanmar-live-translator && env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 HF_HOME="$PWD/../.cache/huggingface" ./run.sh --gui
# readiness:
curl -s --retry 40 --retry-delay 1 --retry-connrefused -o /dev/null -w "gui=%{http_code}\n" http://127.0.0.1:7860/
# smoke: gradio_client Client("http://127.0.0.1:7860/").predict(api_name="/on_load_custom")
```

Avatar viewer dev/build (from `myanmar-live-translator/avatar/`):
`npm install` then `npm run build` (dist → served at `:8765/avatar/` when a
session is running); `npm run dev` → `http://localhost:5173/avatar/` proxying
`/events`, `/pcm`, `/avatar-config`, `/avatar-assets`, `/avatar-upload` to `:8765`.

The server task running in the current agent session is `k2xKiI` (started
2026-12-23 with the avatar viewer routes; previous tasks: `Fbbc5S` My Robots
Role-play, `nJ1cQi`
My Robots, `LqgzXx`, `255Le1`
Write-to-talk window, `m0zSfl` draggable
PTT panel, `k64rOB` Customize PTT, `p3EzkV` Nara SAR latency fix, `Sbgi3n`,
`AaMQyB`, `CmamEY` after the `on_direction_change` wiring fix, `zkU8gA`
crashed once with exit 139 right after loading Howard TTS — could not be
reproduced on restart, see gotchas).
Background tasks do not survive the session; restart as above if the GUI is
unreachable.

## 6. Recent changes (newest first)

- **2026-12-23 — Avatar model picker UI + GUI selector + `.vrm` upload
  (uncommitted)**: fresh checkouts have no `.vrm` (models are never bundled),
  so the viewer can now add and switch models itself. `avatar.py`:
  `avatar_model_file()` (`.cache/avatar_model.json` next to `.cache/avatar/`),
  `load_avatar_model_choice()` / `save_avatar_model_choice(name)`,
  `avatar_model_names()`, `add_avatar_model(filename, data, overwrite=False)`
  + `AvatarUploadError(code, message)` — rejects separators/dotfiles/empty
  names (`bad_name`), non-`.vrm` (`bad_type`), non-`glTF` bytes (`bad_data`),
  empty (`empty`), >300 MB (`too_large`), existing without overwrite
  (`exists`); writes atomically; `avatar_config()` priority is now
  GUI-saved choice → `AVATAR_MODEL` env → `default.vrm` → first sorted.
  `web.py`: `POST /avatar-upload?name=<file.vrm>[&overwrite=1]` raw body
  (400/409/413/500 JSON `{ok:false, code, error}`, success
  `{ok:true, name, url, config}`), `_json_status()`. `gui.py`: robots
  accordion gained `🎭 Avatar model` dropdown (`.cache/avatar/*.vrm`,
  `allow_custom_value=False`) + `🔄 ဖိုင်စာရင်း ပြန်စစ်` button + hint;
  `on_avatar_model_change()` saves the choice, `on_refresh_avatar_models()`
  rescans; `on_load_robots()` 10 → **11** outputs (dropdown last),
  `demo.load` updated. Viewer: `store.js` settings `{subtitles, model}`
  (string-or-null for `model`), `src/models.js` (`fetchConfig`,
  `uploadModel`), new `src/components/ModelPicker.jsx` (select + upload
  button + ✅/⚠️ message, 409 → `window.confirm` → overwrite), `Settings.jsx`
  takes `{config, onConfig}` and renders the picker, `App.jsx` reloads config
  after upload, picks `?model=` → browser `settings.model` → server
  `config.name`, remounts `<Avatar key={modelUrl}>`, empty-state overlay now
  explains the missing model and embeds the picker/upload; CSS for
  `.model-*`, `.settings-divider`, `.overlay-model`. Tests 307 → **311
  pass** (+ `test_avatar_config_saved_choice_beats_env_and_default`,
  `test_add_avatar_model_validates_and_stores`,
  `test_avatar_upload_http_route`, `test_avatar_model_handlers_save_and_refresh`;
  `test_load_robots_restores_saved_selection` 11 outputs). Live (Playwright
  against a temp server with an empty assets dir): empty overlay → bad file
  shows ⚠️ → real 20 MB `.vrm` upload stores + loads (metaVersion 1) →
  second model on disk appears in ⚙️ Settings select → switch to VRM 0.x
  model (metaVersion 0), saved in `localStorage`, persists after reload;
  screenshots `20_empty_state.png`, `21_after_upload.png`,
  `22_settings_model_picker.png`, `23_switched_model.png`. GUI restarted
  (task `y91DqO`, 7860 OK; `on_load_robots` via gradio_client → 11 outputs,
  dropdown lists both `.vrm` files). `.cache` JSONs untouched; no
  `.cache/avatar_model.json` created yet. **Not committed/pushed yet.**

- **2026-12-23 — Procedural hand gestures in the avatar viewer (uncommitted,
  code only — no `.vrma` files needed)**: `avatar/src/components/Avatar.jsx`
  arm block rewritten around the forearm Z hinge (`leftLowerArm` /
  `rightLowerArm`, `leftElbowZ` / `rightElbowZ`) because the elbow X rotation
  only twists the arm. Gestures blended over the relaxed + emotion arm pose
  with damped weights (`thinkW`, `talkW`, `waveW`; VRM 0.x `sign` applied):
  **wave** — right arm raised beside the head for `WAVE_SEC = 2.0` s when the
  session starts (`store.enabled` false → true), forearm swings with
  `sin(waveT * 13.5)`, `rightHand` X `1.5` rad turns the palm toward the
  camera; **think** — while `mode === "thinking" && !speakingNow`, right hand
  up to the chin/cheek (`rZ 0.8, rY 1.4, rElbowZ -2.7`); **talk** — while
  `speakingNow`, both hands forward at belly height (`lZ -1.2, rZ 1.2`,
  `lY/rY ∓1.4`, `lElbowZ 2.0, rElbowZ -2.0`) beating with `talkBeat`
  (speech level); **listening** keeps the existing slow head nod. Angles
  solved against the actual rig via browser FK (new debug handle
  `window.__avatarVrm` alongside `window.__avatarPose`). `avatar/dist`
  rebuilt (`index-Bl729jjn.js`, 1.31 MB). Playwright checks: thinking
  (hand at chin), speaking (both palms forward), wave (open palm waving),
  happy/sad/listening unchanged, VRM 0.x model also poses correctly; 0 console
  errors. Python tests **307 pass** (JS-only change). **Not committed/pushed
  yet.**

- **2026-12-23 — Robots: no floating subtitle window + avatar emotion body
  language (uncommitted)**: (1) robot mode forces `show_window=False`
  (`on_toggle` robots branch, `Session.start` robots branch, `_run_my2en`
  robots branch) and the *Floating subtitle window* checkbox is hidden while
  the direction is `robots` (`on_direction_change` 22 → **23** outputs;
  `direction.change` wiring updated; `test_gui.py`/`test_robots.py` counts
  updated to 23, robots tests assert `args[5] is False` and the checkbox
  update visible `False`/`True`). (2) `avatar/src/components/Avatar.jsx`:
  `EMO_BODY` table — per-emotion head/torso/arm offsets (`happy`: slight
  tilt-up + bob, arms a bit open; `sad`: head down, slumped shoulders, arms
  tucked, elbows bent, slow sway; `angry`: head forward, tense shoulders,
  faint tremble; `surprised`: head up/back, arms open; `relaxed`: soft tilt
  + sway) weighted by the damped expression values so mood changes blend;
  `emoNeckX/Y/Z`, `emoChestX`, `emoSpineX` are added on top of the
  listening/thinking/speaking pose; `emoArmOpen` / `emoElbow` adjust the
  relaxed-arm targets (VRM 0.x `sign` still applied). `avatar/dist` rebuilt
  (`npm run build`, 1.31 MB JS / 360 KB gzip). Tests **307 pass**; `.cache`
  JSONs verified unchanged; GUI server restarted with the new code.
  **Not committed/pushed yet.**

- **2026-12-23 — 🤖 LLM mood tag → avatar facial expression (uncommitted)**:
  the robot now shows emotion on the 3D avatar. `robots.py` gained
  `MOOD_INSTRUCTION` (always appended by `compose_system_prompt`, so existing
  saved prompts need no edit), `extract_mood()` (strips `[mood:happy]` /
  `[[mood: happy]]` / `(mood=happy)` tags; last valid emotion wins, else
  `neutral`) and `RobotTranslator(on_mood=..., last_mood)`; the reply is
  cleaned before `ROBOT-EN:` / history / EN→MY translation / TTS (a tag-only
  reply is rejected with a warning). `gui.py`: `_robot_mood()` →
  `avatar_state.update(emotion=...)` (robots only, passed as `on_mood` to
  `RobotTranslator`); `_ptt_press` / `_ptt_release` / `submit_text` /
  `_robot_started` reset the emotion to `neutral` for the new turn (the reply
  mood stays while idle). Viewer unchanged — `Avatar.jsx` already blends the
  `happy/sad/angry/surprised/relaxed` VRM expressions from `store.emotion`.
  Tests 303 → **307 pass** (+ `test_compose_system_prompt_mood_instruction_lists_emotions`,
  `test_extract_mood_parses_and_strips_tags`,
  `test_robot_translator_mood_tag_sets_emotion_and_is_stripped`,
  `test_robot_translator_tag_only_reply_is_rejected`; mood assertions added to
  the avatar session-hook tests and the robots `_run_my2en` test). Live:
  `bonsai-2:4b` followed the instruction ("… [mood:happy]" / "… [mood:sad]")
  and the full `RobotTranslator` chain fired `on_mood("happy")` with clean
  `ROBOT-EN` / history. **Not committed/pushed yet.**

- **2026-12-23 — 🎭 3D Avatar viewer for My Robots (committed)**: new
  `avatar/` Vite app (React 19 + R3F 9 + three-vrm 3.x + zustand, no
  drei/leva/Tailwind/MediaPipe; built dist ~1.31 MB JS / 359 KB gzip, not in
  git) + `avatar.py` (`avatar_state` SSE bridge, model discovery) + `web.py`
  routes `/avatar` → `/avatar/` (static dist), `/avatar-config`,
  `/avatar-assets/<file>` (`.cache/avatar`), `/events` (SSE) + `gui.py`
  hooks (robots-only state transitions, hub/server always started in robots
  mode on 8765, `web_url = http://127.0.0.1:8765/avatar/`, avatar
  `_web_markdown`) + `run.sh` auto-build (npm install/build when dist missing
  or older than sources) + `.gitignore` (`avatar/node_modules`, `avatar/dist`).
  Viewer: VRM load with `VRMLoaderPlugin` + `rotateVRM0` + auto head framing,
  silent lip-sync from `/pcm` (40 ms RMS frames on a performance clock,
  visemes aa/oh/ee/ih/ou at 8 syllables/s, attack/release damping), random
  blink, emotion presets, breathing + listening/thinking/speaking poses on
  normalized bones, relaxed arms (VRM 0.x sign flip), heard/reply bubble
  (Myanmar font), status pill + SSE live indicator. **2026-12-23 follow-up:
  AI reply moved to a subtitle-style bottom caption bar** (`Bubble.jsx`:
  `.caption-wrap` at `bottom: 0` with a `🤖 AI` badge chip, `caption-text`
  `clamp(19px, 2.6vw, 27px)`, max-height 34vh with hidden scroll; the heard
  line became a small single-line pill above it; keyed on text for a
  slide-in animation; responsive under 560 px). **Subtitle setting**: top-right
  ⚙️ button opens a small settings panel with a switch "💬 စာတန်း · Show
  subtitles" (default OFF → `Bubble` renders nothing); state lives in
  `store.settings.subtitles` and persists to `localStorage` under
  `avatar_settings_v1`; `Settings.jsx` added to `App.jsx`. `run.sh` builds the
  viewer automatically; `tests/test_avatar.py` (12 tests: state, config,
  static/assets/traversal, redirect, SSE stream + hub close, session hooks,
  non-robots isolation, start enabled flag, markdown); `_patch_robot_session`
  in `test_robots.py` now stubs `gui.start_server` and asserts the hub/server
  starts with `modes=[]` and `web_url` is the avatar URL. Tests 291 → **303
  pass**. Live-tested in a real browser against a standalone `web.py` server
  on 8765 (two VRM models: VRM 1.0 `3636451243928341470.vrm` and VRM 0.x
  `3859814441197244330.vrm`, copied into `.cache/avatar/` for testing only):
  page loads, SSE state changes (listening/thinking/speaking/idle), bubble
  text, `window.__avatarLevel` up to 1.0 during audio, mouth visibly open in
  screenshots, no console errors. Committed/pushed 2026-12-23. Note: `avatar.py`
  `PROJECT_ROOT` is the workspace root (`parents[3]`, `.cache` lives there)
  and `REPO_ROOT` (`parents[2]`) is the repo root where `avatar/` lives.

- **2026-12-23 — My Robots 🎭 Role-play / System prompt field**: added a
  dedicated **Role-play** textbox (`robots_roleplay`, placeholder example)
  under the System prompt textbox in the robots accordion; the effective
  system message = base System prompt + role-play block
  (`robots.compose_system_prompt`, sent on every Start/turn). Both fields
  auto-save on change/blur to `.cache/robots_models.json` (`prompt`,
  `roleplay`), restore on page load (`on_load_robots` 10 outputs), and edits
  during a running session apply to the next robot turn
  (`Session.update_robot_prompt` → `RobotTranslator.set_prompt`). Note line
  shows the active role-play. Wiring: `on_toggle` 31 inputs, `on_robots_change`
  9 inputs, `.blur` handlers on both text fields. Tests +4 → **291 pass**
  (role-play compose, live set_prompt, session update, handler save+update).
  Live: Ollama `bonsai-2:4b` with base+doctor role-play answered in character;
  GUI server restarted (`Fbbc5S`), `/on_load_robots` 10 updates,
  `/on_robots_change` saves roleplay. Docs updated. Committed/pushed 2026-12-23.

- **2026-12-23 — 🤖 My Robots mode (committed)**: new Direction option
  `🤖 My Robots (မြန်မာပြော → AI ဖြေ)` beside Both Customize. Chain:
  Burmese ASR → MY→EN translator → **Ollama** (URL + model + system prompt +
  memory turns, `think=false`) → EN→MY translator → Burmese TTS. New files
  `ollama_client.py` (stdlib HTTP client, think-off with retry, model list,
  URL normalization) and `robots.py` (`RobotTranslator` with `translate` /
  `translate_raw`, history, warm_burmese, metrics stages); `my_pipeline.py`
  gained `on_job_start`/`on_job_end` and raw typed jobs (`translate_raw`);
  `gui.py` gained the robots accordion, 3 robot boxes + clear button,
  settings (`robots_models.json`/`robots_routing.json`), `Session` robots
  path (`_robot_started`/`_robot_finished`, busy gating, forced PTT/Write
  overlay, `overlay.lock_busy`); `PTTWindow.swift` gained the persistent
  `robot` state (rebuild `.cache/bin/PTTWindow`); `ui.py` sets
  `PTT_LOCK_BUSY=1`. Busy while answering → PTT/typed input ignored (v1).
  Tests: new `tests/test_robots.py` (27), updated wiring counts in
  `test_gui.py`/`test_metrics.py`; total **287 pass**. Docs updated
  (PROJECT_STATE, README.md, README.en.md, MODELS_USAGE.md, GUI_GUIDE.md,
  AGENTS.md). Committed/pushed 2026-12-23.

- **2026-12-21 — Public-release prep**: docs rewritten for a public repo
  (README.md/README.en.md project-status notes, `MODELS.md` clone step no
  longer asks for `gh auth login`, PROJECT_STATE wording), GitHub description
  + topics updated via `gh repo edit`; user flips visibility to public in
  GitHub settings themselves (repo flipped to **public** 2026-12-21 via
  `gh repo edit --visibility public`). Added `docs/screenshot.png` (Web GUI)
  to both READMEs. Tests 260 pass.

- **2026-12-21 — Renamed to Myanmar Live Translator**: `live_subtitle` /
  `live-subtitle` → **Myanmar Live Translator** / `myanmar-live-translator`.
  GitHub repo renamed (`kowinhtike/live_subtitle` →
  `kowinhtike/myanmar-live-translator`, public; old URL redirects), local
  folder `myanmar-live-translator/`, Python package `src/live_subtitle/` →
  `src/myanmar_live_translator/` (imports, `-m`, `run.sh`, `pyproject.toml`
  name + script `myanmar-live-translator`), launcher symlinks `live` +
  `myanmar-live-translator` (old `live-subtitle` symlink removed), GUI
  title/header + README/AGENTS/PROJECT_STATE/CONTRIBUTING/GUI_GUIDE/MODELS/
  SECURITY titles updated, `tests/test_gui.py` header assertion updated.
  Also added the **Use cases** section (README.md near the top, README.en.md
  before Features, GUI accordion `🎯 Use cases` closed by default) covering
  language learners, video creators, international communication,
  education/family/children (kids watching international videos with Burmese
  subtitles + voice), accessibility, work, privacy/offline. Tests 260 pass.

- **2026-12-21 — Support / "tea shop" link (optional donations)**: added
  `https://donate-win.netlify.app/` (Myanmar payment methods, may need a VPN;
  completely optional — app stays free under MIT) to: `README.md`
  (`## ☕ လက်ဖက်ရည်တိုက်ရန် (Support)` at the end), `README.en.md`
  (`## Support` before Docs map), `CONTRIBUTING.md` (`## Support`), a static
  footer   `gr.Markdown` at the very top of the GUI (right under the title,
  before `help_btn`; not wired to any handler) + a second line with the
  author's links (GitHub / TikTok / YouTube / Facebook / Telegram) + a
  `🎯 ဘယ်လိုနေရာတွေမှာ သုံးလို့ရလဲ — Use cases` accordion (`USE_CASES_MD`,
  closed by default; README.md has the same section near the top right after
  the project-status note, README.en.md before Features); a bottom
  `gr.Accordion("📚 Models & Credits — ကိုးကားချက်များ", open=True)` with the
  `MODELS_CREDIT_MD` table (every model → usage, creator / HF reference link,
  license; plus a "Built with" library line), and `.github/FUNDING.yml`
  (`custom:` URL → GitHub Sponsor button,
  shown once the repo is public). Developer credit **Win Htike** added in the
  READMEs, GUI footer, `CONTRIBUTING.md`, `pyproject.toml` (`authors`) and
  `LICENSE` (`Copyright (c) 2026 Win Htike`, `MODELS_USAGE.md` §6 too).
  Author credit line added to READMEs / CONTRIBUTING / GUI credits:
  "Author & Maintainer: Win Htike · Code written with AI assistance
  (WorkBuddy AI — mainly DeepSeek-V4.1-Flash-1214, ~80%, and Hy4 Flash) —
  idea, design decisions, testing and maintenance by Win Htike · built over
  4 days." No behaviour change; tests still 260.

- **2026-12-21 — Write-to-talk text shortcuts fix (⌘A / ⌘V / ⌘C / ⌘X)**:
  user reported ⌘A (select all) and ⌘V (paste) did nothing in the Write-to-talk
  field. Cause: the helper is an accessory app whose panel is a non-activating
  `KeyPanel`; with no main menu there is no Edit menu to turn command-key
  equivalents into `selectAll:`/`paste:` actions for the field editor.
  `tools/PTTWindow.swift`: `AppDelegate.installMainMenu()` installs a minimal
  `NSApp.mainMenu` (app menu with Quit; Edit menu with Undo/Redo/Cut/Copy/
  Paste/Select All, target nil → first responder, standard ⌘ key equivalents),
  and `KeyPanel.performKeyEquivalent(with:)` maps ⌘A/⌘C/⌘V/⌘X/⌘Z (⇧⌘Z redo)
  straight to `NSApp.sendAction(...)` when the first responder is the field
  editor, returning false otherwise so normal typing is untouched. Binary
  rebuilt (`swiftc -O` → `.cache/bin/PTTWindow`; picked up on the next Start,
  no GUI restart needed). Verified with synthetic HID events on a real helper
  window (inactive app, field clicked): before fix typing `abc` + ⌘V + Enter
  sent `say 1 abc` (paste ignored); after fix `abc` + ⌘V → `abcPASTED-TEXT`,
  `xyz` + ⌘A + ⌘V → `PASTED-TEXT`, `hello` + ⌘A + typing → replaced,
  `copy-me` + ⌘A + ⌘C + ⌫ + ⌘V → `copy-me`, `cutme` + ⌘A + ⌘X + ⌘V×2 →
  `cutmecutme`. No Python change; tests still 260. Committed/pushed as
  `6604871`.

- **2026-12-21 — Write-to-talk window (typed-text popup, PTT + Write
  combinable)**: added the second overlay mode on top of Push-to-talk.
  `tools/PTTWindow.swift`: `PTT_MODE` env (`ptt` | `write` | `both`) selects
  which windows open; new `KeyPanel` (NSPanel subclass that can become key
  without activating the app) write window 300×92 — 20 pt `DragBar`, single-line
  `NSTextField` (placeholder `စာသားရိုက်ပါ… (Enter = ပို့)`), checkbox
  `ဘာသာပြန်` (default ON, state saved `{"translate": bool}` to
  `WRITE_SETTINGS_FILE`), right-aligned status label (`⏳ …` on send,
  `✓ ပို့ပြီး` on `ok` 1.8 s, `⚠️ မပို့ရ` on `err` 2.2 s); Enter sends
  `say\t<0|1>\t<text>` only when `!textView.hasMarkedText()` (Burmese/Thai IME
  safe), focus stays in the field (Esc / clicking outside releases); separate
  position memory `{"x","y"}` in `WRITE_POSITION_FILE`. `ui.py`: `PTTOverlay`
  takes `on_text(text, translate) -> bool` + `mode`; parses `say` lines, calls
  `on_text`, answers `ok`/`err` via `set_state`; passes `PTT_MODE`,
  `WRITE_POSITION_FILE` (`WRITE_POSITION_PATH` = `.cache/write_window.json`),
  `WRITE_SETTINGS_FILE` (`WRITE_SETTINGS_PATH` = `.cache/write_settings.json`).
  `cli.py`: `run(typed_queue=...)` starts a `typed-text` daemon thread +
  `translator_lock`; new `_handle_text(text, translate, ...)` — no ASR/VAD/gate/
  de-dup; translate=False emits `target_code: text`, shows window and submits
  TTS as-is; translate=True emits source, translates, warms Burmese, emits
  target, shows window + TTS. `my_pipeline.py`: `run_my_to_en(typed_queue=...)`
  drains `(text, translate)` tuples in a `typed-text` thread → `put_job((
  text, "", True))` or `put_job(("", text, True))`; `typed=True` jobs skip
  `collapse_repetitions`. `gui.py`: `load/save_ui_settings` now
  `{"ptt": bool, "write": bool}`; Options checkbox #22
  `⌨️ Write-to-talk window (MY→EN / Customize — စာသားရိုက်ပြီး ပို့)`; `start`/
  `start_both`/`_run`/`_run_my2en` take `write=`; overlay mode `ptt`/`write`/
  `both`; `_typed_queue` (`queue.Queue(maxsize=8)`), `Session.submit_text`
  (whitespace collapse, empty rejected, full → drop oldest), `Session._write_submit`
  (status `⏳` then back to `⌨️ Write — စာသားရိုက်ပြီး ပို့` after 3 s);
  write-only sessions keep the mic gate closed (no capture/ASR); overlay
  failure falls back to always-listening (no typed queue). Help/notes/guides
  updated (PROJECT_STATE, GUI_GUIDE, README.md, README.en.md). Tests 239 →
  **260** (cli typed translate ON/OFF/repeat + `_handle_text`; my_pipeline
  typed translate ON/OFF/loop-guard bypass; `PTTOverlay` `say` parsing +
  ok/err + mode/write env; gui start/start_both flag routing, `_run`/`_run_my2en`
  write-only + both overlay mode + failure fallback, `submit_text`/
  `_write_submit`, `on_toggle` write persistence). Live smoke (task `255Le1`):
  custom + mic + write (no PTT) → status `⌨️ Write — စာသားရိုက်ပြီး ပို့ ·
  Microphone → English`, helper `PTTWindow` alive with the 300×92 write window
  (screenshot: drag bar dots, placeholder, checked `ဘာသာပြန်`), Stop clean
  (process exits); real-model check (`run_my_to_en` + MyanmarTranslator):
  typed `မင်္ဂလာပါ။` translate ON → `EN: Greetings.`, typed English with
  translate OFF → emitted as-is, 0.2 s, ASR never called. Saved settings
  restored. Committed/pushed as `6604871` (with the overlay Edit-shortcut fix).

- **2026-12-20 — Draggable push-to-talk panel**: the PTT popup is no longer
  fixed top-right. `tools/PTTWindow.swift`: panel is now 244×68 with a 20 pt
  full-width top drag bar (`DragBar` NSView, three centered dots, open-hand
  cursor, tooltip) that calls `window.performDrag(with:)`; the button below
  (244−16 × 40) still records on press/release. Old `DragView`/grip removed;
  `window.isMovable = true` kept. Position persistence: `AppDelegate` reads
  `PTT_POSITION_FILE` (env set by `PTTOverlay` to `ui.PTT_POSITION_PATH` =
  `<project>/.cache/ptt_window.json`), restores `{"x","y"}` if it intersects
  a connected screen (clamped inside that screen's visibleFrame, otherwise
  default top-right), and saves on `windowDidMove` (0.25 s debounce). `ui.py`:
  new `PTT_POSITION_PATH`, env passed in `PTTOverlay.start()`. Binary rebuilt
  (`swiftc -O`). Tests 238 → **239** (overlay passes position-file env).
  Verified: compiled helper launched with saved position renders at that spot
  (screenshot); live GUI smoke (`m0zSfl`) custom+mic+PTT → panel shows
  top-right with top bar dots + button, process alive, Stop clean; saved
  settings restored. Docs updated. Pushed as `d319b92`.

- **2026-12-20 — Push-to-talk overlay for Customize Models**: the hold-to-talk
  popup now also works in Customize Models whenever Source = Microphone (any
  input/output language, both pipeline flavours). `Session.start()` sets
  `use_ptt = ptt and source_kind == "mic" and (effective == "my2en" or custom)`
  (custom MY→EN already went through `_run_my2en`; fixed EN→MY stays
  always-listening). `Session._run` (Customize EN→MY-style pipeline) starts
  `PTTOverlay` with label `Mic … → <target>`, uses
  `UtteranceChunker(min_seconds=0.2)` for short PTT words, sets status
  `🎤 PTT — ဖိထားပြီး ပြောပါ · …`, passes `gate=self._ptt_gate` to
  `run_pipeline`, and closes/clears only its own overlay in `finally` (never
  touches Both's MY→EN overlay). `cli.run()` gained `gate=` (Event/callable):
  closed gate drops frames before VAD/ASR; press resets chunker + overlap
  de-dup state (fresh turn); held audio is buffered and flushed immediately
  on release (no silence wait); >4 s holds still emit per `chunk_max`;
  `UtteranceChunker.reset()` added. Checkbox label updated to
  `🎤 Push-to-talk overlay (MY→EN / Customize — ဖိထားမှ ဖမ်း)` (default off,
  saved in `.cache/ui_settings.json`; works only when checked + Start pressed).
  Customize/Both notes + Setup guide updated. Tests 231 → **238** (VAD reset;
  `run(gate=...)` closed-drop/release-finalize/fresh-turn/no-decode;
  `start()` custom-mic PTT flag matrix; `_run` custom EN→MY overlay + gate +
  short-word min_seconds; fixed EN→MY ignores PTT). Live smoke (`k64rOB`):
  `/on_toggle` custom + mic + qwen3 + ptt → status
  `🎤 PTT — ဖိထားပြီး ပြောပါ · Microphone`, Stop clean; saved settings
  restored afterwards. Docs updated. Pushed as `d319b92`.

- **2026-12-19 — Nara SAR latency fix without mid-speech emission
  (background partial decode + own pause)**: `NaraSarASR` now re-decodes the
  growing buffer in a background worker thread (`feed()` returns immediately,
  partial text updates asynchronously for display only; `stable_text` stays
  `""`, `emit_while_speaking=False`, so no duplicate audio / vanishing
  subtitles), stretches the next partial to `max(1.0, last_decode_sec*2.5)`,
  defaults to `threads=4` (decode ~25–30% faster: 9.5 s → 0.71 s, 3 s →
  0.22 s) and declares `pause_sec=0.6`, `finalize_on_pause=True`.
  `my_pipeline.run_my_to_en()` honors `asr.pause_sec` (was fixed 0.8 s) and
  `asr.finalize_on_pause` (finalize at a VAD pause even if no partial text
  exists yet — previously a short utterance with Nara SAR's 2 s partial
  interval waited for the first decode before it could finalize).
  `finish_utterance()` waits for any in-flight partial then decodes the full
  buffer; a generation counter drops stale results. Tests 228 → **231**
  (background non-blocking feed + finish waits, adaptive interval,
  finalize-on-pause without partial text). Real-time paced simulation: 4
  sentences separated by ~1 s pauses → translated 0.25–0.3 s after each
  sentence ends (no duplicates); 5 s continuous speech → translated 1.25 s
  after speech end (0.6 s pause + ~0.4 s decode + pipeline), 2 unique
  sentences. GUI restarted as task `p3EzkV`.

- **2026-12-19 — reverted Nara SAR streaming emission (duplicate audio /
  missing subtitles)**: exposing Nara SAR partial decodes as `stable_text`
  (`emit_while_speaking=True`) made the segmenter cut sentences from partial
  decodes, but Nara SAR partial decodes are **not prefix-stable** — the next
  decode rewrites earlier words/spacing, `StreamingSegmenter.update` trimmed
  `spoken` back to the common prefix and re-emitted the same sentence (TTS
  spoke twice) while `on_partial(segmenter.pending(text))` showed only the
  tail/empty (subtitles disappeared). Reverted `nara_sar_asr.py` to
  `emit_while_speaking=False`, `stable_text=""`, `decode_interval=2.0` (no
  adaptive step), `my_pipeline.py` to plain `StreamingSegmenter()`, and the
  tests to the pre-change set; **228 passed**. GUI restarted as task
  `Sbgi3n`. Latency ideas that keep final-only emission are under discussion
  (shorter pause for Nara SAR, non-blocking partial decode, faster final
  decode) — do not re-enable partial emission without prefix-stability.

- **2026-12-19 — fix `on_direction_change` wiring + GUI crash restart**:
  `direction.change(...)` outputs list had only 17 components while the
  handler returns 19 (missing `single_boxes_row`, `both_boxes_row`) — Gradio
  logged `returned too many output values (needed: 17, returned: 19)` and
  silently dropped the last two updates, so the single vs Both box rows
  did not toggle on direction change. Added the two rows to the wiring and
  a regression test (`test_direction_change_wiring_matches_handler_outputs`,
  tests 227 → **228**). Restarted GUI (task `CmamEY`); no more Gradio
  warnings; EN→MY (Howard) start smoke-tested OK both fresh and after a
  Nara SAR session in the same process.

- **2026-12-19 — Nara SAR ASR option (MY→EN / Customize / Both)**: new
  `nara_sar_asr.py` wrapping `YeeNyunn/nara-sar` (325M omniASR-CTC fine-tune;
  INT8 ONNX acoustic ~366 MB + 84 MB character LM + beam decoder; Burmese,
  English, mixed). Utterance-level: buffers audio, optional partial decode
  every 2 s for live display, `finish_utterance()` decodes the complete
  utterance at pause (`settle_sec=0.0`, `emit_while_speaking=False`);
  trailing-silence trim before decode (avoids stray final syllable, faster);
  `NARA_SAR_MODEL` env override. `make_my_asr('nara_sar')` / `MY_ASR=nara_sar`.
  GUI id `nara_sar` (label `Nara SAR — မြန်မာ + English (ONNX CPU)`, short
  name `Nara SAR (ONNX)`) in ASR choices for input `my`/`en`, Customize,
  Both MY→EN (`BOTH_MY_ASR`), CLI env. Model files downloaded to
  `.cache/models/nara-sar` (INT8 ONNX, not the 1.3 GB fp32/torch copies).
  Benchmark (M4, 2 threads): 3.1 s Burmese clip → 0.32–0.42 s decode;
  5.6 s English clip → 0.6–0.7 s final decode, partial decodes every 2 s
  add ~0.6 s total feed blocking. Tests 221 → **227** (wrapper streaming/
  reset, helpers, factory, real-model decode, GUI choices/notes). Live
  smoke (`zkU8gA`): `/on_load_custom` ASR choices `[frecoco, raj, nara_sar]`,
  Customize MY→EN with `nara_sar` starts and reaches PTT listening status,
  Stop clean; saved custom settings restored to `raj` afterwards.

- **2026-12-19 — Push-to-talk overlay (hold-to-talk, top-right)**: new
  `tools/PTTWindow.swift` + `PTTOverlay` in `ui.py` (prints `down`/`up`,
  accepts `idle`/`busy`/`quit`, top-right floating non-activating panel);
  `run_my_to_en(gate=...)` gate logic; `Session._ptt_gate`,
  `_ptt_press`/`_ptt_release`, `set_leg_status`, `ptt` flag on
  `start`/`start_both`/`_run`/`_run_my2en`; Options checkbox `ptt_overlay`
  (persisted `.cache/ui_settings.json`, `on_toggle` 21 inputs); Help text
  updated. Fixed argument-order bug where `use_ptt` landed in `window_offset`
  of `_run`. Tests 208 → **221** (pipeline gate: closed drops frames, release
  finalizes immediately, long pause while held waits for release, no-voice
  release discards; overlay callback/state tests; GUI settings + session PTT
  tests). Live smoke (`mK2ozj`): overlay appears top-right; simulated
  mouse press/release → status `● ဖမ်းနေတယ်` → `⏳ ဘာသာပြန်နေတယ်` →
  `🎤 PTT — ဖိထားပြီး ပြောပါ`; ambient audio while not held ignored (0
  history lines); held playback of `my2en_demo.wav` into BlackHole 2ch →
  `MY:` + `EN:` lines; Stop → overlay process closed, status `ရပ်ထားတယ်`.

- **2026-12-19 — short `live` command**: `start.sh` gained `--install`
  (symlinks `live` and `myanmar-live-translator` into the first writable dir among
  `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`) and `--uninstall`
  (removes only symlinks pointing at this script). Installed on this machine
  at `~/.local/bin/live` → `start.sh`; `live --help` / `live --list-devices`
  verified from `/tmp`. Tests 205 → **208** (`test_launcher.py`: install
  creates + runs symlink, uninstall removes, foreign file untouched).

- **2026-12-19 — Help toggle (decluttered UI)**: removed every inline `info=`
  help string and shortened component labels; moved the intro Markdown,
  `mode_note` and `SETUP_GUIDE` accordion into a hidden `help_group` column
  toggled by a small top button (`help_btn`), with hidden
  `help_open = gr.Checkbox` state and `on_help_toggle`. Tests 204 → **205**
  (`test_usage_text_is_hidden_behind_help_toggle`); live `/on_help_toggle`
  verified via `gradio_client` (`predict(False)` → `True`, `predict(True)` →
  `False`); served config shows the help column hidden and the button label.

- **2026-12-19 — Both mode: two box pairs + two floating windows**: the
  GUI hides the single English/မြန်မာ pair in Both mode and shows two pairs
  (EN→MY = other person: English → Burmese; MY→EN = me: Burmese → English);
  Session tracks `both_en_src`/`both_my_out`/`both_my_src`/`both_en_out`
  (partials per leg too). With Floating subtitle window on, Both opens two
  SubtitleWindow helpers — EN→MY default position, MY→EN offset (0, 300) via
  new `SUBTITLE_WINDOW_OFFSET` env in `SubtitleWindow.swift` and
  `SubtitleWindow(offset=...)` in `ui.py`. Also added the EN→MY ASR dropdown
  (`both_en_asr`, currently `qwen3` only). Tests 201 → **204**; smoke: two
  windows alive while Both runs (pgrep = 2 → 0 after stop), EN→MY pair filled
  from a BlackHole test clip.
- **2026-12-19 — Both Customize mode (parallel EN→MY + MY→EN)**: new `both`
  direction in the GUI with its own accordion (EN→MY translator/TTS, MY→EN
  ASR/translator/TTS; defaults Qwen3 + MyTranslation-300M + Nara and
  freococo + MyanmarTranslator-210M-Pro + Kokoro). `Session.start_both()` /
  `_run_both()` spawn one thread per leg with separate translator/TTS
  instances; mic/speaker/virtual pickers selectable, saved to
  `.cache/both_models.json` / `.cache/both_routing.json`; EN→MY ASR is also
  a dropdown (currently only `qwen3`; `on_toggle` 20 inputs, `on_load_both`
  7 outputs); history lines
  tagged `[en2my]`/`[my2en]`, combined status, per-leg partials;
  `reload_devices()` serialized; tests 191 → **201**. Smoke test: both legs
  listening, EN→MY translated test audio, MY→EN translated the echoed
  Burmese TTS back to English (speakers → mic loop; use AirPods), RSS
  ~1.7–2.0 GB (peak 3.1 GB), stop clean.
- **2026-12-19 — One-command launcher**: new `start.sh` (chmod +x) resolves
  paths from any cwd, defaults to GUI, auto-selects CLI when flags are given,
  `--cli`/`--gui` force mode, `--setup` creates the parent venv and installs
  documented packages (not model weights), preflight checks venv/imports/ffmpeg;
  tests 188 → **191**; README + snapshot updated.
- **2026-12-19 — Advanced diagnostics (switch-gated)**: `metrics.py` adds
  p95, queue-depth gauges, error counters, uptime; GUI Options checkbox
  `Advanced diagnostics` reveals a second textbox (default hidden), updated by
  the same timer. LAN page POSTs `/drop` so client-side backlog drops are
  counted. Errors instrumented in CLI/MY→EN/TTs/stream; tests 185 → **188**.
- **2026-12-19 — Observability dashboard**: new `metrics.py` (rolling stage
  latencies, drop reasons, input RMS/noise floor, current/peak RSS), wired into
  CLI/EN→MY, MY→EN, TTS workers, sinks and stream hub; GUI Diagnostics box
  updated by the existing `gr.Timer(0.5)`; `Session.start()` resets metrics;
  tests 175 → **185**; docs updated.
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
- `StreamTTSWorker` queue (3) still drops new sentences when full, but the
  drop is now counted in the GUI Diagnostics box (`TTS queue N`) instead of
  being silent. Browser-side 4 s backlog drops are reported by the LAN page to
  `POST /drop` and counted as `browser backlog` (landing page must be open;
  no authentication on the local stream port).
- Howard cold load ~30 s, warm ~5 s; TTS latency ~1.5 s accepted by user.
- 16 GB RAM: the light Both-mode stack (Qwen3 + MyTranslation-300M + Nara +
  freococo + MyanmarTranslator-210M-Pro + Kokoro) measured ~1.7–2.0 GB RSS
  (peak ~3.1 GB) on the M4 16 GB — fits, but avoid extra heavy apps; heavy
  combinations (e.g. Howard 0.6B + Raj + VoxNexus) were not tested in Both
  mode.
- One-off GUI crash: task `zkU8gA` exited with 139 (SIGSEGV) after ~9.5 min
  right after `Loaded speech tokenizer ...` (Howard TTS load) with no Python
  traceback. Could not reproduce on restart (EN→MY with Howard started fine
  fresh and after a Nara SAR ONNX session). Treat as an intermittent native
  (MLX/Metal) crash; if it recurs, restart `./run.sh --gui`.
- Both mode echo: EN→MY Burmese TTS played on speakers re-enters the mic
  and MY→EN translates it back (observed in the smoke test). Use AirPods /
  headphones for the speaker device; the GUI only shows a warning.
- freococo/Raj/Nara SAR ASR in Both mode: mic input is always live while the leg
  runs; silence hallucination is guarded by the same VAD/loop guards as
  MY→EN. Nara SAR is utterance-level (no live translation while speaking;
  background partial decode is display-only; final decode 0.2–0.7 s for
  1–9.5 s audio on CPU with 4 threads, ~450 MB model files) — accurate
  Burmese/English output but slower than freococo. It finalizes at a 0.6 s
  VAD pause, so sentence pauses give near-sentence latency; continuous
  speech waits for the pause (or the 12 s monologue cap).
- MacBook Air mic ambient RMS ~0.003–0.057; VAD threshold 0.003 may not pause —
  `silence_sec` fallback handles it.
- Full history and rationale: `AGENTS.md` (very long, Burmese) and
  `.workbuddy-ai/memory/2026-12-17.md`, `2026-12-18.md`, `2026-12-19.md`.
