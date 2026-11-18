#!/usr/bin/env bash
set -eo pipefail
test "${F450_SIMULATION_ONLY:-}" = 1
PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
PX4_DIR=${F450_PX4_DIR:-/opt/PX4-Autopilot}
INSTALL_DIR=${F450_INSTALL_DIR:-$PROJECT_DIR/install}
MANIFEST_DIR=${F450_MANIFEST_DIR:-/opt/build-manifest}
if [ -f /etc/f450-isolated ]; then
  PX4_DIR=${F450_PX4_DIR:-/opt/f450/PX4-Autopilot}
  INSTALL_DIR=${F450_INSTALL_DIR:-/opt/f450/install}
  MANIFEST_DIR=${F450_MANIFEST_DIR:-/opt/f450/build-manifest}
fi
source /opt/ros/humble/setup.bash
source "$INSTALL_DIR/setup.bash"
RUN_ROOT="${F450_RUN_DIR:-$PROJECT_DIR/reports/sitl}"
SCENARIO=nominal
if [ "${F450_V2:-0}" = 1 ]; then SCENARIO=${F450_RUN_LABEL:?}; fi
if [ "${F450_VISIT_TARGET:-0}" = 1 ]; then SCENARIO=enu-target; fi
if [ "${F450_FAULT_SCENARIO:-}" = heartbeat_loss ]; then SCENARIO=heartbeat-loss; fi
export F450_RUN_DIR="$RUN_ROOT/$(date -u +%Y%m%dT%H%M%SZ)-$SCENARIO-$$"
mkdir -p "$F450_RUN_DIR"
touch "$F450_RUN_DIR/start-marker"
cp -r "$MANIFEST_DIR" "$F450_RUN_DIR/versions"
cp "$PROJECT_DIR/versions.json" "$F450_RUN_DIR/versions/selected.json"
if [ "${F450_V2:-0}" = 1 ]; then
  python3 "$PROJECT_DIR/tools/prepare_experiments.py" "$F450_EXPERIMENT" "$F450_RUN_DIR"
  export PYTHONPATH="$PROJECT_DIR/src/f450_mission:${PYTHONPATH:-}"
  export PX4_SYS_AUTOSTART=4001
