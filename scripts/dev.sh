#!/bin/sh
# Run the mock bridge (no Blink account, no TV). Then open http://127.0.0.1:8098/app/
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$root"
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv .venv
    uv pip install -p .venv/bin/python -r backend/requirements.txt
  else
    python3 -m venv .venv
    .venv/bin/python -m pip install -r backend/requirements.txt
  fi
fi
exec .venv/bin/python tools/mock_bridge.py
