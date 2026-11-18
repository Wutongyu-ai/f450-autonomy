#!/usr/bin/env bash
set -euo pipefail
test -f /etc/f450-isolated || { echo 'Run inside dedicated F450-SITL distro'; exit 1; }
test "$(id -u)" = 0
PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
export F450_SIMULATION_ONLY=1 ROS_DOMAIN_ID=45 ROS_LOCALHOST_ONLY=1
export HEADLESS=1 LIBGL_ALWAYS_SOFTWARE=1 GZ_IP=127.0.0.1
# Only loopback exists in this new network namespace; no hardware/network endpoints.
exec unshare --net --fork bash -c 'ip link set lo up; exec bash "$1/scripts/run_sitl.sh"' bash "$PROJECT_DIR"
