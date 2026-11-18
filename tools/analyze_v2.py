"""Evidence-based V2 acceptance and independent PX4 ULog analysis."""
import csv
import hashlib
import json
import math
import re
from pathlib import Path
import statistics
from datetime import datetime,timezone
from trajectory_metrics import analyze_sitl, segment_distance, stats

ROOT=Path(__file__).resolve().parents[1]
NATIVE={'heartbeat_loss','node_exit','agent_restart','land_command_drop','battery_low'}
ADAPTER={'telemetry_delay','telemetry_loss','return_telemetry_loss','position_invalid','estimator_reset'}
ABORT=ADAPTER|{'cancel','route_breach','target_jump','vision_loss','gps_loss','gateway_exit'}

def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default

def parameter_audit(folder):
    requested=read(folder/'requested-px4-parameters.json',{})
    actual={}
    if (folder/'all-parameters.txt').exists():
        for line in (folder/'all-parameters.txt').read_text().splitlines():
            m=re.match(r'\s*[x+* ]*([A-Z0-9_]+)\s*\[[^\]]+\]\s*:\s*([-+0-9.eE]+)',line)
            if m:
                try: actual[m[1]]=float(m[2])
                except ValueError: pass
    errors={k:{'requested':v,'actual':actual.get(k)} for k,v in requested.items() if k not in actual or abs(actual[k]-v)>1e-4}
    return {'passed':bool(requested) and not errors,'checked':len(requested),'mismatches':errors}

def binary_audit(path, exp):
    from pyulog import ULog
    u=ULog(str(path)); t={d.name:d.data for d in u.data_list if d.multi_id==0}
    s=t.get('vehicle_status',{}); l=t.get('vehicle_land_detected',{}); p=t.get('vehicle_local_position_groundtruth',{})
    nav=list(map(int,s.get('nav_state',[]))); arm=list(map(int,s.get('arming_state',[])))
    landed=list(map(bool,l.get('landed',[])))
    result={'file':path.name,'duration_s':(u.last_timestamp-u.start_timestamp)/1e6,
            'dropouts':len(u.dropouts),'offboard':14 in nav,'armed':2 in arm,
            'final_disarmed':bool(arm) and arm[-1]==1,'airborne':False in landed,
            'final_landed':bool(landed) and landed[-1],'nav_states':sorted(set(nav)),
            'failsafe':any(s.get('failsafe',[])),'groundtruth_samples':len(p.get('x',[]))}
    armed_times=[int(stamp) for stamp,a in zip(s.get('timestamp',[]),arm) if a==2]
    disarmed_after=[int(stamp) for stamp,a in zip(s.get('timestamp',[]),arm) if a==1 and armed_times and stamp>armed_times[0]]
    result['armed_duration_s']=(min(disarmed_after)-armed_times[0])/1e6 if armed_times and disarmed_after else None
    commands=t.get('vehicle_command',{})
    result['command_topic_present']=len(commands.get('timestamp',[]))>0
    land_commands=[int(stamp) for stamp,cmd,external in zip(commands.get('timestamp',[]),commands.get('command',[]),commands.get('from_external',[])) if int(cmd)==21 and external]
    land_times=[int(stamp) for stamp,n in zip(s.get('timestamp',[]),nav) if n==18]
    result['first_external_land_timestamp_us']=min(land_commands) if land_commands else None
    result['first_auto_land_timestamp_us']=min(land_times) if land_times else None
    result['native_land_before_external_land']=result['command_topic_present'] and bool(land_times) and (not land_commands or min(land_times)<min(land_commands))
    if p:
        xyz=list(zip(p['x'],p['y'],p['z'])); origin=xyz[0]
        altitude=exp.get('mission',{}).get('altitude',3.0)
        result.update(max_height_m=float(origin[2]-min(p['z'])),
                      altitude_overshoot_m=max(0,float(origin[2]-min(p['z']))-altitude),
                      final_return_error_m=float(math.dist(xyz[-1][:2],origin[:2])),
                      span_m={k:float(max(p[k])-min(p[k])) for k in ('x','y','z')})
        with (path.parent.parent/(path.stem+'-groundtruth.csv')).open('w',newline='') as f:
            w=csv.writer(f); w.writerow(['timestamp_us','north_m','east_m','down_m']); w.writerows(zip(p['timestamp'],p['x'],p['y'],p['z']))
        # Compare ground-truth position to PX4 logged trajectory setpoints using PX4 boot timestamps.
        sp=t.get('trajectory_setpoint',{}); errors=[]; j=0; start=None; previous=None
        if 'position[0]' in sp:
            for stamp,pos in zip(p['timestamp'],xyz):
                while j+1<len(sp['timestamp']) and sp['timestamp'][j+1]<=stamp: j+=1
                if not len(sp['timestamp']) or sp['timestamp'][j]>stamp: continue
                goal=tuple(float(sp[f'position[{i}]'][j]) for i in range(3))
                if not all(math.isfinite(v) for v in goal): continue
                if previous is not None and math.dist(previous,goal)>0.05: start=previous
                if start is not None and abs(start[2]-goal[2])<0.1 and math.dist(start,goal)>0.5:
                    errors.append(segment_distance(pos,start,goal))
                previous=goal
        result['horizontal_leg_reference_path_error']=stats(errors)
    attitude=t.get('vehicle_attitude',{})
    if 'q[0]' in attitude:
        tilt=[math.degrees(math.acos(max(-1,min(1,1-2*(float(x)**2+float(y)**2))))) for x,y in zip(attitude['q[1]'],attitude['q[2]'])]
        result['max_tilt_deg']=max(tilt) if tilt else None
    battery=t.get('battery_status',{})
    result['battery_min_remaining']=float(min(battery['remaining'])) if len(battery.get('remaining',[])) else None
    gps=t.get('vehicle_gps_position',t.get('sensor_gps',{}))
    result['gps_fix_types']=sorted(set(map(int,gps.get('fix_type',[]))))
    seen_fix=False; lost_after_fix=False
    for fix in gps.get('fix_type',[]):
        if int(fix)>=3: seen_fix=True
        elif int(fix)==0 and seen_fix: lost_after_fix=True
    result['gps_fix_lost_after_3d']=lost_after_fix
    position=t.get('vehicle_local_position',{})
    result['position_invalid_observed']=any(not bool(x) for x in position.get('xy_valid',[]))
    return result

