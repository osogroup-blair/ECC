#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../ecc/integrations/qualification"
sha256sum -c SHA256SUMS
printf '%s\n' 'PASS driver integrity. No simulated inference. Run a live-router qualification from ECC for native agent validation.'
