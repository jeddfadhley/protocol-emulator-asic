#!/bin/sh
# Rerun every Chronium check that needs no chip toolchain and print the numbers
# the write-up quotes. ./reproduce.sh [--quick | --full] [--pads] [--only STAGES] [--list]
# Details: tools/reproduce.py. Ready-made environment: .devcontainer/.
cd "$(dirname "$0")" || exit 1
PY=${PYTHON:-python3}
command -v "$PY" >/dev/null 2>&1 || PY=python
exec "$PY" tools/reproduce.py "$@"