def acceptance(exp, task, observer, audits, events, command_log):
    fault=exp.get('fault',''); injected=any(e.get('type')=='fault' and e.get('name')==fault for e in events)
    checks={'observer_safe':bool(observer.get('safe_state')),'ulog_present':bool(audits)}
    if fault=='mode_reject':
        checks.update(no_arming=bool(audits) and not any(a['armed'] for a in audits),
                      rejected_ack=any(e.get('type')=='ack' and e.get('command')==176 and e.get('result')!=0 for e in events),
                      injection=injected)
    else:
        checks['binary_safe_flight']=any(a['armed'] and a['offboard'] and a['airborne'] and a['final_disarmed'] and a['final_landed'] for a in audits)
        if fault in NATIVE:
            checks.update(injection=injected,native_failsafe=any(a['failsafe'] for a in audits),native_land=any(a['native_land_before_external_land'] for a in audits))
        elif fault in ABORT:
            checks.update(injection=injected,task_aborted=task.get('state')=='FAILED')
        else:
            checks['task_complete']=task.get('state')=='DONE'
            if exp.get('task','square')=='square':
                side=exp.get('mission',{}).get('side',4.0)
                checks['square_motion']=any(min(a.get('span_m',{}).get(k,0) for k in ('x','y'))>0.75*side for a in audits)
            if exp.get('mission',{}).get('visit_target') and not fault:
                checks['target_visited']=any(e.get('type')=='transition' and e.get('from')=='TARGET' and e.get('to')=='RETURN' for e in events)
            if fault: checks['injection']=injected
    if fault=='gps_loss':
        # Unsupported commands must never produce a false successful fault-injection result.
        checks['native_injection_supported']=any(e.get('type')=='injection_process_exit' and e.get('exit_code')==0 and 'SIM_GPS_USED' in e.get('argv',[]) for e in events)
        checks['gps_fix_lost_in_ulog']=any(a.get('gps_fix_lost_after_3d') for a in audits)
    if fault=='disturbance':
        checks['wrench_publish_no_error']=sum(e.get('type')=='injection_process_exit' and e.get('exit_code')==0 and 'gz' in e.get('argv',[]) for e in events)>=2 and not any(x in command_log.lower() for x in ('error','invalid','unable'))
    return {'passed':all(checks.values()),'checks':checks,
            'layer':'ROS consumer adapter, not PX4 estimator corruption' if fault in ADAPTER else 'see fault event and raw logs',
            'task_state':task.get('state'),'task_reason':task.get('reason'),'fault':fault}

