#!/usr/bin/env bash
set -euo pipefail
test -f /etc/f450-isolated
OUT=${1:-/opt/f450/build-manifest}
mkdir -p "$OUT"
date -u +%FT%TZ > "$OUT/captured-at.txt"
uname -a > "$OUT/kernel.txt"
cp /etc/os-release "$OUT/os-release.txt"
dpkg-query -W > "$OUT/dpkg.txt"
python3 -m pip freeze > "$OUT/pip.txt"
git -C /opt/f450/PX4-Autopilot rev-parse HEAD > "$OUT/px4-commit.txt"
git -C /opt/f450/PX4-Autopilot submodule status --recursive > "$OUT/px4-submodules.txt"
git -C /opt/f450/Micro-XRCE-DDS-Agent rev-parse HEAD > "$OUT/agent-commit.txt"
{
  while IFS= read -r metadata; do
    repository=${metadata%/.git}
    printf '\n%s\n' "$repository"
    git -C "$repository" rev-parse HEAD
    git -C "$repository" submodule status --recursive
  done < <(find /opt/f450/Micro-XRCE-DDS-Agent/build -type d -name .git -prune -print | sort)
} > "$OUT/agent-transitive-commits.txt"
{
  while IFS= read -r metadata; do
    repository=${metadata%/.git}
    printf '\n%s\n' "$repository"
    git -C "$repository" rev-parse HEAD
    git -C "$repository" submodule status --recursive
  done < <(find /opt/f450/PX4-Autopilot/build -type d -name .git -prune -print | sort)
} > "$OUT/px4-build-transitive-commits.txt"
