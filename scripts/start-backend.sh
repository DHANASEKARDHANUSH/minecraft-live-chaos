#!/usr/bin/env sh
set -eu
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR/backend"
if [ ! -x .venv/bin/mlc-backend ]; then
  python3.12 -m venv .venv
  .venv/bin/python -m pip install -e .
fi
exec .venv/bin/mlc-backend run
