"""Portable test runner; uses only Python standard library."""
import json
import os
import platform
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'/'f450_mission'),str(ROOT/'tools')]
if __name__ == '__main__':
    report = ROOT/'reports'/'v2'/('unit-'+platform.system().lower())
    report.mkdir(parents=True,exist_ok=True)
    suite = unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    with (report/'unittest.txt').open('w',encoding='utf-8') as stream:
        result = unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    summary = {'executed_at_utc':datetime.now(timezone.utc).isoformat(),
               'optimization_level':sys.flags.optimize,
               'wsl_distribution':os.environ.get('WSL_DISTRO_NAME'),
               'python':sys.version,'platform':platform.platform(),'tests':result.testsRun,
               'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),
               'success':result.wasSuccessful()}
    (report/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print((report/'unittest.txt').read_text(encoding='utf-8'))
    print(json.dumps(summary,indent=2))
    sys.exit(0 if result.wasSuccessful() else 1)
