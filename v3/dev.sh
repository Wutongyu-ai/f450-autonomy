#!/bin/bash
cd "$(dirname "$0")/.."
flock /opt/f450/experiment.lock true
bash v3/run.sh origin development
bash v3/run.sh low development
true
