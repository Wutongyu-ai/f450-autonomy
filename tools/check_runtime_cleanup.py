import json
import os
from pathlib import Path
from datetime import datetime, timezone

active = []
for entry in Path('/proc').iterdir():
    if not entry.name.isdigit():
        continue
    try:
        args = (entry/'cmdline').read_bytes().decode(errors='replace').split('\0')
        executable = Path(args[0]).name if args[0] else ''
        if executable in {'px4','MicroXRCEAgent'} or executable.startswith('gz-sim') or ('/usr/bin/gz' in args and 'sim' in args) or any(x.startswith('f450_mission.') for x in args):
            active.append({'pid':int(entry.name),'args':args})
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        pass
result = {'checked_at_utc':datetime.now(timezone.utc).isoformat(),
          'distribution':os.environ.get('WSL_DISTRO_NAME'),'active_simulation_processes':active}
project = Path(os.environ['F450_PROJECT'])
Path(os.environ.get('F450_CLEANUP_REPORT',str(project/'reports/native-runtime-cleanup.json'))).write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
raise SystemExit(1 if active else 0)
