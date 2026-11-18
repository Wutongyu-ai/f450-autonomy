"""Plot measured SITL logs alongside the kinematic baseline; never synthesize flight data."""
import json
import math
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from trajectory_metrics import kinematic_rows

ROOT = Path(__file__).resolve().parents[1]


def valid(rows):
    return [r for r in rows if r.get('type', 'sample') == 'sample' and r.get('position')
            and all(isinstance(v,(int,float)) and math.isfinite(v) for v in r['position'])
            and r['state'] not in {'WAIT', 'PRESTREAM', 'MODE', 'ARM'}]


def main():
    generated = 0
    for log in sorted((ROOT/'reports/sitl').glob('*/mission.jsonl')):
        records = [json.loads(line) for line in log.read_text().splitlines()]
        rows = valid(records)
        if not rows or not any(r.get('armed') for r in rows):
            continue
        passed = (log.parent/'acceptance.json').exists()
        result = json.loads((log.parent/'result.json').read_text())
        fault = next((r for r in records if r.get('type') == 'fault'), None)
        scenario = 'target' if result.get('config',{}).get('visit_target') else 'nominal'
        baseline = valid(kinematic_rows(ROOT/f'reports/simulation/{scenario}/trajectory.csv'))
        series = [(rows, 'PX4 estimator', '-')]
        if fault is None:
            series.insert(0, (baseline, f'Kinematic {scenario}', '--'))
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
        for data, label, style in series:
            axes[0].plot([r['position'][1] for r in data], [r['position'][0] for r in data], style, label=label)
            axes[1].plot([r['time']-data[0]['time'] for r in data], [-r['position'][2] for r in data], style, label=label)
        goals = [r for r in rows if r.get('setpoint')]
        if goals:
            axes[0].plot([r['setpoint'][1] for r in goals], [r['setpoint'][0] for r in goals], ':', color='gray', label='SITL setpoint')
        axes[0].set(xlabel='East (m)', ylabel='North (m)', title='Local horizontal trajectory')
        axes[0].set_aspect('equal', adjustable='datalim')
        axes[1].set(xlabel='Time since first flight-stage sample (s)', ylabel='Local altitude = -Down (m)', title='Altitude history')
        if fault is not None:
            axes[1].axvline(fault['time']-rows[0]['time'], color='red', linestyle=':', label='Heartbeat stopped')
        for ax in axes:
            ax.grid(True, alpha=0.3)
            ax.legend()
        fig.suptitle(f'X500 SITL — {"accepted" if passed else "not accepted"}\n{log.parent.name}; estimator position, not Gazebo ground truth')
        fig.tight_layout()
        fig.savefig(log.parent/'trajectory.png', dpi=160)
        plt.close(fig)
        generated += 1
    print(f'Generated {generated} plots from recorded SITL flights')


if __name__ == '__main__':
    main()
