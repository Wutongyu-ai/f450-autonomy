# V2 中文运行与故障排查

## 日常入口

在工程根目录的 PowerShell 执行：

```powershell
./scripts/v2.ps1 check
./scripts/v2.ps1 build
./scripts/v2.ps1 run -Experiment nominal_r01
./scripts/v2.ps1 matrix
./scripts/v2.ps1 test
./scripts/v2.ps1 report
./scripts/v2.ps1 package
```

`check` 只读检查；`build` 增量编译已有环境并安装本工程命名的模型，不重新安装 Ubuntu/PX4。`run` 一键启动 Agent、PX4 SITL、Gazebo、视觉模拟源、观察节点和任务；结束后保存日志并清理本次进程组。故障实验可能按预期返回非零，最终验收以报告为准。

`matrix` 顺序执行尚无结果的配置，失败尝试也保留并默认跳过，避免无限重试。需要明确重跑时用 `run -Experiment <id>`，会创建新时间戳目录，不覆盖旧记录。不要同时启动多个实例共享同一 PX4 rootfs。

交付包已附带历史记录，因此默认 matrix 会跳过它们。如需重新执行整批并保留历史：`./scripts/v2.ps1 matrix -RepeatAll`（WSL 使用 `python3 tools/manage.py matrix --repeat-all`）。这会花费较长时间并生成新的 ULog。

WSL 内可从项目根目录执行 `python3 tools/manage.py <action> --experiment <id>`。无需 Docker；现有环境的安装与版本记录在 `docs/NATIVE_WSL.md` 和 `reports/native-versions/`。

运行批量实验前确保有足够磁盘空间。ULog 与源码快照应保留，分析可反复执行，不重新飞行。压缩包包含源码和日志，不包含完整 Ubuntu VHDX、ROS apt 缓存或 PX4 编译树，不能被称为离线系统镜像。

性能实验期间尽量避免同时编译或批量解析全部 ULog，以降低主机负载对实时调度的影响。建议飞行结束后运行 report。分析器按自身源码 SHA 和原始 ULog 的大小/修改时间缓存解析结果；原日志或分析代码变化时会重新解析。

## 日志路径

`reports/v2/sitl/<UTC>-<experiment>-<pid>/` 包含：

- `experiment.json`、`model-parameters.json`：任务和假设模型。
- `requested-px4-parameters.json`、`all-parameters.txt`、BSON：期望与实际参数。
- `source-snapshot/`、`source-sha256.json`：该次飞行控制源文件。
- `mission.jsonl`：20 Hz 状态、坐标、时间同步、命令及 ACK。
- `observer.jsonl`、`observer-summary.json`：独立原始遥测和最终安全状态。
- `vision.jsonl`：接受/拒绝视觉输入的原因。
- `px4.log`、`agent.log`、`ros.log`、`fault-command.log`：进程诊断。
- `ulog/**/*.ulg`：PX4 二进制日志；CSV、验收和指标由分析脚本生成。

## 常见问题

| 现象 | 排查顺序 |
|---|---|
| `check` 失败 | 查看缺少项；确认是 F450-SITL 而非旧 Ubuntu；不要修改旧发行版 |
| PX4 45 秒内未 ready | 看 px4.log、模型名称、gz 版本、进程退出及资源；保留失败记录 |
| 预飞拒绝解锁 | 看 PX4 的具体 health/preflight 原因和参数读回；禁止 force arm |
| DDS 有 topic 但任务 WAIT | 看发布/订阅 QoS、消息版本后缀、位置/状态有效性、Timesync |
| 模式请求被拒绝 | 看 ACK 和真实 nav_state；未确认模式不会解锁 |
| 任务 FAILED 但已落地 | 判断是否为预期故障；查看 acceptance-v2 的每项检查 |
| 节点异常退出 | 独立 observer 与 ULog 是否证明原生降落；不能把退出码 77 当飞行失败或成功的唯一依据 |
| 定位 reset / 过期 | 检查源时间戳与接收时间，不用新的接收时间掩盖旧数据 |
| 视觉无目标 | 检查 frame=map、时间戳、置信度、track_id 和确认次数；不要跳过过滤器 |
| 原生故障注入无效 | 看 fault-command.log 与进程退出码；不支持时记未验证，不伪造 failsafe |
| ULog 缺失 | 检查 logger、SDLOG_MODE、清理复制日志步骤；无二进制证据不得冒充完整验收 |
| 还有仿真进程 | 使用 `tools/check_runtime_cleanup.py` 检查；先确认当前没有合法运行，再按本次 PID/进程组处理，不全局杀掉用户进程 |

## 视觉接口接入

`f450_interfaces/msg/VisualTarget.msg` 使用带时间戳的 map ENU 米制目标点、置信度、track_id 和跟踪状态。Gateway 三帧确认后发布 `/perception/target_pose`，另发布 `/perception/target_status`。消息回放、未来/过期时间戳、错误坐标标签、低置信度和异常跳点被拒绝。

一键实验读取 `config/vision.json`，每次实际阈值保存到 `vision-configuration.json`。独立启动 Gateway 可用 `F450_VISION_CONFIG` 指定同格式文件，或用 ROS 参数覆盖；`src/f450_mission/config/vision.yaml` 提供 ROS 参数文件示例。

未来 OpenCV/深度相机/激光雷达模块只替换检测消息生产端，飞行任务无需依赖图像库。单目像素坐标不能直接转换为三维 map 位置；必须有相机模型、外参、位姿及深度/几何约束。当前模拟检测器没有图像识别或硬件标定。

目标丢失时任务中止并请求安全降落，未自动追逐未确认目标或恢复中断航线。通信恢复后也不自动重新解锁。
