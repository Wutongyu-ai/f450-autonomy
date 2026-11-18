"""One entry point for the existing isolated native environment; never installs silently."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def call(args,**kw): return subprocess.run(args,cwd=ROOT,check=True,**kw)

def check():
    checks={name:Path(path).exists() for name,path in {
        'isolated_distro':'/etc/f450-isolated','ros_humble':'/opt/ros/humble/setup.bash',
        'px4_binary':'/opt/f450/PX4-Autopilot/build/px4_sitl_default/bin/px4',
        'ros_workspace':'/opt/f450/install/setup.bash'}.items()}
    checks.update({x:bool(shutil.which(x)) for x in ('gz','MicroXRCEAgent','unshare','ip')})
    checks['free_disk_over_2GiB']=shutil.disk_usage(ROOT).free>2*1024**3
    versions=json.loads((ROOT/'versions.json').read_text()); observed={}
    for name,command,expected in [('px4',['git','-C','/opt/f450/PX4-Autopilot','rev-parse','HEAD'],versions['px4']['commit']),
                                  ('gazebo',['gz','sim','--versions'],None)]:
        try:
            result=subprocess.run(command,text=True,capture_output=True,timeout=10)
            observed[name]=result.stdout.strip()
            checks[name+'_version']=result.returncode==0 and (observed[name]==expected if expected else observed[name].startswith('8.'))
        except (OSError,subprocess.TimeoutExpired): checks[name+'_version']=False
    data={'checks':checks,'ready':all(checks.values()),'distro':os.environ.get('WSL_DISTRO_NAME'),'observed_versions':observed}
    out=ROOT/'reports/v2'; out.mkdir(parents=True,exist_ok=True)
    (out/'environment-check.json').write_text(json.dumps(data,indent=2)); print(json.dumps(data,indent=2))
    if not data['ready']: raise SystemExit(2)

def main():
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['check','build','run','matrix','test','analyze','report','package'])
    p.add_argument('--experiment',default='nominal_r01'); p.add_argument('--repeat-all',action='store_true'); a=p.parse_args()
    if a.action=='check': check()
    elif a.action=='test': call([sys.executable,'tools/test.py'])
    elif a.action=='build':
        check(); call(['bash','scripts/build_v2.sh'])
    elif a.action=='run':
        import fcntl
        lock=open('/opt/f450/experiment.lock','w'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(); path=ROOT/'config/experiments'/(a.experiment+'.json')
        if path.parent!=ROOT/'config/experiments' or not path.exists(): raise SystemExit('Unknown experiment')
        exp=json.loads(path.read_text()); env=dict(os.environ,F450_V2='1',F450_MODEL=exp['model'],F450_RUN_LABEL=exp['id'],F450_EXPERIMENT=str(path),F450_RUN_DIR=str(ROOT/'reports/v2/sitl'))
        before=set((ROOT/'reports/v2/sitl').glob('*'))
        result=subprocess.run(['bash',str(ROOT/'scripts/run_native.sh')],env=env,cwd=ROOT)
        for folder in set((ROOT/'reports/v2/sitl').glob('*'))-before:
            (folder/'run-complete.json').write_text(json.dumps({'exit_code':result.returncode,'cleanup_returned':True}))
        raise SystemExit(result.returncode)
    elif a.action=='matrix': check(); call([sys.executable,'tools/run_experiments.py']+(['--repeat-all'] if a.repeat_all else []))
    elif a.action=='analyze': call([sys.executable,'tools/analyze_v2.py'])
    elif a.action=='report':
        call([sys.executable,'tools/analyze_v2.py']); call([sys.executable,'tools/report_v2.py'])
        call([sys.executable,'tools/release_v2.py'])
    elif a.action=='package':
        import fcntl
        lock=open('/opt/f450/experiment.lock','w'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        call([sys.executable,'tools/package.py',str(ROOT.parent/'f450_autonomy_v2.zip')])

if __name__=='__main__': main()
