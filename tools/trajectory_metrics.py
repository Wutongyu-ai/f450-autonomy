"""Compare reference-path tracking metrics; never label kinematics as PX4 evidence."""
import csv
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def segment_distance(p, a, b):
    v = [b[i]-a[i] for i in range(3)]
    norm2 = sum(x*x for x in v)
    t = max(0.0,min(1.0,sum((p[i]-a[i])*v[i] for i in range(3))/norm2)) if norm2 else 0
    return math.dist(p,[a[i]+t*v[i] for i in range(3)])

def stats(values):
    return {'count':len(values),'rmse_m':math.sqrt(sum(v*v for v in values)/len(values)),
            'max_m':max(values)} if values else None

def metrics(rows):
    target_errors, path_errors, heartbeats = [], [], []
    previous_goal = segment_start = None
    for row in rows:
        p, goal = row['position'], row.get('setpoint')
        if row.get('heartbeat_sent'):
            heartbeats.append(row['time'])
        if goal is None or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in p):
            continue
        if row['state'] in {'TAKEOFF','HOVER','SQUARE','TARGET','RETURN'}:
            target_errors.append(math.dist(p,goal))
        if previous_goal is not None and goal != previous_goal:
            segment_start = previous_goal
        if row['state']=='SQUARE' and segment_start is not None:
            path_errors.append(segment_distance(p,segment_start,goal))
        previous_goal = goal
    gaps = [b-a for a,b in zip(heartbeats,heartbeats[1:])]
    return {'duration_s': rows[-1]['time']-rows[0]['time'] if rows else None,
            'setpoint_distance':stats(target_errors), 'square_reference_path_distance':stats(path_errors),
            'heartbeat_max_gap_s':max(gaps) if gaps else None,
            'heartbeat_mean_hz':(len(heartbeats)-1)/(heartbeats[-1]-heartbeats[0]) if gaps else None}

def kinematic_rows(path):
    with path.open(newline='',encoding='utf-8') as stream:
        rows = []
        for r in csv.DictReader(stream):
            rows.append({'time':float(r['time_s']),'state':r['state'],
                         'position':[float(r[k]) for k in ('north','east','down')],
                         'setpoint':[float(r[k]) for k in ('target_n','target_e','target_d')] if r['target_n'] else None})
        return rows

def analyze_sitl(folder):
    log = [json.loads(s) for s in (folder/'mission.jsonl').read_text().splitlines()]
    rows = [r for r in log if r.get('type')=='sample']
    result = metrics(rows)
    timesync = [r for r in log if r.get('type')=='timesync' and r.get('source_protocol')==2]
    result['dds_timesync_samples'] = len(timesync)
    result['dds_timesync_last'] = timesync[-1] if timesync else None
    result['command_acks'] = [r for r in log if r.get('type')=='ack']
    stamp_lags = [(r['ros_time_us']-r['px4_position_timestamp_us'])/1e6 for r in rows
                  if r.get('ros_time_us') is not None and r.get('px4_position_timestamp_us') is not None]
    result['ros_minus_translated_px4_stamp_s'] = ({'median':statistics.median(stamp_lags),
        'minimum':min(stamp_lags),'maximum':max(stamp_lags)} if stamp_lags else None)
    result['position_basis'] = 'PX4 estimator local NED, not Gazebo ground truth'
    result['acceptance_present'] = (folder/'acceptance.json').exists()
    with (folder/'trajectory.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['monotonic_s','state','north_m','east_m','down_m',
                         'target_n_m','target_e_m','target_d_m','armed','nav_state','heartbeat_sent'])
        for row in rows:
            writer.writerow([row['time'],row['state'],*row['position'],
                             *(row.get('setpoint') or [None,None,None]),
                             row.get('armed'),row.get('nav_state'),row.get('heartbeat_sent')])
    (folder/'metrics.json').write_text(json.dumps(result,indent=2))
    return result

def main():
    report = {'kinematic':metrics(kinematic_rows(ROOT/'reports/simulation/nominal/trajectory.csv')),
              'kinematic_target':metrics(kinematic_rows(ROOT/'reports/simulation/target/trajectory.csv')),
              'sitl':{},'comparison_note':'Metrics are per-run reference tracking errors; no fabricated matched-time PX4 trajectory.'}
    for log in sorted((ROOT/'reports/sitl').glob('*/mission.jsonl')):
        report['sitl'][log.parent.name] = analyze_sitl(log.parent)
    report['sitl_available'] = bool(report['sitl'])
    (ROOT/'reports/trajectory-comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    main()
