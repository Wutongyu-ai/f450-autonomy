"""Post-run plots from frozen campaign evidence, independent of acceptance decisions."""
import json
import csv
from pathlib import Path
from collections import defaultdict
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parents[1]
c=sorted((root/'evidence').glob('acceptance-*'))[-1]
runs=json.loads((c/'results.json').read_text())
fig,axes=plt.subplots(2,2,figsize=(11,7),constrained_layout=True)
for i,r in enumerate(runs):
    folder=c/r['run']
    if r['case']=='low':
        power=list(csv.DictReader((folder/'power.csv').open()))
        t=[float(p['steady_s'])-float(power[0]['steady_s']) for p in power]
        ax=axes[0,0]; ax.plot(t,[float(p['volts']) for p in power],label='Terminal voltage (V)')
        bx=ax.twinx(); bx.plot(t,[100*float(p['soc']) for p in power],color='darkorange',label='SOC (%)')
        bx.axhline(15,color='gray',linestyle='--'); ax.set(xlabel='Run time (s)',ylabel='Voltage (V)',title='Loaded pack, accelerated discharge')
        bx.set_ylabel('SOC (%)',color='darkorange')
        ax=axes[0,1]
        ax.plot(t,[float(p['requested_max']) for p in power],label='Requested')
        ax.plot(t,[float(p['applied_max']) for p in power],label='Applied')
        ax.set(xlabel='Run time (s)',ylabel='Fastest motor demand (rad/s)',title='Voltage-dependent speed'); ax.legend()
    if r['case']=='image':
        paths=list(folder.rglob('*groundtruth.csv'))
        if paths:
            rows=list(csv.DictReader(paths[0].open())); axes[1,0].plot([float(p['east_m']) for p in rows],[float(p['north_m']) for p in rows],label='Image run '+str(i+1))
    if r['case']=='soak':
        res=json.loads((c/f'{i+1}-rss.json').read_text())
        axes[1,1].plot([p['t']-res[0]['t'] for p in res],[sum(q[2] for q in p['processes'])/2**20 for p in res],label='Endurance run '+str(i+1))
axes[1,0].set(xlabel='East (m)',ylabel='North (m)',title='Gazebo ground truth with image target'); axes[1,0].set_aspect('equal')
axes[1,1].set(xlabel='Host elapsed time (s)',ylabel='Sum of process RSS (MiB)',title='Process tree, including startup and cleanup')
for ax in axes[1]: ax.legend()
fig.savefig(root/'evidence/v3-performance.png',dpi=150)