fi
PIDS=()
cleanup() {
  for pid in "${PIDS[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
  for attempt in $(seq 1 50); do
    active=0
    for pid in "${PIDS[@]}"; do
      if kill -0 -- "-$pid" 2>/dev/null; then active=1; fi
    done
    if [ "$active" -eq 0 ]; then break; fi
    sleep 0.1
  done
  for pid in "${PIDS[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
  for pid in "${PIDS[@]}"; do wait "$pid" 2>/dev/null || true; done
  if [ -d "$PX4_DIR/build/px4_sitl_default/rootfs/log" ]; then
    while IFS= read -r -d '' logfile; do
      relative=${logfile#"$PX4_DIR/build/px4_sitl_default/rootfs/log/"}
      mkdir -p "$F450_RUN_DIR/ulog/$(dirname "$relative")"
      cp -a "$logfile" "$F450_RUN_DIR/ulog/$relative"
    done < <(find "$PX4_DIR/build/px4_sitl_default/rootfs/log" -type f -newer "$F450_RUN_DIR/start-marker" -print0)
  fi
  for name in parameters.bson parameters_backup.bson; do
    if [ -f "$PX4_DIR/build/px4_sitl_default/rootfs/$name" ]; then
      cp "$PX4_DIR/build/px4_sitl_default/rootfs/$name" "$F450_RUN_DIR/$name"
    fi
  done
}
trap cleanup EXIT
trap 'exit 130' INT TERM
setsid MicroXRCEAgent udp4 -p 8888 > "$F450_RUN_DIR/agent.log" 2>&1 &
PIDS+=("$!")
export V3_ROOT="$PROJECT_DIR"
if [[ "${F450_MODEL:-}" == f450_like_v3_* ]]; then
  setsid "$PROJECT_DIR/v3/bin/power" "$F450_MODEL" "$F450_RUN_DIR" "${V3_CAPACITY:-4}" "${V3_SOC:-0.5}" > "$F450_RUN_DIR/power.log" 2>&1 &
  PIDS+=("$!")
fi
export F450_AGENT_PID=${PIDS[0]}
# The custom startup wrapper verifies simulation parameters after airframe defaults.
export HEADLESS=1 PX4_SIM_SPEED_FACTOR=1 GZ_IP=127.0.0.1 PX4_SIM_MODEL="gz_${F450_MODEL:-x500}"
cd "$PX4_DIR/build/px4_sitl_default/rootfs"
if [ "${F450_V2:-0}" = 1 ]; then
  mkdir -p "$F450_RUN_DIR/prior-rootfs-state"
  for f in parameters.bson parameters_backup.bson; do
    if [ -f "$f" ]; then mv "$f" "$F450_RUN_DIR/prior-rootfs-state/"; fi
  done
fi
# Same model and rootfs as the make target, explicit daemon mode for noninteractive CI.
setsid "$PX4_DIR/build/px4_sitl_default/bin/px4" -d -s "$PROJECT_DIR/scripts/px4_sitl_startup.sh" > "$F450_RUN_DIR/px4.log" 2>&1 &
PIDS+=("$!")
for attempt in $(seq 1 450); do
  if [ -f "$F450_RUN_DIR/startup-ready" ]; then break; fi
  if ! kill -0 "${PIDS[-1]}" 2>/dev/null; then break; fi
  sleep 0.1
done
if [ ! -f "$F450_RUN_DIR/startup-ready" ]; then
  echo 'PX4 startup/parameter verification did not complete within 45 seconds'
  echo 2 > "$F450_RUN_DIR/process-exit-code.txt"
  exit 2
fi
cd "$PROJECT_DIR"
if [ "${F450_V2:-0}" = 1 ]; then
  setsid python3 -m f450_mission.observer > "$F450_RUN_DIR/observer.log" 2>&1 &
  PIDS+=("$!")
  setsid python3 -m f450_mission.vision_node > "$F450_RUN_DIR/vision.log" 2>&1 &
  PIDS+=("$!")
  F450_DETECTOR=1 setsid python3 -m "${V3_DETECTOR:-f450_mission.vision_node}" > "$F450_RUN_DIR/detector.log" 2>&1 &
  PIDS+=("$!")
else
  setsid ros2 run f450_mission mock_target > "$F450_RUN_DIR/target.log" 2>&1 &
  PIDS+=("$!")
fi
# The node waits for valid position/status/land detector; no fixed startup sleep.
EXTRA_ARGS=()
if [ "${F450_VISIT_TARGET:-0}" = 1 ]; then EXTRA_ARGS=(-p visit_target:=true); fi
set +e
COMMAND=(ros2 run f450_mission mission)
if [ "${F450_V2:-0}" = 1 ]; then COMMAND=(python3 -m f450_mission.experiment_node); fi
setsid timeout --signal=INT --kill-after=10s 330s "${COMMAND[@]}" \
  --ros-args --params-file "$PROJECT_DIR/src/f450_mission/config/mission.yaml" "${EXTRA_ARGS[@]}" \
  > "$F450_RUN_DIR/ros.log" 2>&1 &
MISSION_PID=$!
PIDS+=("$MISSION_PID")
wait "$MISSION_PID"
result=$?
set -e
printf '%s\n' "$result" > "$F450_RUN_DIR/process-exit-code.txt"
if [ "${F450_V2:-0}" = 1 ]; then
  for attempt in $(seq 1 350); do
    if [ -f "$F450_RUN_DIR/observer-summary.json" ]; then break; fi
    sleep 0.1
  done
  # V2 experiment acceptance is evaluated after cleanup has copied the ULog.
  exit "$result"
fi
if [ "$result" -ne 0 ]; then
  echo "SITL did not pass; inspect $F450_RUN_DIR"
  python3 tools/trajectory_metrics.py > "$F450_RUN_DIR/analysis.log" 2>&1 || true
  exit "$result"
fi
python3 tools/verify_sitl.py "$F450_RUN_DIR"
python3 tools/trajectory_metrics.py > "$F450_RUN_DIR/analysis.log" 2>&1
