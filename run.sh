#!/bin/zsh
ROOT="${0:A:h}"
PARENT="${ROOT:h}"
VENV_PY="$PARENT/.venv/bin/python"

exec env \
  PYTHONPATH="$ROOT/src" \
  HF_HOME="$PARENT/.cache/huggingface" \
  LANG=en_US.UTF-8 \
  "$VENV_PY" -m myanmar_live_translator "$@"
