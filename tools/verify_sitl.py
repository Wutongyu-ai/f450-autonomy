"""Acceptance based on adapter telemetry logs, not process start or elapsed time."""
import json
import math
import sys
from pathlib import Path

def require(condition, message='SITL evidence check failed'):
    # Acceptance must remain active even when Python is run with -O.
    if not condition:
        raise AssertionError(message)

def verify(folder):
    # A failed re-check must not leave a stale success marker behind.
    (folder/'acceptance.json').unlink(missing_ok=True)
    result = json.loads((folder/'result.json').read_text())
    if result.get('scenario')=='heartbeat_loss':
        records = [json.loads(line) for line in (folder/'mission.jsonl').read_text().splitlines()]
        fault = next(r for r in records if r.get('type')=='fault')
        after = [r for r in records if r.get('time',-1)>=fault['time']]
        require(result['state']=='FAILSAFE_VERIFIED', result)
        require(not any(r.get('type')=='command' for r in after), 'Command sent after injected link loss')
        require(not any(r.get('heartbeat_sent') for r in after), 'Heartbeat sent after injected link loss')
        samples = [r for r in after if r.get('type')=='sample']
        require(any(r['nav_state']==18 for r in samples), 'PX4 AUTO_LAND not observed')
        require(samples[-1]['landed'] and not samples[-1]['armed'], 'Landing/disarming not observed')
        require(0 <= samples[-1]['status_age_s'] <= 0.75, 'Stale final status')
        require(0 <= samples[-1]['land_age_s'] <= 2.5, 'Stale final land detector')
        report = {'passed':True,'scope':'X500 PX4 Offboard heartbeat loss -> native AUTO_LAND',
                  'landing_delay_s':samples[-1]['time']-fault['time']}
        (folder/'acceptance.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report))
        return
    events = result['events']
    states = [e['to'] for e in events]
    require(result['state']=='DONE', result)
    for name in ['PRESTREAM','MODE','ARM','TAKEOFF','HOVER','SQUARE','RETURN','LAND','DONE']:
        require(name in states, f'Missing stage {name}')
    require(states.count('SQUARE')==4, 'Four square legs required')
    samples = [json.loads(line) for line in (folder/'mission.jsonl').read_text().splitlines()]
    sync = [r for r in samples if r.get('type')=='timesync' and r.get('source_protocol')==2]
    require(len(sync)>=2, 'Insufficient DDS timesync evidence')
    samples = [row for row in samples if row.get('type')=='sample']
    flight = [r for r in samples if r['state'] in {'TAKEOFF','HOVER','SQUARE','TARGET','RETURN'}]
    positions = [row['position'] for row in flight]
    require(positions and all(all(isinstance(v,(int,float)) and math.isfinite(v) for v in p) for p in positions), 'Invalid flight positions')
    require(all(r['valid'] and 0 <= r['position_age_s'] <= 0.75 for r in flight), 'Invalid/stale flight position')
    require(any(r['armed'] and r['offboard'] for r in flight), 'Armed Offboard not observed')
    require(min(p[2] for p in positions) < -2.5, '3 m takeoff not observed')
    require(max(p[0] for p in positions)-min(p[0] for p in positions)>3, 'North traversal missing')
    require(max(p[1] for p in positions)-min(p[1] for p in positions)>3, 'East traversal missing')
    final = samples[-1]
    require(final['state']=='DONE' and final['landed'] and not final['armed'], 'Final landing/disarming not observed')
    require(0 <= final['status_age_s'] <= 0.75 and 0 <= final['land_age_s'] <= 2.5, 'Stale final telemetry')
    heartbeat_times = [r['time'] for r in samples if r.get('heartbeat_sent')]
    require(len(heartbeat_times)>20, 'Insufficient heartbeat evidence')
    max_gap = max(b-a for a,b in zip(heartbeat_times,heartbeat_times[1:]))
    require(max_gap < 0.5, f'Offboard heartbeat gap exceeds 2 Hz boundary: {max_gap}')
    if result.get('config',{}).get('visit_target'):
        require('TARGET' in states, 'Configured ENU target was not visited')
        targets = [r for r in samples if r['state']=='TARGET' and r.get('setpoint')]
        require(targets and math.dist(targets[0]['setpoint'],[2,1,-3])<0.001, 'ENU to NED target mismatch')
    report = {'passed':True,'samples':len(positions),'states':states,
              'dds_timesync_samples':len(sync),'heartbeat_max_gap_s':max_gap,
              'scope':'PX4/Gazebo nominal square mission; not real hardware'}
    (folder/'acceptance.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))

if __name__=='__main__':
    verify(Path(sys.argv[1]))
