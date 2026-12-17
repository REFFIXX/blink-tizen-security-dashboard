#!/bin/sh
# Build dist/BlinkLive.wgt without Tizen Studio.
# Apps2Samsung signs this file when you install it.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
exec python3 "$root/scripts/build_wgt.py" "$@"
