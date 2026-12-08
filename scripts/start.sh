#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export ECC_DATA_DIR="${ECC_DATA_DIR:-$PWD/project/runtime}"
mkdir -p "$ECC_DATA_DIR"
# Prevent concurrent controllers against the same state directory.
exec flock -n "$ECC_DATA_DIR/controller.lock" node ecc/controller/server.mjs
