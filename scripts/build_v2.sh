#!/usr/bin/env bash
set -eo pipefail
test -f /etc/f450-isolated
exec 9>/opt/f450/experiment.lock
flock -n 9 || { echo 'An experiment is active; build deferred'; exit 2; }
PROJECT=$(cd "$(dirname "$0")/.." && pwd)
source /opt/ros/humble/setup.bash
cd /opt/f450
colcon build --executor sequential --base-paths "$PROJECT/src" --build-base build --install-base install
python3 "$PROJECT/tools/prepare_experiments.py"
