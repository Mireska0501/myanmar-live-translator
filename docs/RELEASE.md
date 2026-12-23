# Release & PyPI checklist — Myanmar Live Translator

Everything below is run from the repository root (`myanmar-live-translator/`).
Nothing is published automatically — each step is a manual command.

> **Status:** `0.1.0` was published to PyPI on **2026-12-23**
> (`myanmar_live_translator-0.1.0-py3-none-any.whl` 137,787 B +
> `.tar.gz` 215,236 B; `https://pypi.org/project/myanmar-live-translator/0.1.0/`).
> First upload attempt failed with `400 'Natural Language :: Burmese' is not a
> valid classifier` → that classifier was removed from `pyproject.toml` and the
> package rebuilt; `twine check` PASSED. Next release: bump the version in
> `pyproject.toml` **and** `__init__.py` first (PyPI never overwrites a
> version).

## 0. One-time setup

- PyPI account + a project-scoped API token (Account → API tokens).
  Put it in the environment for the publish command only, never in git:
  ```bash
  export UV_PUBLISH_TOKEN="pypi-AgEIcHlwaS5vcmc..."
  ```
  (or `~/.pypirc` for `twine`).
- `uv` is used for building/publishing; `twine` is optional for checks:
  ```bash
  uv --version            # https://docs.astral.sh/uv/
  ```

## 1. Pre-flight (before every release)

1. **Tests are green** (clean env, expect **325 passed**):
   ```bash
   env -i HOME="$HOME" \
     PATH="$PWD/../.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
     LANG=en_US.UTF-8 PYTHONPATH="$PWD/src" \
     ../.venv/bin/python -m pytest -q --basetemp=.pytest_tmp_check
   rm -rf .pytest_tmp_check
   ```
   Back up / restore `../.cache/*.json` around the run — tests that call GUI
   handlers overwrite the saved settings.
2. **Avatar viewer bundle is current** (if `avatar/src` changed):
   ```bash
   (cd avatar && npm install && npm run build)   # writes avatar/dist (git-ignored)
   ```
3. **README media is pushed** — `README.en.md` (the PyPI long description)
   embeds images from
   `https://raw.githubusercontent.com/kowinhtike/myanmar-live-translator/main/docs/media/...`
   and `docs/screenshot.png`. Commit and push `docs/media/` **before**
   publishing, otherwise PyPI shows broken images.
4. **Version is consistent** — bump the same version in both places:
   - `pyproject.toml` → `[project] version`
   - `src/myanmar_live_translator/__init__.py` → `__version__`
   (SemVer: `0.1.0` → `0.1.1` fixes, `0.2.0` features.)
5. **Docs updated** — `PROJECT_STATE.md` §6, `AGENTS.md`, `README.md` /
   `README.en.md` if features changed.
6. **License check** — `LICENSE` is MIT; third-party model licenses are in
   `MODELS_USAGE.md` §6. Model weights are never committed or packaged.

## 2. Build and check the distributions

```bash
rm -rf dist
uv build                      # dist/myanmar_live_translator-<ver>.tar.gz + .whl
uv run --no-project --with twine twine check dist/*
```

Expected: `twine check` prints `PASSED` for both files. Also sanity-check the
wheel contents:

```bash
unzip -l dist/myanmar_live_translator-*.whl          # only myanmar_live_translator/* + dist-info
unzip -p dist/myanmar_live_translator-*.whl '*/METADATA' | head -40
```

What the package contains / does not contain:

- **Wheel** = the Python package (`myanmar_live_translator/*`), the
  `myanmar-live-translator` console script, and the metadata/README.
- **Not packaged**: model weights (`.cache/`, downloaded per `MODELS.md`),
  `avatar/` Vite app + `avatar/dist` (served from the repo checkout at
  `:8765/avatar/`), `tools/*.swift` floating windows, `run.sh` / `start.sh`.
  On a fresh machine, `pip install myanmar-live-translator[gui]` gives the
  CLI/GUI; for the full experience including the avatar viewer, clone the
  repo and use `./start.sh --setup`.
- Dependencies: core = `numpy`, `sounddevice`; extra `gui` = `gradio`;
  extra `test` = `pytest`. Model runtimes (mlx-audio, torch, onnxruntime,
  huggingface_hub, …) are installed by `./start.sh --setup` because they are
  platform- and model-specific.

## 3. Test the install in a clean environment (optional but recommended)

```bash
uv venv /tmp/mlt_smoke
uv pip install --python /tmp/mlt_smoke/bin/python dist/myanmar_live_translator-*.whl
/tmp/mlt_smoke/bin/myanmar-live-translator --help
/tmp/mlt_smoke/bin/python -c "import myanmar_live_translator as m; print(m.__version__)"
rm -rf /tmp/mlt_smoke
```

## 4. Commit, tag and push

```bash
git status                              # review the release diff
git add -A
git commit -m "Release v<ver>"
git tag -a v<ver> -m "Myanmar Live Translator v<ver>"
git push origin main
git push origin v<ver>
```

Create the GitHub Release for the tag (release notes = highlights + test
count + build/avatar bundle info) and attach nothing — PyPI hosts the files.

## 5. Publish to PyPI

Dry run on TestPyPI first (optional):

```bash
uv publish --publish-url https://test.pypi.org/legacy/ dist/*
```

Then the real index:

```bash
uv publish dist/*          # uses UV_PUBLISH_TOKEN
# or: uv run --no-project --with twine twine upload dist/*
```

Verify:

- https://pypi.org/project/myanmar-live-translator/ — README images render,
  license shows MIT, links work.
- `uv pip install --refresh myanmar-live-translator` in a fresh venv works.
- Add PyPI badges/links to the READMEs after the first publish
  (`https://img.shields.io/pypi/v/myanmar-live-translator`).

## 6. After the release

- Bump `pyproject.toml` + `__init__.py` to the next dev version
  (e.g. `0.1.1`) and commit `"Bump version to 0.1.1"` (or keep the released
  version until the next release — just keep both files in sync).
- Record the release in `PROJECT_STATE.md` §6 and the workspace memory log.
- Post the release link (GitHub + PyPI) where Myanmar developers hang out.

## Known caveats

- PyPI rejects re-uploading the same version — always bump before building.
- `LICENSE` has a short third-party notice appended (VoxNexus / Gemma
  terms), which makes GitHub show the license as "Other" instead of "MIT".
  If that matters, move the notice to `NOTICE.md` and keep `LICENSE` pure
  MIT text.
- The `avatar` viewer and floating subtitle windows need macOS + a repo
  checkout; the wheel alone is CLI/GUI only.
