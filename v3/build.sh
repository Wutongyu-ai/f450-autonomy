#!/bin/bash
set -eo pipefail
test -f /etc/f450-isolated
cd "$(dirname "$0")/.."
mkdir -p v3/bin
g++ -O2 v3/board.cpp -shared -fPIC -o v3/bin/board.so $(pkg-config --cflags --libs opencv4)
g++ -O2 v3/power.cpp -o v3/bin/power $(pkg-config --cflags --libs gz-transport13 gz-msgs10) -std=c++17
python3 v3/setup.py
