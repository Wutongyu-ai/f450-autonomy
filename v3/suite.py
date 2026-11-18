"""Freeze once, run a new acceptance campaign on every invocation. Never retry automatically."""
import argparse
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
import uuid
import fcntl

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from analyze_v2 import binary_audit, parameter_audit
from trajectory_metrics import analyze_sitl
from prepare_experiments import run_parameters
from pyulog import ULog
import psutil

CASES=['image','origin','image','low','soak','soak']
def write(path,obj): path.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf8')
def read(path): return json.loads(path.read_text())
def lines(path): return [json.loads(s) for s in path.read_text().splitlines()]
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory():
    files={}
    for directory in ('v3','config','scripts','src','tools','models','tests'):
        for p in sorted((ROOT/directory).rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts:
                files[str(p.relative_to(ROOT))]=sha(p)
    px=Path('/opt/f450/PX4-Autopilot')
    for p in (px/'build/px4_sitl_default/bin/px4',Path('/usr/local/bin/MicroXRCEAgent')):
        files[str(p)]=sha(p)
    for model in ('base','payload'):
        p=px/'Tools/simulation/gz/models'/('f450_like_v3_'+model)/'model.sdf'
        files[str(p)]=sha(p)
    params={}
    for case in set(CASES):
        exp=read(ROOT/f'config/experiments/v3_{case}.json')
        params[case]=run_parameters(exp,read(ROOT/'models/generated'/exp['model']/'parameters.json'))
    return {'files':files,'px4_requested':params,'cases':CASES,'px4_commit':subprocess.check_output(['git','-C',px,'rev-parse','HEAD'],text=True).strip()}

def inspect(folder,case,rc,locked):
    exp=read(folder/'experiment.json')
    task=read(folder/'result.json'); observer=read(folder/'observer-summary.json')
    events=lines(folder/'mission.jsonl'); ulogs=list(folder.rglob('*.ulg'))
    if len(ulogs)!=1: raise ValueError('Expected a single ULog')
    binary=binary_audit(ulogs[0],exp)
    metrics=analyze_sitl(folder)
    checks={'parameters':parameter_audit(folder)['passed'] and read(folder/'requested-px4-parameters.json')==locked['px4_requested'][case],
            'safe_flight':all(binary[k] for k in ('offboard','airborne','armed','final_disarmed','final_landed')) and observer['safe_state'],
            'dds':metrics['dds_timesync_samples']>0,'command_clock':0<metrics['heartbeat_max_gap_s']<.5}
    power=list(csv.DictReader((folder/'power.csv').open())); active=[r for r in power if float(r['requested_max'])>400]
    checks['coupled']=len(active)>20 and any(float(r['requested_max'])-float(r['applied_max'])>3 for r in active) and float(power[0]['soc'])>float(power[-1]['soc'])
    detail={'min_pack_V':min(float(r['volts']) for r in power),'peak_A':max(float(r['amps']) for r in power),'final_soc':float(power[-1]['soc'])}
    if case in ('soak','image'):
        checks['completed']=task['state']=='DONE' and rc==0 and not binary['failsafe']
        checks['square']=sum(e.get('type')=='transition' and e.get('to')=='SQUARE' for e in events)==4
        err=binary['horizontal_leg_reference_path_error']
        checks['path']=bool(err and err['count']>20 and err['rmse_m']<.5 and err['max_m']<1)
    if case=='image':
        pixels=lines(folder/'pixels.jsonl'); confirmed=[e for e in lines(folder/'vision.jsonl') if e['accepted']]
        checks['pixels']=len([e for e in pixels if e['detected']])>=3 and bool(confirmed)
        if confirmed:
            x,y,z=confirmed[0]['position']
            checks['accepted_goal']=any(e.get('state')=='TARGET' and e.get('setpoint')==[y,x,-z] for e in events)
        checks['arrived']=any(e.get('from')=='TARGET' and e.get('to')=='RETURN' for e in events)
    elif case=='origin':
        u=ULog(str(ulogs[0]),['vehicle_local_position']); p=u.get_dataset('vehicle_local_position').data
        changes=[i for i in range(1,len(p['x'])) if p['ref_lat'][i]!=p['ref_lat'][i-1] and abs(p['ref_lat'][i-1])>1]
        detail['origin_changes']=[{'before_deg':float(p['ref_lat'][i-1]),'after_deg':float(p['ref_lat'][i]),'delta_xy_m':[float(p[k][i]-p[k][i-1]) for k in ('x','y')],'xy_reset_counter':[int(p['xy_reset_counter'][i-1]),int(p['xy_reset_counter'][i])]} for i in changes]
        checks['native_jump']=any(abs(e['after_deg']-47.398)<1e-6 and max(map(abs,e['delta_xy_m']))>1 for e in detail['origin_changes'])
        checks['abort']=rc==2 and task['reason'] in ('PX4 local origin changed','estimator local frame reset') and any(e.get('type')=='fault' and e.get('name')=='origin_shift' for e in events)
    elif case=='low':
        checks['low_land']=rc==2 and task['reason']=='coupled pack low SOC' and float((folder/'pack-low').read_text())<=.15 and 18 in binary['nav_states']
    elif case=='soak':
        checks['duration']=binary['armed_duration_s']>=175
    return {'checks':checks,'pass':all(checks.values()),'state':task['state'],'reason':task['reason'],'failsafe':binary['failsafe'],'armed_s':binary['armed_duration_s'],'path':binary['horizontal_leg_reference_path_error'],'heartbeat_gap_s':metrics['heartbeat_max_gap_s'],'timesync_samples':metrics['dds_timesync_samples'],**detail}

def run(case,campaign,index,locked):
    runroot=ROOT/'evidence'/campaign
    before=set(runroot.glob('*'))
    rss=[]; tracked={}
    with (runroot/f'{index}-launcher.log').open('w') as log:
        proc=subprocess.Popen(['bash','v3/run.sh',case,campaign],cwd=ROOT,stdout=log,stderr=log)
        parent=psutil.Process(proc.pid)
        while proc.poll() is None:
            sample=[]
            try:
                for child in parent.children(recursive=True):
                    try:
                        if child.status()==psutil.STATUS_ZOMBIE: continue
                        size=child.memory_info().rss; name=child.name()
                        sample.append([child.pid,name,size]); tracked[child.pid]=child.create_time()
                    except psutil.Error: pass
            except psutil.Error: pass
            rss.append({'t':time.monotonic(),'processes':sample}); time.sleep(2)
    write(runroot/f'{index}-rss.json',rss)
    alive=[]
    for pid,start in tracked.items():
        try:
            p=psutil.Process(pid)
            if p.create_time()==start and p.status()!=psutil.STATUS_ZOMBIE: alive.append(pid)
        except psutil.Error: pass
    folders=[p for p in set(runroot.glob('*'))-before if p.is_dir()]
    folder=folders[0] if len(folders)==1 else None
    try:
        report=inspect(folder,case,proc.returncode,locked)
    except Exception as exc:
        report={'pass':False,'error':repr(exc)}
    totals=[sum(p[2] for p in r['processes'])/2**20 for r in rss]
    report.update(run=folder.name if folder else None,case=case,exit_code=proc.returncode,rss_peak_mib=max(totals,default=0),residual_pids=alive)
    # Compare steady flight windows only. Sum RSS counts shared pages per process.
    if case=='soak' and folder and (folder/'mission.jsonl').exists():
        hover=[e['time'] for e in lines(folder/'mission.jsonl') if e.get('state')=='HOVER']
        window=[v for r,v in zip(rss,totals) if hover and hover[0]+5<r['t']<hover[-1]-5]
        delta=statistics.median(window[-5:])-statistics.median(window[:5]) if len(window)>=20 else None
        report['hover_rss_delta_mib']=delta
        report['pass'] &= delta is not None and delta<64
    report['pass'] &= not alive
    return report

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--freeze',action='store_true'); args=ap.parse_args()
    lock=open('/opt/f450/v3-suite.lock','w'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    frozen=ROOT/'evidence/freeze.json'
    actual=inventory()
    if args.freeze:
        if frozen.exists(): raise SystemExit('Freeze already exists')
        write(frozen,actual); return
    if actual!=read(frozen): raise SystemExit('Frozen configuration mismatch')
    campaign='acceptance-'+datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:5]
    out=ROOT/'evidence'/campaign; out.mkdir()
    write(out/'start.json',{'freeze_sha256':sha(frozen),'cases':CASES})
    test=subprocess.run([sys.executable,'tools/test.py'],cwd=ROOT,capture_output=True,text=True)
    (out/'regression.log').write_text(test.stdout+test.stderr)
    results=[]
    for index,case in enumerate(CASES,1):
        if inventory()!=actual: raise SystemExit('Freeze changed')
        r=run(case,campaign,index,actual); results.append(r); write(out/'results.json',results)
        print(index,case,r['pass'],r.get('reason',r.get('error')),flush=True)
    passed=test.returncode==0 and all(r['pass'] for r in results) and inventory()==actual
    write(out/'summary.json',{'pass':passed,'regression_exit':test.returncode,'runs':len(results),'passed':sum(r['pass'] for r in results),'freeze_sha256':sha(frozen)})
    report=['# 冻结验收记录','',f'冻结清单 SHA256 `{sha(frozen)}`。单元回归退出码 {test.returncode}。','',
            '| 场景 | 专项验收 | 任务终态 | 路径 RMSE / 最大值 (m) | 最大心跳间隔 (s) | 退出后遗留 PID |','|---|---|---|---|---|---|']
    for r in results:
        err=r.get('path') or {}; report.append(f"| {r['case']} | {r['pass']} | {r.get('state')} {r.get('reason','')} | {err.get('rmse_m','—')} / {err.get('max_m','—')} | {r.get('heartbeat_gap_s','—')} | {r['residual_pids']} |")
    (out/'REPORT.md').write_text('\n'.join(report)+'\n')
    raise SystemExit(0 if passed else 1)
if __name__=='__main__': main()
