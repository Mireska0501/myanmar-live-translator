#!/bin/zsh
ROOT="${0:A:h}"
PARENT="${ROOT:h}"
VENV_PY="$PARENT/.venv/bin/python"

# Build the optional 3D avatar viewer (avatar/) once, or when its sources
# changed, if Node.js / npm is available.  A missing build is not fatal: the
# app still runs and /avatar/ shows the build instructions instead.
AVATAR="$ROOT/avatar"
if [[ -f "$AVATAR/package.json" ]] && command -v npm >/dev/null 2>&1; then
  if [[ ! -f "$AVATAR/dist/index.html" ]] || [[ -n "$(find "$AVATAR/src" "$AVATAR/index.html" "$AVATAR/package.json" "$AVATAR/vite.config.js" -newer "$AVATAR/dist/index.html" 2>/dev/null | head -n 1)" ]]; then
    print -u2 -- "🎭 Avatar viewer ကို တည်ဆောက်နေတယ် (npm) …"
    ( cd "$AVATAR" && { [[ -d node_modules ]] || npm install --no-audit --no-fund --loglevel=error; } && npm run build --silent ) >/dev/null 2>&1 \
      || print -u2 -- "⚠️ Avatar viewer build မအောင်မြင်ပါ — cd avatar && npm install && npm run build"
  fi
fi

exec env \
  PYTHONPATH="$ROOT/src" \
  HF_HOME="$PARENT/.cache/huggingface" \
  LANG=en_US.UTF-8 \
  "$VENV_PY" -m myanmar_live_translator "$@"
