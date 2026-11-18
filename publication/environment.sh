#!/bin/bash
set -e
cd "$(dirname "$0")/.."
{
  uname -srmo
  python3 --version
  g++ --version | head -1
  pkg-config --modversion opencv4 gz-msgs10 gz-transport13
  dpkg-query -W libopencv-dev libgz-sim8 ros-humble-rclpy
  python3 -c 'from importlib.metadata import version; print({n:version(n) for n in ("psutil","pyulog","numpy")})'
  sha256sum v3/left01.jpg
  ldd v3/bin/board.so
  ldd v3/bin/power
} > evidence/v3-environment.txt