def main():
    root=ROOT/'reports/v2'; runs=[]
    analyzer_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    completed=[]
    if (root/'execution-index.jsonl').exists():
        completed=[json.loads(line) for line in (root/'execution-index.jsonl').read_text().splitlines()]
    for folder in sorted((root/'sitl').glob('*')):
        if not (folder/'process-exit-code.txt').exists(): continue
        exp=read(folder/'experiment.json',{}); task=read(folder/'result.json',{})
        folder_time=datetime.strptime(folder.name.split('-')[0],'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).timestamp()
        indexed=any(e['id']==exp.get('id') and abs(e['started_unix']-folder_time)<5 for e in completed)
        if not indexed and not (folder/'run-complete.json').exists(): continue
        events=[json.loads(x) for x in (folder/'mission.jsonl').read_text().splitlines()] if (folder/'mission.jsonl').exists() else []
        observer=read(folder/'observer-summary.json',{})
        logs=list((folder/'ulog').rglob('*.ulg'))
        cache_key={'analyzer_sha256':analyzer_sha,'files':{str(p.relative_to(folder)):[p.stat().st_size,p.stat().st_mtime_ns] for p in logs}}
        audits=[]
        if read(folder/'analysis-cache.json')==cache_key and (folder/'ulog-audit-v2.json').exists():
            audits=read(folder/'ulog-audit-v2.json',[])
        else:
            for path in logs:
                try: audits.append(binary_audit(path,exp))
                except Exception as e: (folder/'analysis-error.txt').write_text(repr(e))
            if len(audits)==len(logs): (folder/'analysis-cache.json').write_text(json.dumps(cache_key,indent=2))
        metric=analyze_sitl(folder) if events else {}
        metric['heartbeat_measurement_basis']='ROS publisher calls; DDS delivery is separately evidenced by PX4 mode/failsafe logs'
        heartbeats=[e['time'] for e in events if e.get('type')=='sample' and e.get('heartbeat_sent')]
        injections=[e for e in events if e.get('type')=='fault']
        if heartbeats and observer.get('observed_at') is not None:
            metric['last_heartbeat_to_observed_safe_s']=observer['observed_at']-heartbeats[-1]
        if injections:
            stamp=injections[0]['time']
            metric['injection_to_observed_safe_s']=observer['observed_at']-stamp if observer.get('observed_at') else None
            aborts=[e['time'] for e in events if e.get('type')=='transition' and e.get('to')=='ABORT' and e['time']>=stamp]
            metric['injection_to_task_abort_s']=min(aborts)-stamp if aborts else None
        (folder/'metrics.json').write_text(json.dumps(metric,indent=2))
        verdict=acceptance(exp,task,observer,audits,events,(folder/'fault-command.log').read_text() if (folder/'fault-command.log').exists() else '')
        vision=[json.loads(x) for x in (folder/'vision.jsonl').read_text().splitlines()] if (folder/'vision.jsonl').exists() else []
        if exp.get('fault')=='coordinate_error':
            verdict['checks']['wrong_frame_rejected']=bool(vision) and all(not r['accepted'] and r['reason']=='frame' for r in vision)
        if exp.get('fault')=='gateway_exit':
            verdict['checks']['gateway_exit_logged']=any(r.get('type')=='gateway_exit' and r.get('exit_code')==78 for r in vision)
        if exp.get('fault')=='agent_restart':
            obs=[json.loads(x) for x in (folder/'observer.jsonl').read_text().splitlines()] if (folder/'observer.jsonl').exists() else []
            position_times=[r['time'] for r in obs if r.get('topic')=='vehicle_local_position']
            gaps=[b-a for a,b in zip(position_times,position_times[1:])]
            verdict['checks']['dds_interruption_observed']=bool(gaps) and max(gaps)>1
            command_log=(folder/'fault-command.log').read_text() if (folder/'fault-command.log').exists() else ''
            verdict['checks']['agent_recovery_without_bind_error']='bind error' not in command_log.lower() and any(e.get('type')=='recovery' for e in events)
        if exp.get('fault')=='target_jump':
            verdict['checks']['jump_rejected']=any(r['reason']=='position jump' for r in vision)
        if exp.get('mission',{}).get('visit_target') and not exp.get('fault'):
            verdict['checks']['confirmed_vision']=any(r['accepted'] for r in vision)
            verdict['checks']['enu_ned_target']=any(e.get('state')=='TARGET' and e.get('setpoint') and math.dist(e['setpoint'],(2,1,-3))<1e-5 for e in events)
        verdict['checks']['dds_timesync_observed']=metric.get('dds_timesync_samples',0)>0
        parameters=parameter_audit(folder)
        (folder/'parameter-audit.json').write_text(json.dumps(parameters,indent=2))
        verdict['checks']['parameters_read_back']=parameters['passed']
        verdict['passed']=all(verdict['checks'].values())
        (folder/'acceptance-v2.json').write_text(json.dumps(verdict,indent=2))
        (folder/'ulog-audit-v2.json').write_text(json.dumps(audits,indent=2))
        runs.append({'run':folder.name,'experiment':exp,'acceptance':verdict,'ulog':audits,'metrics':metric,
                     'process_exit_code':int((folder/'process-exit-code.txt').read_text())})
    (root/'results.json').write_text(json.dumps(runs,indent=2))
    print(json.dumps({'runs':len(runs),'passed':sum(x['acceptance']['passed'] for x in runs),
                      'failed':[x['experiment'].get('id',x['run']) for x in runs if not x['acceptance']['passed']]},indent=2))

if __name__=='__main__': main()
