#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
# Independent simulator sessions. A failed stage stops the suite, preserving logs.
bash "$PROJECT_DIR/scripts/run_native.sh"
F450_VISIT_TARGET=1 bash "$PROJECT_DIR/scripts/run_native.sh"
F450_FAULT_SCENARIO=heartbeat_loss bash "$PROJECT_DIR/scripts/run_native.sh"
python3 "$PROJECT_DIR/tools/trajectory_metrics.py"
python3 "$PROJECT_DIR/tools/audit_ulog.py"
python3 "$PROJECT_DIR/tools/plot_trajectories.py"
