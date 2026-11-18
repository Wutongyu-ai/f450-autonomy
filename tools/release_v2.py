"""Write release metadata from actual report files. Does not fabricate missing evidence."""
from datetime import datetime,timezone
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    runs=json.loads((ROOT/'reports/v2/results.json').read_text())
    matrix=json.loads((ROOT/'config/experiment-matrix.json').read_text())
    actual={r['experiment']['id'] for r in runs}; planned={e['id'] for e in matrix}
    accepted_configs={r['experiment']['id'] for r in runs if r['acceptance']['passed']}
    failed=[{'run':r['run'],'checks':[k for k,v in r['acceptance']['checks'].items() if not v]} for r in runs if not r['acceptance']['passed']]
    units={}
    for platform in ('windows','linux'):
        p=ROOT/f'reports/v2/unit-{platform}/summary.json'
        if p.exists(): units[platform]=json.loads(p.read_text())
    metadata={'version':'0.2.0','generated_utc':datetime.now(timezone.utc).isoformat(),
              'model_scope':'F450-like ASSUMED_NOT_MEASURED; not calibrated F450 hardware',
              'planned_configs':len(planned),'executed_configs':len(actual),'actual_sitl_attempts':len(runs),
              'accepted_attempts':sum(r['acceptance']['passed'] for r in runs),'pending_configs':sorted(planned-actual),
              'configs_with_accepted_attempt':len(planned & accepted_configs),'configs_without_accepted_attempt':sorted(planned-accepted_configs),
              'failed_acceptance':failed,'unit_tests':units,
              'v1_archive_sha256':'6b86afecfba56c5f0711a566ff93542823eb8abf28c4f45ab69e90c283f41a4f'}
    (ROOT/'reports/v2/release.json').write_text(json.dumps(metadata,indent=2))
    lines=['# F450 Autonomy V2 验收报告','',f'生成：{metadata["generated_utc"]}', '',
           '**结论：这是软件与假设 F450-like 模型的 SITL 交付，不是实体 F450 已完成适配。**','',
           'V1 源码及完整记录已先封存，原 ZIP SHA256 为 `'+metadata['v1_archive_sha256']+'`。V1 历史报告见 [原报告](reports/v1-test-report.md)，所有原始 ULog 仍在 `reports/sitl/`。','',
           '## A：实际执行的验证','',
           f'- 真实 PX4 + ROS2 + Gazebo：执行 {len(actual)}/{len(planned)} 个计划配置，共 {len(runs)} 次尝试，{metadata["accepted_attempts"]} 次满足验收。失败尝试见下表，不算通过。',
           f'- 其中 {len(planned & accepted_configs)}/{len(planned)} 个配置具有至少一次通过记录；仍无通过记录的配置：'+(', '.join(metadata['configs_without_accepted_attempt']) or '无。'),
           '- 技术栈沿用 PX4 v1.16.2、ROS2 Humble、Gazebo Harmonic，现有 F450-SITL WSL；未重新部署旧环境。']
    for platform,result in units.items():
        lines.append(f'- {platform}：实际执行 {result["tests"]} 项自动化测试，失败 {result["failures"]}、错误 {result["errors"]}、跳过 {result["skipped"]}。')
    lines += ['- 七种参数化模型、20 组离线参数计算和三条假设电池曲线的范围与实际结果分别记录。离线计算不是飞行验证。','',
              '详细的重复统计、飞行成功比例、故障反应、参数整定对照和图表见 [V2 完整运行报告](reports/v2/REPORT.md)。每次实验保留任务、观察节点、参数读回、源码快照与 ULog。','',
              '修复原因和实际复测结论见 [问题记录](reports/v2/ISSUES.md) 与 [复测验收](reports/v2/FIX_VERIFICATION.md)。','',
              '## 未通过与待修复记录','','| 运行 | 未满足的验收条件 |','|---|---|']
    for f in failed: lines.append('| '+f['run']+' | '+', '.join(f['checks'])+' |')
    if not failed: lines.append('| 已分析运行 | 无未通过验收；不代表尚未执行项目已通过 |')
    lines += ['', '尚未执行的计划配置：'+(', '.join(metadata['pending_configs']) or '无。'),'',
              '## B：实现范围或验证尚不完整','',
              '- 接收侧估计器 reset 注入已实现；不能把它称为 PX4 EKF 实际原点重置。',
              '- 电池离线电气模型和静态低电压电机上限已实现；连续电气—机械耦合尚未实现验证。',
              '- 视觉接口和接入方案已完成；当前使用模拟检测消息，相机图像识别算法、深度恢复及真实传感器融合尚未实现验证。',
              '- Gazebo 固定随机种子尚未接入启动器；重复配置可复现，噪声序列不承诺逐位一致。',
              '- 有限增益搜索仅比较仿真假设，不属于完整控制器优化或实机整定；长期可靠性、极端环境与穷尽故障覆盖未验证。',
              '- Docker 方案保留历史文件；本轮使用已验证的原生 WSL 路径，没有重新声称 Docker 构建通过。','',
              '## C：必须等待硬件和真实测量','',
              '- 实际机架/载荷/电池质量、重心、惯量、推力/反扭矩、ESC 响应和放电曲线。',
              '- 具体飞控输出、传感器校准、相机/激光雷达外参、伴飞计算机供电与热管理。',
              '- 无桨台架、受控实飞和实机可靠性数据。没有操作真实无人机或采购设备。','',
              '对应步骤与前置条件见 [硬件迁移清单](docs/HARDWARE_MIGRATION.md)。','',
              '## 复现入口','', '```powershell','./scripts/v2.ps1 check','./scripts/v2.ps1 run -Experiment nominal_r01','./scripts/v2.ps1 matrix','./scripts/v2.ps1 test','./scripts/v2.ps1 report','```','',
              'ZIP 包含代码、参数、模型和飞行证据，不包含完整 WSL VHDX 或系统包缓存。SHA256 由打包脚本实际计算，不能代替飞行验收。']
    (ROOT/'TEST_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    followup=ROOT/'reports/v2/followup-index.jsonl'
    if followup.exists():
        notes=['# 修复后的实际复测','','原始失败记录保留；此表仅取明确安排的追加尝试。','','| 配置 | 复测原因 | 实际验收 | 日志 |','|---|---|---|---|']
        for line in followup.read_text().splitlines():
            f=json.loads(line); candidates=[r for r in runs if r['experiment']['id']==f['id']]
            if not candidates: continue
            r=candidates[-1]; verdict=r['acceptance']
            notes.append(f"| {f['id']} | {f['reason']} | {'PASS' if verdict['passed'] else 'FAIL: '+', '.join(k for k,v in verdict['checks'].items() if not v)} | [{r['run']}](sitl/{r['run']}/acceptance-v2.json) |")
        (ROOT/'reports/v2/FIX_VERIFICATION.md').write_text('\n'.join(notes)+'\n',encoding='utf-8')
    print(json.dumps({k:metadata[k] for k in ('actual_sitl_attempts','accepted_attempts','pending_configs')},indent=2))

if __name__=='__main__': main()
