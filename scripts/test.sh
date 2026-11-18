#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/test.py
python3 tools/simulate.py --scenario all
