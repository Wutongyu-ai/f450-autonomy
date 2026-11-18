"""Deterministic point-mass closed-loop simulation; NOT PX4 SITL or rigid-body dynamics."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'f450_mission'))
from f450_mission.core import Config, Mission, Telemetry


def run(scenario='nominal', output=None):
    mission = Mission(Config(visit_target=scenario == 'target'))
    t = Telemetry(valid=True)
    position, velocity = [0.0]*3, [0.0]*3
    dt = 0.05
    landing = False
    rows = []
    faulted = False
    for step in range(8000):
        now = step*dt
        t.position = tuple(position)
        t.position_at = now
        t.status_at = math.floor(now*2)/2  # status at 2 Hz
        t.land_at = math.floor(now)  # land detector at 1 Hz when unchanged
        if mission.state == 'SQUARE' and not faulted and scenario not in {'nominal','target','denied_arm'}:
            faulted = True
        if faulted:
            if scenario == 'telemetry_loss':
                t.position_at = now-2
            elif scenario == 'invalid_position':
                t.valid = False
            elif scenario == 'nan_position':
                t.position = (math.nan,0.0,-3.0)
            elif scenario == 'mode_loss' and mission.state == 'SQUARE':
                t.offboard = False
            elif scenario == 'frame_reset':
                t.reset_counter = (1,0)
            elif scenario == 'geofence':
                t.position = (20.0,0.0,-3.0)
            elif scenario == 'failsafe':
                t.failsafe = True
        if scenario == 'target' and mission.home:
            mission.accept_target((1.0,2.0,3.0),'map',0,now)
        out = mission.tick(now,t)
        rows.append([round(now,3),out.state,*position,*(out.setpoint or ('','','')),out.command or ''])
        if out.state in mission.terminal:
            break
        if out.command == 'offboard':
            t.offboard = True
        elif out.command == 'arm' and scenario != 'denied_arm':
            t.armed = True
        elif out.command == 'land':
            landing, t.offboard = True, False
        if t.armed:
            if landing:
                goal = (position[0],position[1],0.0)
            else:
                goal = out.setpoint or tuple(position)
            # First-order velocity lag, bounded 1.5 m/s and 2 m/s^2.
            error = [goal[i]-position[i] for i in range(3)]
            norm = math.sqrt(sum(v*v for v in error))
            desired = [v*min(1.2,1.5/max(norm,1e-9)) for v in error]
            for i in range(3):
                velocity[i] += max(-2*dt,min(2*dt,desired[i]-velocity[i]))
                position[i] += velocity[i]*dt
            t.landed = position[2] > -0.08
            if landing and t.landed:
                position[2], t.armed = 0.0, False
    result = {'simulator':'deterministic point-mass, not PX4/Gazebo',
              'scenario':scenario,'state':mission.state,'reason':mission.reason,
              'duration_sim_s':round(now,3),'samples':len(rows),'events':mission.events,
              'landing_confirmed':t.landed and not t.armed,
              'square_waypoints_completed':mission.index}
    if output:
        folder = Path(output)/scenario
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        with (folder/'trajectory.csv').open('w',newline='',encoding='utf-8') as stream:
            writer = csv.writer(stream)
            writer.writerow(['time_s','state','north','east','down','target_n','target_e','target_d','command'])
            writer.writerows(rows)
        with (folder/'events.jsonl').open('w',encoding='utf-8') as stream:
            stream.writelines(json.dumps(e)+'\n' for e in mission.events)
    return result


SCENARIOS = ['nominal','target','telemetry_loss','invalid_position','nan_position',
             'mode_loss','frame_reset','geofence','failsafe','denied_arm']

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',default='reports/simulation')
    parser.add_argument('--scenario', choices=SCENARIOS+['all'],default='all')
    args = parser.parse_args()
    results = [run(s,args.output) for s in (SCENARIOS if args.scenario=='all' else [args.scenario])]
    for result in results:
        print(json.dumps({k:v for k,v in result.items() if k!='events'}))
    assert all(r['state'] == ('DONE' if r['scenario'] in {'nominal','target'} else 'FAILED') for r in results)
    assert all(r['landing_confirmed'] for r in results)
