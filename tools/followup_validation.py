"""Explicit finite follow-up runs after documented V2 findings; preserves every attempt."""
import json
import argparse
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
CASES=[('estimator_reset_r01','Original attempt aborted before arming on a real telemetry scheduling gap'),
       ('return_telemetry_loss_r01','Use a nonzero return leg after visual target visit'),
       ('battery_low_r01','Verify latched native-failsafe observation through disarm'),
       ('agent_restart_r01','SIGKILL own verified Agent PID; SIGTERM was ignored'),
       ('agent_restart_r02','Second repetition of effective Agent crash/recovery'),
       ('gateway_exit_r01','Verify stale visual status protection after Gateway exit'),
       ('mode_reject_r01','Unknown main mode was ACKed without state change; unsupported AUTO submode is explicitly rejected')]

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--only',nargs='+'); args=parser.parse_args()
    for name,reason in CASES:
        if args.only and name not in args.only: continue
        started=time.time()
        with (ROOT/'reports/v2'/(name+'-followup-launcher.log')).open('w') as stream:
            result=subprocess.run([sys.executable,str(ROOT/'tools/manage.py'),'run','--experiment',name],stdout=stream,stderr=subprocess.STDOUT)
        record={'id':name,'reason':reason,'started_unix':started,'elapsed_s':time.time()-started,'exit_code':result.returncode}
        with (ROOT/'reports/v2/followup-index.jsonl').open('a') as stream: stream.write(json.dumps(record)+'\n')
        print(json.dumps(record),flush=True)

if __name__=='__main__': main()
