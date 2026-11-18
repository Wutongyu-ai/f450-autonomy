"""Fail build if flight adapter message definitions differ from pinned firmware."""
import re
import sys
from pathlib import Path
NAMES = ['VehicleStatus','VehicleLocalPosition','VehicleLandDetected',
         'VehicleCommand','VehicleCommandAck','OffboardControlMode','TrajectorySetpoint','TimesyncStatus']

def canonical(path):
    lines = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.split('#',1)[0].strip()
        if line:
            lines.append(re.sub(r'\s+','',line))
    return lines

if __name__ == '__main__':
    px4, msgs = map(Path,sys.argv[1:])
    for name in NAMES:
        candidates = list((px4/'msg').rglob(name+'.msg'))
        ros = msgs/'msg'/(name+'.msg')
        if not any(canonical(p)==canonical(ros) for p in candidates):
            raise SystemExit(f'Message mismatch or missing firmware schema: {name}')
        print(f'MATCH {name}')
