"""Generate tables and plots from actual V2 artifacts; missing evidence stays missing."""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'reports/v2'

def fmt(v): return '—' if v is None else f'{v:.3f}'
def main():
    runs=json.loads((OUT/'results.json').read_text()); groups=defaultdict(list)
    for r in runs: groups[r['experiment'].get('id',r['run']).rsplit('_r',1)[0]].append(r)
    summary={}
    for name,rows in groups.items():
        values=defaultdict(list)
        for r in rows:
            if not r['ulog'] or not r['acceptance']['passed']: continue
            a=max(r['ulog'],key=lambda x:x['groundtruth_samples'])
            for k in ('max_height_m','altitude_overshoot_m','final_return_error_m','max_tilt_deg','armed_duration_s'):
                if a.get(k) is not None: values[k].append(a[k])
            path=a.get('horizontal_leg_reference_path_error')
            if path: values['path_rmse_m'].append(path['rmse_m']); values['path_max_m'].append(path['max_m'])
            for k in ('duration_s','heartbeat_max_gap_s','heartbeat_mean_hz'):
                if r['metrics'].get(k) is not None: values[k].append(r['metrics'][k])
        summary[name]={'attempts':len(rows),'passed':sum(r['acceptance']['passed'] for r in rows),
            'mission_completed':sum(r['acceptance'].get('task_state')=='DONE' for r in rows),
            'safe_state_confirmed':sum(r['acceptance']['checks'].get('observer_safe',False) for r in rows),
            'metrics':{k:{'mean':statistics.mean(v),'min':min(v),'max':max(v),'sample_stddev':statistics.stdev(v) if len(v)>1 else None,'n':len(v)} for k,v in values.items()}}
    (OUT/'aggregate.json').write_text(json.dumps(summary,indent=2))
    lines=['# V2 实际运行报告', '', '生成时间：'+datetime.now(timezone.utc).isoformat(), '',
           f'已分析 {len(runs)} 次真实 SITL 运行；按证据规则通过 {sum(r["acceptance"]["passed"] for r in runs)} 次。未通过与未支持项目完整保留，不能归入 A 级通过。', '',
           '模型为未实测的 F450-like。所有结果仅适用于所记录假设、PX4 版本及场景。两三次重复远不足以证明系统可靠性；成功比例是本批实验描述统计。', '',
           '## 分组统计', '', '| 场景 | 验收通过/尝试 | 任务完成/尝试 | 安全状态/尝试 | 真值路径 RMSE 均值 m | RMSE 范围 m | 最终距起点均值 m | 最大发布心跳间隔 s |',
           '|---|---:|---:|---:|---:|---|---:|---:|']
    for name,g in summary.items():
        m=g['metrics']; p=m.get('path_rmse_m',{})
        lines.append(f"| {name} | {g['passed']}/{g['attempts']} | {g['mission_completed']}/{g['attempts']} | {g['safe_state_confirmed']}/{g['attempts']} | {fmt(p.get('mean'))} | {fmt(p.get('min'))}–{fmt(p.get('max'))} | {fmt(m.get('final_return_error_m',{}).get('mean'))} | {fmt(m.get('heartbeat_max_gap_s',{}).get('max'))} |")
    lines+=['','计数保留所有尝试；性能均值仅使用满足验收的尝试，避免无效故障注入混入性能结论。真值路径指标使用 ULog 中 Gazebo groundtruth 与 trajectory_setpoint，按水平运动线段计算。不同故障提前退出会减少样本，不能直接把其低误差与完整航线比较。故障场景通常就地降落，最终距起点不等于返回航线跟踪误差。`aggregate.json` 还包含标准差、超调、倾角和任务时长。','',
            '## 逐次故障与失败记录','','| 实验 | 注入及日志 | 实际任务反应 | PX4 failsafe | 独立安全状态 | 验收/未通过条件 |','|---|---|---|---|---|---|']
    for r in runs:
        if not r['experiment'].get('fault') and r['acceptance']['passed']: continue
        v=r['acceptance']; failed=', '.join(k for k,x in v['checks'].items() if not x)
        folder='sitl/'+r['run']
        reaction=(v.get('task_state') or f"进程退出 {r.get('process_exit_code')}")+' / '+(v.get('task_reason') or '查看原始状态日志')
        lines.append(f"| {r['experiment'].get('id')} | [{v['fault'] or '无注入'}]({folder}/mission.jsonl) | {reaction} | {any(a['failsafe'] for a in r['ulog'])} | {v['checks']['observer_safe']} | {'PASS' if v['passed'] else failed} |")
    lines+=['','详见每次运行 `acceptance-v2.json`、`ulog-audit-v2.json`、`observer.jsonl`、`fault-command.log` 和原始 `.ulg`。接收端定位注入不等同于 PX4 EKF 内部故障，具体范围见 [实验设计](../../docs/V2_EXPERIMENTS.md)。','',
            '## 参数整定记录','','原始 MPC_XY_P=0.95；仅搜索 0.75、1.15。各次完整参数请求及读回随日志保存。下面只展示实际已完成的匹配模型结果，不自动替换基准增益。','',
            '| 模型 | P | 通过/尝试 | 路径 RMSE 均值 m | 最大倾角均值 ° |','|---|---:|---:|---:|---:|']
    for model,base in [('base','nominal'),('payload','payload')]:
        for gain,name in [(.95,base),(.75,f'tune_p0.75_{model}'),(1.15,f'tune_p1.15_{model}')]:
            g=summary.get(name)
            if not g: continue
            lines.append(f"| {model} | {gain} | {g['passed']}/{g['attempts']} | {fmt(g['metrics'].get('path_rmse_m',{}).get('mean'))} | {fmt(g['metrics'].get('max_tilt_deg',{}).get('mean'))} |")
    lines+=['','未开展全参数系统辨识或实机整定。基准值保留；即使某候选在两种模型中误差更低，也只作为进一步仿真候选，不输出实机可用结论。','']
    for model,baseline in [('base','nominal'),('payload','payload')]:
        candidate=summary.get(f'tune_p0.75_{model}'); original=summary.get(baseline)
        if candidate and original:
            c=candidate['metrics']; b=original['metrics']
            before=b.get('path_rmse_m',{}).get('mean'); after=c.get('path_rmse_m',{}).get('mean')
            if before and after is not None:
                extra=c['armed_duration_s']['mean']-b['armed_duration_s']['mean']
                lines.append(f'- {model}：P=0.75 的路径 RMSE 均值 {after:.3f} m，对照 P=0.95 为 {before:.3f} m，样本均值降低 {(1-after/before)*100:.1f}%；解锁至解除武装时长平均增加 {extra:.2f} s。')
    lines+=['','这些是小样本、未配对固定噪声序列下的观测，不能证明统计显著性。P=0.75 可列为后续仿真候选；还需额外扰动、不同载荷和未参与选择的场景检验，因此未自动改写默认参数。','',
            '## 参数变化的解释','',
            '质量增加与电压下降在解析模型中降低最大推重比；惯量和 ESC 响应改变控制动态。实际基准、载荷、惯量和电压场景均应结合误差、超调及完成时间查看，不能仅以单个较小 RMSE 判断机体更稳定。', '',
            '外力场景的两次实际航迹和发布/清除日志均保留；它是受控的 2 N 外力请求，不是已标定的真实风场。故障就地降落也不要求回到起点，因此最后距起点较大并不自动意味着落地保护失败。','',
            '## 与 V1 运动学仿真对照','']
    prior=ROOT/'reports/trajectory-comparison.json'
    if prior.exists():
        kin=json.loads(prior.read_text()).get('kinematic',{})
        lines += ['V1 点质量运动学基准的正方形线段误差：`'+json.dumps(kin.get('square_reference_path_distance'),ensure_ascii=False)+'`。', '',
                  'V2 增加刚体、电机响应、姿态控制和传感器估计，因此不能期望匹配同一轨迹。运动学结果用于任务逻辑回归；V2 ULog 才提供刚体真实 SITL 证据。两者不是同一物理模型，未将差异解释为实机误差。']
    lines+=['','## A / B / C 边界','','- A：本报告明确 PASS 的实际实验，以及 `unit-windows` / `unit-linux` 中实际执行的测试。失败实验的执行记录也是真实证据，但不属于“通过”。','- B：尚未通过的场景、原生 EKF 内部重置注入、连续电池电气—机械耦合、真实图像识别算法、完整噪声固定种子重放及长期可靠性验证。','- C：实际 F450 参数测量、硬件驱动/输出映射、传感器标定、无桨台架和受控实飞。','',
            '![实际轨迹](trajectory-overview.png)','', '![误差对比](performance.png)','',
            '![保护状态时间线](failsafe-timeline.png)', '',
            '保护时间线来自独立观察节点；超过 1 s 的遥测空白不插值，绿色虚线是该节点确认安全状态的时刻。原生接管结论另由 ULog 验收。']
    (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    selected=[r for r in runs if r['experiment'].get('id') in ('nominal_r01','payload_r01','cg_r01','vision_target_r01','disturbance_r01')]
    for r in selected:
        paths=list((OUT/'sitl'/r['run']).rglob('*-groundtruth.csv'))
        if not paths: continue
        data=np.genfromtxt(paths[-1],delimiter=',',names=True)
        if data.size<2: continue
        label=r['experiment']['id']; x=data['east_m']; y=data['north_m']; z=-data['down_m']
        axes[0].plot(x,y,label=label); axes[1].plot((data['timestamp_us']-data['timestamp_us'][0])/1e6,z-z[0],label=label)
    axes[0].set(xlabel='East (m)',ylabel='North (m)',title='Gazebo ground truth, actual ULog'); axes[0].axis('equal')
    axes[1].set(xlabel='ULog elapsed (s)',ylabel='Height above initial position (m)',title='Altitude response')
    for ax in axes: ax.grid(alpha=.3); ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(OUT/'trajectory-overview.png',dpi=150); plt.close(fig)
    names=[n for n,g in summary.items() if g['metrics'].get('path_rmse_m') and not any(r['experiment'].get('fault') for r in groups[n])]
    fig,ax=plt.subplots(figsize=(max(10,len(names)*.6),5))
    vals=[summary[n]['metrics']['path_rmse_m']['mean'] for n in names]
    std=[summary[n]['metrics']['path_rmse_m']['sample_stddev'] or 0 for n in names]
    ax.bar(names,vals,yerr=std,capsize=3); ax.set(ylabel='Path RMSE (m), mean +/- sample SD',title='Actual repeated SITL runs; assumed models')
    ax.tick_params(axis='x',labelrotation=60); ax.grid(axis='y',alpha=.3); fig.tight_layout(); fig.savefig(OUT/'performance.png',dpi=150); plt.close(fig)
    selected={}
    for r in runs:
        fault=r['experiment'].get('fault')
        if fault in {'heartbeat_loss','agent_restart','node_exit','battery_low','gps_loss'} and r['acceptance']['passed']: selected[fault]=r
    if selected:
        fig,axes=plt.subplots(len(selected),1,figsize=(11,2.6*len(selected)),squeeze=False,constrained_layout=True)
        sources={}
        for ax,(fault,r) in zip(axes[:,0],selected.items()):
            folder=OUT/'sitl'/r['run']; sources[fault]=r['run']
            events=[json.loads(x) for x in (folder/'mission.jsonl').read_text().splitlines()]
            start=next(e['time'] for e in events if e.get('type')=='fault')
            obs=[json.loads(x) for x in (folder/'observer.jsonl').read_text().splitlines()]
            rows=[e for e in obs if e.get('topic')=='vehicle_status' and e['time']>=start-2]
            times=[]; nav=[]; previous=None
            for e in rows:
                if previous is not None and e['time']-previous>1: times.append(previous-start+1e-6); nav.append(float('nan'))
                times.append(e['time']-start); nav.append(e['nav_state']); previous=e['time']
            mapping={4:0,5:1,12:2,14:3,18:4}
            ax.step(times,[mapping.get(v,float('nan')) for v in nav],where='post',marker='.',markersize=3)
            ax.axvline(0,color='red',ls='--',label='injection')
            safe=json.loads((folder/'observer-summary.json').read_text()).get('observed_at')
            if safe is not None: ax.axvline(safe-start,color='green',ls='--',label='safe confirmed')
            ax.set(title=fault,ylabel='PX4 nav state',xlabel='Seconds from injection',yticks=list(range(5)),yticklabels=['Hold','RTL','Descend','Offboard','Land'],ylim=(-.3,4.3)); ax.grid(alpha=.25)
        fig.savefig(OUT/'failsafe-timeline.png',dpi=150); plt.close(fig)
        (OUT/'fault-timeline-sources.json').write_text(json.dumps(sources,indent=2))
    print(f'Report generated from {len(runs)} actual runs')

if __name__=='__main__': main()
