"""Sequential, resumable real SITL experiments in the existing isolated distro."""
import fcntl
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--repeat-all',action='store_true'); args=parser.parse_args()
    out = ROOT/'reports/v2'; out.mkdir(parents=True, exist_ok=True)
    lock = open('/opt/f450/experiment.lock', 'w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    experiments = json.loads((ROOT/'config/experiment-matrix.json').read_text())
    for exp in experiments:
        previous = list((out/'sitl').glob('*-'+exp['id']+'-*'))
        if not args.repeat_all and any((p/'process-exit-code.txt').exists() or (p/'result.json').exists() for p in previous):
            print('SKIP existing attempt', exp['id'], flush=True); continue
        env = dict(os.environ, F450_V2='1', F450_MODEL=exp['model'], F450_RUN_LABEL=exp['id'],
                   F450_EXPERIMENT=str(ROOT/'config/experiments'/(exp['id']+'.json')),
                   F450_RUN_DIR=str(out/'sitl'))
        start = time.time()
        with (out/(exp['id']+'-launcher.log')).open('w') as log:
            result = subprocess.run(['bash',str(ROOT/'scripts/run_native.sh')],env=env,stdout=log,stderr=subprocess.STDOUT)
        with (out/'execution-index.jsonl').open('a') as log:
            log.write(json.dumps({'id':exp['id'],'started_unix':start,'elapsed_s':time.time()-start,'exit_code':result.returncode})+'\n')
        print(exp['id'], 'exit', result.returncode, 'seconds', round(time.time()-start,1), flush=True)

if __name__ == '__main__': main()
