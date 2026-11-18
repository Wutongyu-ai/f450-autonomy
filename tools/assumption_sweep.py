"""Analytical sensitivity only. Never uses these outputs as SITL flight evidence."""
import copy
import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from generate_model import properties
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/f450_mission'))
from f450_mission.battery import Battery

def main():
    c=json.loads((ROOT/'config/f450_like.json').read_text()); data=[]
    for payload in (0,.1,.2,.3,.4):
        for voltage in (12,13.2,14.8,16.8):
            x=copy.deepcopy(c); x.update(payload_mass_kg=payload,supply_voltage_V=voltage)
            data.append({'payload_kg':payload,'voltage_V':voltage,**properties(x)})
    out=ROOT/'reports/v2'; out.mkdir(parents=True,exist_ok=True)
    (out/'analytical-sensitivity.json').write_text(json.dumps({'scope':'ASSUMED analytical only; not dynamic simulation or measured battery','samples':data},indent=2))
    fig,axes=plt.subplots(1,2,figsize=(12,4.5))
    for v in (12,13.2,14.8,16.8):
        rows=[x for x in data if x['voltage_V']==v]
        axes[0].plot([x['total_mass_kg'] for x in rows],[x['static_thrust_weight_ratio'] for x in rows],marker='o',label=f'{v} V')
    axes[0].axhline(1,color='red',ls='--'); axes[0].set(xlabel='Assumed total mass (kg)',ylabel='Static maximum thrust / weight',title='Static capability, not stability proof')
    traces=[]
    for current in (10,20,30):
        b=Battery(); rows=[]
        for t in range(601):
            v=b.step(current,0 if t==0 else 1); rows.append({'s':t,'voltage_V':v,'soc':b.soc})
        traces.append({'current_A':current,'trace':rows})
        axes[1].plot([r['s'] for r in rows],[r['voltage_V'] for r in rows],label=f'{current} A')
    axes[1].set(xlabel='Time (s)',ylabel='Assumed terminal voltage (V)',title='Offline linear battery; NOT coupled to Gazebo')
    for a in axes: a.grid(alpha=.3); a.legend()
    fig.tight_layout(); fig.savefig(out/'assumption-sensitivity.png',dpi=150); plt.close(fig)
    (out/'offline-battery.json').write_text(json.dumps({'scope':'unmeasured offline approximation','traces':traces},indent=2))
    print('20 analytical parameter cases and 3 offline discharge curves; no SITL claims')

if __name__=='__main__': main()
