#!/bin/zsh
# One-command launcher for Myanmar Live Translator.
#   ./start.sh                     -> Gradio GUI (127.0.0.1:7860)
#   ./start.sh --direction my2en   -> CLI run with those args
#   ./start.sh --list-devices      -> CLI device list
#   ./start.sh --setup             -> create parent venv + install packages
#   ./start.sh --install           -> add short `live` command to PATH
#   ./start.sh --uninstall         -> remove the `live` command
#   ./start.sh --help              -> this help
# Works from any directory: paths are resolved relative to this script.

set -e

ROOT="${0:A:h}"
PARENT="${ROOT:h}"
VENV="$PARENT/.venv"
PY="$VENV/bin/python"

usage() {
  print -r -- "Myanmar Live Translator — one-command launcher"
  print -r -- ""
  print -r -- "  ./start.sh                       Start GUI (default)"
  print -r -- "  ./start.sh --cli [args...]       Force CLI mode (args go to run.sh)"
  print -r -- "  ./start.sh --direction my2en     CLI: Myanmar -> English"
  print -r -- "  ./start.sh --list-devices        CLI: list audio devices"
  print -r -- "  ./start.sh --setup               Create venv + install Python packages"
  print -r -- "  ./start.sh --install             Install short 'live' command into PATH"
  print -r -- "  ./start.sh --uninstall           Remove the short 'live' command"
  print -r -- "  ./start.sh --help                Show this help"
  print -r -- ""
  print -r -- "Model weights are NOT downloaded by --setup; see MODELS.md."
}

MODE="auto"  # no args -> GUI; any CLI flag -> CLI unless --gui is explicit
CLI_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --gui) MODE="gui" ;;
    --cli) MODE="cli" ;;
    --setup) MODE="setup" ;;
    --install) MODE="install" ;;
    --uninstall) MODE="uninstall" ;;
    -h|--help) usage; exit 0 ;;
    *) CLI_ARGS+=("$arg") ;;
  esac
done

if [[ "$MODE" == "install" || "$MODE" == "uninstall" ]]; then
  BIN_DIR=""
  for cand in "$HOME/.local/bin" "/opt/homebrew/bin" "/usr/local/bin"; do
    if [[ -d "$cand" && -w "$cand" ]]; then
      BIN_DIR="$cand"
      break
    fi
  done
  if [[ -z "$BIN_DIR" ]]; then
    print -u2 -- "PATH ထဲမှာ ရေးလို့ရတဲ့ bin folder မရှိပါ — ~/.local/bin ကို ဖန်တီးပြီး PATH ထဲ ထည့်ပါ။"
    exit 1
  fi
  if [[ "$MODE" == "install" ]]; then
    mkdir -p "$BIN_DIR"
    for name in live myanmar-live-translator; do
      ln -sf "$ROOT/start.sh" "$BIN_DIR/$name"
    done
    print -r -- "Installed: $BIN_DIR/live  →  $ROOT/start.sh"
    print -r -- ""
    print -r -- "အသုံးပြုနည်း (နေရာမရွေး terminal ကနေ):"
    print -r -- "  live                      GUI ဖွင့် (http://127.0.0.1:7860)"
    print -r -- "  live --direction my2en    CLI: မြန်မာ → English"
    print -r -- "  live --list-devices       device စာရင်း"
    print -r -- "  live --help               အကူအညီ"
    case ":$PATH:" in
      *":$BIN_DIR:"*) ;;
      *) print -r -- ""; print -r -- "⚠️  $BIN_DIR က PATH ထဲ မရှိသေးပါ — ~/.zshrc မှာ ထည့်ပါ: export PATH=\"$BIN_DIR:\$PATH\"" ;;
    esac
  else
    for name in live myanmar-live-translator; do
      if [[ -L "$BIN_DIR/$name" && "$(readlink "$BIN_DIR/$name")" == "$ROOT/start.sh" ]]; then
        rm -f "$BIN_DIR/$name"
        print -r -- "Removed: $BIN_DIR/$name"
      fi
    done
  fi
  exit 0
fi

if [[ "$MODE" == "auto" ]]; then
  if (( ${#CLI_ARGS[@]} == 0 )); then
    MODE="gui"
  else
    MODE="cli"
  fi
fi

if [[ "$MODE" == "setup" ]]; then
  if [[ ! -x "$PY" ]]; then
    PYBASE="${commands[python3.13]:-${commands[python3.12]:-${commands[python3]:-}}}"
    if [[ -z "$PYBASE" ]]; then
      print -u2 -- "Python 3 အလုံးမရှိပါ — python3.13 (သို့) python3.12 install လုပ်ပါ။"
      exit 1
    fi
    print -r -- "Creating virtualenv: $VENV"
    "$PYBASE" -m venv "$VENV"
  fi
  print -r -- "Installing Python packages (first run can take several minutes) …"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -e "$ROOT"
  "$PY" -m pip install gradio mlx-audio "huggingface_hub[cli]" pytest \
    torch "mlx-qwen3-asr==0.4.4" misaki num2words spacy \
    phonemizer-fork espeakng-loader onnxruntime
  print -r -- ""
  print -r -- "Packages ready. Model weights တွေ မရှိသေးရင် MODELS.md အတိုင်း ထည့်ပါ။"
  print -r -- "Run: $ROOT/start.sh"
  exit 0
fi

if [[ ! -x "$PY" ]]; then
  print -u2 -- "Virtualenv မရှိသေးပါ ($VENV)."
  print -u2 -- "ပထမအကြိမ်ဆိုရင် ဒီတစ်ကြောင်းပဲ run ပါ:  ./start.sh --setup"
  exit 1
fi

export PYTHONPATH="$ROOT/src"
export HF_HOME="$PARENT/.cache/huggingface"
export LANG=en_US.UTF-8

START_MODE="$MODE" "$PY" - <<'PY'
import importlib.util
import os
import sys

required = ["numpy", "sounddevice"]
if os.environ.get("START_MODE") == "gui":
    required.append("gradio")
missing = [name for name in required if importlib.util.find_spec(name) is None]
if missing:
    print("Missing packages: " + ", ".join(missing), file=sys.stderr)
    print("Run ./start.sh --setup", file=sys.stderr)
    sys.exit(2)
PY

if ! command -v ffmpeg >/dev/null 2>&1; then
  print -u2 -- "ffmpeg မရှိပါ — WAV/file source အတွက်: brew install ffmpeg"
fi

if [[ "$MODE" == "gui" ]]; then
  exec "$ROOT/run.sh" --gui "${CLI_ARGS[@]}"
fi
exec "$ROOT/run.sh" "${CLI_ARGS[@]}"
