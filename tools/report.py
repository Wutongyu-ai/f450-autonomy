"""Refresh evidence tables without inferring flight success from installation."""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def main():
    outcome = read(ROOT/'reports/native-outcome.json', {})
    lines = ['# 测试与交付报告', '', f'生成时间 UTC：{datetime.now(timezone.utc).isoformat()}', '',
             '## 结论', '', outcome.get('summary', '原生构建/验证尚未形成最终结论，不宣称 SITL 成功。'), '',
             '**X500 仿真与 F450 实际适配不能混淆。F450 质量、惯量、推力模型、动力系统和控制参数尚未完成适配。没有连接真实无人机或进行实体飞行。**', '',
             '## 自动化测试', '', '| 环境 | Python | 测试方法 | 失败 | 错误 | 跳过 |', '|---|---|---:|---:|---:|---:|']
    for p in sorted((ROOT/'reports').glob('unit-*/summary.json')):
        d = read(p)
        lines.append(f"| {p.parent.name} | {d['python'].split()[0]} | {d['tests']} | {d['failures']} | {d['errors']} | {d['skipped']} |")
    lines += ['', '各平台运行的是同一套测试，不能将数量相加。原 19 项保留，新增路径指标与验收防误报测试。十个运动学场景包含在闭环子测试中。原始执行时间和输出见 reports/unit-*/。', '',
              '## 运动学仿真', '', '点质量模型，0.05 s 固定步长，1.5 m/s 速度上限，每轴 2 m/s² 加速度上限。模拟时间不等于墙钟时间；不包含 PX4、DDS 或 Gazebo 刚体动力学。', '',
              '| 场景 | 最终状态 | 模拟秒 | 方形边数 | 确认落地 | 原因 |', '|---|---|---:|---:|---|---|']
    for p in sorted((ROOT/'reports/simulation').glob('*/summary.json')):
        d = read(p)
        lines.append(f"| {d['scenario']} | {d['state']} | {d['duration_sim_s']} | {d['square_waypoints_completed']} | {d['landing_confirmed']} | {d['reason'] or '正常完成'} |")
    lines += ['', '异常场景 FAILED 是预期任务终止；denied_arm 从未离地，不能称为空中紧急降落。', '',
              '## 实际 SITL 结果', '', '| 运行目录 | 状态 | 验收通过 | 原因 |', '|---|---|---|---|']
    runs = sorted((ROOT/'reports/sitl').glob('*/result.json'))
    for p in runs:
        d = read(p)
        a = read(p.parent/'acceptance.json', {})
        lines.append(f"| {p.parent.name} | {d['state']} | {a.get('passed', False)} | {d.get('reason', '')} |")
    if not runs:
        lines.append('| 无完整任务结果 | 未验证 | 无 | 见环境记录 |')
    lines += ['', '安装完成、进程启动和单元测试通过均不等于实际飞行成功。运行证据保存于 reports/sitl/，含 PX4/ROS/Agent 日志、DDS QoS、JSONL、参数和本次 ULog（若生成）。失联场景必须停止所有命令并观察 PX4 自主 AUTO_LAND，主动发送 LAND 不算通过。', '',
              '### PX4 二进制日志独立核验', '',
              '| 运行目录 | ULog 证实飞行 | 日志 dropout 数 |', '|---|---|---:|']
    for name, d in read(ROOT/'reports/ulog-audit.json', {}).items():
        lines.append(f"| {name} | {d['binary_log_flight_verified']} | {sum(x['dropout_count'] for x in d['logs'])} |")
    lines += ['', '该检查直接读取 PX4 ULog 的模式、解锁和落地状态，并检查 Gazebo 真值 NED 位移；不是重复读取任务状态机的完成标志。真值 CSV 一并保存，但下方航迹误差仍使用明确标注的估计位置。', '',
              '## 航迹对照', '', '下表指标来自实际生成的轨迹。目标点距离包含航段切换，不是稳态误差。SITL 使用 PX4 估计位置，不代表 Gazebo 真值定位精度。', '',
              '| 数据 | 正方形路径 RMSE (m) | 路径最大值 (m) | 目标点距离 RMSE (m) |', '|---|---:|---:|---:|']
    comp = read(ROOT/'reports/trajectory-comparison.json', {})
    for name, d in {'kinematic/nominal':comp.get('kinematic', {}), 'kinematic/target':comp.get('kinematic_target', {}), **comp.get('sitl', {})}.items():
        path, target = d.get('square_reference_path_distance') or {}, d.get('setpoint_distance') or {}
        fmt = lambda v: f'{v:.4f}' if v is not None else '不可用'
        lines.append(f"| {name} | {fmt(path.get('rmse_m'))} | {fmt(path.get('max_m'))} | {fmt(target.get('rmse_m'))} |")
    if not comp.get('sitl_available'):
        lines += ['', '**无真实 SITL 航迹，无法计算实测对照差异。**']
    lines += ['', '### 通信与时间观测', '',
              '| 运行目录 | DDS 同步样本 | 心跳平均 Hz | 最大心跳间隔 ms | ROS 减转换后位置时间戳中位差 ms |',
              '|---|---:|---:|---:|---:|']
    for name, d in comp.get('sitl', {}).items():
        hz = d.get('heartbeat_mean_hz')
        gap = d.get('heartbeat_max_gap_s')
        lag = (d.get('ros_minus_translated_px4_stamp_s') or {}).get('median')
        fmt = lambda v: f'{v:.3f}' if v is not None else '不可用'
        lines.append(f"| {name} | {d['dds_timesync_samples']} | {fmt(hz)} | {fmt(gap*1000 if gap is not None else None)} | {fmt(lag*1000 if lag is not None else None)} |")
    lines += ['', '位置时间戳差包含采样和传输延迟，不是纯时钟同步误差。动态 QoS 图观察到 BEST_EFFORT + TRANSIENT_LOCAL 发布端，ROS 订阅采用兼容设置。历史深度在图 API 中显示 UNKNOWN/0，不据此宣称具体队列深度。心跳中断场景的频率只统计中断之前。']
    lines += ['', '## 构建与网络证据', '',
              '详细阶段状态：reports/native-outcome.json。环境排查、隔离部署和边界见 [续作记录](docs/VALIDATION_CONTINUATION.md)。所有 native-*.log 与此前 Docker 失败日志均保留。首次交付报告另存 reports/initial-test-report.md。', '',
              '## 复现入口与范围', '',
              '原生 WSL 入口见 [NATIVE_WSL.md](docs/NATIVE_WSL.md)，Docker 入口仍保留。源码提交固定；系统包、pip 和 Agent 传递源码版本保存于构建清单。依赖仓库并非全部不可变快照，压缩包不是离线系统镜像，不声称逐字节可复现。', '',
              '八类 PX4 消息与固定固件源码匹配（reports/schema-check.txt），静态匹配不能替代 DDS 实测。相机图像、OpenCV、激光雷达、VIO/SLAM、图形窗口及 F450 硬件未由这些结果证明完成。', '']
    (ROOT/'TEST_REPORT.md').write_text('\n'.join(lines), encoding='utf-8')
    print('Wrote TEST_REPORT.md from observed artifacts')


if __name__ == '__main__':
    main()
