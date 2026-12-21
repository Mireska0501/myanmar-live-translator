# Contributing to Myanmar Live Translator

Thanks for your interest! This project is a local real-time English ⇄
Burmese speech translation app for macOS (Apple Silicon). Contributions —
bug reports, model integrations, platform improvements, docs — are welcome.

## Getting started

1. Read `README.en.md` (English) or `README.md` (Burmese) and `PROJECT_STATE.md`
   (architecture, file map, invariants).
2. Set up the environment: `./start.sh --setup`, then download models as
   described in `MODELS.md`.
3. Run the test suite before and after your change (see below). It should
   report **260 passed** (tests that need real model weights skip themselves
   when the weights are missing).

```bash
cd myanmar-live-translator
env -i HOME="$HOME" \
  PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
  ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_check
rm -rf .pytest_tmp_check
```

## Guidelines

- **Keep the invariants** in `PROJECT_STATE.md` §4: runaway guards (VAD
  no-voice discard, repetition-loop guard, bounded queues, monologue cap),
  final-only emission for ASR models whose partial decodes are not
  prefix-stable, and Gradio handler/output arity (a mismatch silently drops
  updates).
- **Do not emit unstable partial text.** ASR partial decodes that can be
  rewritten between decodes must not be translated/spoken mid-utterance
  (this caused duplicated audio and disappearing subtitles with Nara SAR).
- **Keep model weights out of git.** `.cache/`, `third_party/`, `.venv/` are
  ignored; never commit tokens or keys.
- **Adding an ASR / translator / TTS model**:
  1. Implement a wrapper in `src/myanmar_live_translator/` with the same interface
     (`start()`, `feed()` / `translate()` / `synthesize()`, optional
     `finish_utterance()`, `settle_sec`, `emit_while_speaking`, `close()`).
  2. Register it in the factory (`my_asr.py`, `my_translator.py`, or the GUI
     TTS wiring) and in `gui.py` choices / language support.
  3. Add the download command to `MODELS.md`, the model row (with Hugging
     Face link, license, runtime, disk path) to `MODELS_USAGE.md`, and
     tests in `tests/`.
- **Tests**: add/adjust tests for new behaviour; keep the clean-env test
  command above passing.
- **Docs**: user-facing docs are Burmese (`README.md`, `GUI_GUIDE.md`);
  keep `README.en.md`, `MODELS_USAGE.md`, `MODELS.md`, `PROJECT_STATE.md`
  updated when behaviour, defaults, or models change.

## Submitting changes

- Open a pull request with a clear description of the problem and the fix,
  plus how you tested it (test output, manual GUI/CLI smoke test).
- Keep changes focused; avoid unrelated refactors in the same PR.
- By contributing, you agree that your contributions are licensed under the
  repository's [MIT License](LICENSE).
- Model weights are not part of this repository; do not attach them.

## Support

The project is free under the MIT License (author: Win Htike). An optional
"tea shop" support page lives at <https://donate-win.netlify.app/> (may need
a VPN; donations are never required). Contributing code, docs, or bug reports
is equally welcome and never depends on a donation.

**Author & Maintainer:** Win Htike · Code written with AI assistance
(WorkBuddy AI — mainly DeepSeek-V4.1-Flash-1214, ~80%, and Hy4 Flash) —
idea, design decisions, testing and maintenance by Win Htike · built over
4 days.

Author links: [GitHub](https://github.com/kowinhtike) ·
[TikTok](https://www.tiktok.com/@itbywinhtikeofficial) ·
[YouTube](https://www.youtube.com/@itbywinhtikeofficial) ·
[Facebook](https://www.facebook.com/share/19mqnRka3D/) ·
[Telegram](https://t.me/winailab)
