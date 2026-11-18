#!/usr/bin/env bash
# Run only in the dedicated imported F450-SITL WSL distribution.
set -euo pipefail
test -f /etc/f450-isolated || { echo 'Missing isolated-environment marker; refusing system installation'; exit 1; }
test "$(id -u)" = 0
export DEBIAN_FRONTEND=noninteractive USER=root
export LANG=C.UTF-8
# Apply bounded transfers also to apt calls inside the upstream setup script.
# This file exists only in the marker-protected dedicated distro.
cat > /etc/apt/apt.conf.d/80f450-downloads <<'EOF'
Acquire::Retries "1";
Acquire::http::Timeout "30";
Acquire::https::Timeout "30";
Acquire::http::Pipeline-Depth "0";
Acquire::Languages "none";
EOF
PROJECT=${F450_PROJECT:?Set F450_PROJECT to the existing project path}
export PIP_CONSTRAINT="$PROJECT/config/python-constraints.txt" PIP_DEFAULT_TIMEOUT=30 PIP_RETRIES=1
APT=(apt-get -o Acquire::Retries=1 -o Acquire::Languages=none -o Acquire::http::Pipeline-Depth=0 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30)
"${APT[@]}" update
"${APT[@]}" install -y --no-install-recommends ca-certificates curl gnupg git sudo \
  lsb-release software-properties-common python3 python3-pip build-essential cmake ninja-build \
  wget locales procps rsync iproute2
curl --fail --location --retry 1 --max-time 60 https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
  -o /usr/share/keyrings/ros-archive-keyring.gpg
# Official ROS Debian instructions use HTTP transport with signed repository metadata.
# This does not disable certificate validation or apt signature verification.
printf '%s\n' 'deb [arch=amd64 signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] http://packages.ros.org/ros2/ubuntu jammy main' \
  > /etc/apt/sources.list.d/f450-ros2.list
"${APT[@]}" update
"${APT[@]}" install -y --no-install-recommends ros-humble-ros-base \
  ros-humble-geometry-msgs ros-humble-launch-ros ros-humble-rosbag2 \
  python3-colcon-common-extensions libgl1-mesa-dri libegl1-mesa
mkdir -p /opt/f450
cd /opt/f450
checkout() {
  local name=$1 url=$2 commit=$3
  if [ ! -d "$name/.git" ]; then git init "$name"; git -C "$name" remote add origin "$url"; fi
  git -C "$name" config core.symlinks true
  git -C "$name" config core.filemode true
  git -C "$name" config core.ignorecase false
  if ! git -C "$name" cat-file -e "$commit^{commit}" 2>/dev/null; then
    git -C "$name" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin "$commit"
  fi
  git -C "$name" checkout --detach "$commit"
}
checkout PX4-Autopilot https://github.com/PX4/PX4-Autopilot.git 54f0455ffcd755534539a7cf33a09a20bf71d29d
git -C PX4-Autopilot submodule update --init --recursive --depth 1 -- \
  src/drivers/gps/devices src/lib/events/libevents src/lib/heatshrink/heatshrink \
  src/modules/mavlink/mavlink src/modules/uxrce_dds_client/Micro-XRCE-DDS-Client Tools/simulation/gz
bash PX4-Autopilot/Tools/setup/ubuntu.sh --no-nuttx
make -C PX4-Autopilot -j2 px4_sitl_default
cmake --build PX4-Autopilot/build/px4_sitl_default --target px4_gz_plugins -j2
checkout Micro-XRCE-DDS-Agent https://github.com/eProsima/Micro-XRCE-DDS-Agent.git 73622810d984349b80bbac0ef55fc0b694d62222
cmake -S Micro-XRCE-DDS-Agent -B Micro-XRCE-DDS-Agent/build -DCMAKE_BUILD_TYPE=Release
cmake --build Micro-XRCE-DDS-Agent/build -j2
cmake --install Micro-XRCE-DDS-Agent/build
ldconfig
python3 "$PROJECT/tools/check_schemas.py" /opt/f450/PX4-Autopilot "$PROJECT/src/px4_msgs"
set +u
source /opt/ros/humble/setup.bash
set -u
cd /opt/f450
colcon build --base-paths "$PROJECT/src" --build-base build --install-base install
python3 "$PROJECT/tools/test.py"
bash "$PROJECT/scripts/capture_native_versions.sh"
