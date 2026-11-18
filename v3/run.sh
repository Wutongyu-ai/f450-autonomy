#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/.."
test -f /etc/f450-isolated
exec 9>/opt/f450/experiment.lock
flock -n 9
export F450_V2=1 F450_RUN_LABEL="$1" F450_RUN_DIR="$PWD/evidence/$2" F450_EXPERIMENT="$PWD/config/experiments/v3_$1.json"
export F450_MODEL=f450_like_v3_base
if [ "$1" = image ]; then export V3_DETECTOR=f450_mission.image_board; fi
if [ "$1" = low ]; then export V3_CAPACITY=.22 V3_SOC=.31 F450_MODEL=f450_like_v3_payload; fi
exec bash scripts/run_native.sh
