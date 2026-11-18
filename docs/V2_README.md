# F450 自主飞行软件基础：PX4 + ROS 2

## V2：在原工程上继续开发

V1 已封存在交付目录的 `baselines/V1/`，旧源码、原始 ULog 和报告保留。V2 继续使用已有 **F450-SITL WSL2**，无需新虚拟机或 Docker 镜像。

新增参数化 **F450-like** 模型、独立视觉目标消息和过滤模块、故障注入、独立观察节点、重复实验与有限参数搜索。模型质量、惯量、动力和电池参数均为明确假设，**尚未完成实体 F450 标定或硬件适配**。

当前实际执行结果以 [V2 测试报告](reports/v2/REPORT.md) 为准；每项 PASS 都对应运行目录和 ULog。完整验收等级见 [TEST_REPORT.md](TEST_REPORT.md)。

本轮实际执行 **55 种配置、61 次 SITL 尝试**，其中 **56 次满足验收**；55 种配置均有通过记录。5 次早期未满足条件的尝试保留，修复与复测过程在报告中逐项列出。Windows 与 WSL 各通过 **44 项自动化测试**。这些有限重复不是实机可靠性认证。

```powershell
./scripts/v2.ps1 check
./scripts/v2.ps1 run -Experiment nominal_r01
./scripts/v2.ps1 matrix
./scripts/v2.ps1 test
./scripts/v2.ps1 report
```

`run` 自动启动 SITL、执行任务、记录日志并清理。`matrix` 会跳过已有尝试；需要复测时显式 `run`，新日志不会覆盖旧日志。V2 路径是 `reports/v2/`。

- [中文运行和故障排查](docs/V2_OPERATIONS.md)
- [模型假设、物理公式和真实测量清单](docs/F450_MODEL.md)
- [实验矩阵、故障注入层级和参数搜索边界](docs/V2_EXPERIMENTS.md)
- [实体 F450 迁移前置条件](docs/HARDWARE_MIGRATION.md)
- [V1 原始报告](reports/v1-test-report.md)

以下保留 V1 技术栈与部署背景。V1 的 X500 成功、V2 的 F450-like 仿真成功、实体 F450 适配完成是三个不同结论。

这是一个独立、以仿真为入口的工程：ROS2 节点、独立任务核心、模拟目标接口、自动化测试、
闭环运动学测试器、PX4/Gazebo 容器及验收脚本均在目录内。
**交付时的实际验证范围见 [TEST_REPORT.md](TEST_REPORT.md)**；不要把点质量测试结果当成 PX4/Gazebo 或 F450 实飞结果。

2026-11-17 续作已在独立 `F450-SITL` WSL2 中完成 **PX4 + ROS2 + Gazebo X500 三项真实闭环验证**：
正常方形航线、ENU 目标访问、Offboard 心跳中断后的原生降落。每项均有任务日志和 PX4 ULog 独立核验。
首次因 X500 默认参数覆盖而被拒绝解锁的失败记录同样保留，修复后未使用强制解锁。
F450 机体与硬件适配仍未完成；X500 成功不等于 F450 可以直接实飞。
实际结果见 `reports/sitl/`、`reports/trajectory-comparison.json`、`reports/ulog-audit.json`；
完整安装版本与传递源码提交在 `reports/native-versions/`。

## 固定技术栈

| 组件 | 选择 |
|---|---|
| Linux | Ubuntu 22.04 amd64 |
| ROS 2 | Humble |
| PX4 | v1.16.2，提交 `54f0455ffcd755534539a7cf33a09a20bf71d29d` |
| Gazebo | Harmonic / gz-sim8 |
| px4_msgs | release/1.16，提交 `392e831c1f659429ca83902e66820d7094591410`，源码随项目提供 |
| XRCE Agent | v2.4.3，提交 `73622810d984349b80bbac0ef55fc0b694d62222`，独立 CMake 构建 |
| Python | 核心代码需要 3.10+，不依赖第三方 pip 包 |

2026-11-17 查阅时 PX4 文档导航已标注 v1.17 stable。本项目选择固定的 v1.16 维护系列，
依照对应版本官方文档选 Humble + Jammy + Harmonic，不使用 PX4 main。
Agent 在独立目录构建；不要把这里的 v2.4.3 直接作为 Humble 工作空间内依赖混合编译。
完整选择及重现性限制见 `versions.json`；系统包补丁版本由构建时仓库决定，并导出到运行日志。
当前不是离线安装包，也不声称基础镜像及所有传递依赖达到逐字节可复现。

官方依据：

- [PX4 v1.16 ROS2 使用指南](https://docs.px4.io/v1.16/en/ros2/user_guide)
- [PX4 v1.16 Ubuntu 开发环境](https://docs.px4.io/v1.16/en/dev_setup/dev_env_linux_ubuntu)
- [PX4 v1.16 Offboard 示例](https://docs.px4.io/v1.16/en/ros2/offboard_control)
- [PX4 v1.16 XRCE Agent 独立构建](https://docs.px4.io/v1.16/en/middleware/uxrce_dds)
- [Gazebo Harmonic Ubuntu 安装](https://gazebosim.org/docs/harmonic/install_ubuntu/)

## 立即运行：无需 ROS/Gazebo

在本项目根目录执行：

```bash
python3 tools/test.py
python3 tools/simulate.py --scenario all
```

Windows 可把 `python3` 换成已安装的 `python`，或运行 `scripts/test.ps1`。
Linux 可执行 `bash scripts/test.sh`。V2 单元测试结果写入 `reports/v2/unit-<系统>/`；运动学测试写入 `reports/simulation/`（历史目录，需保留原结果时先复制）。
在本次检查到的电脑上，Windows 的 `python` 命令是不可用的应用商店占位符；
优先执行新的 `./scripts/v2.ps1 test`，使用专用 F450-SITL 中的 Linux Python，不修改旧 Ubuntu。
所有时间是固定步长的**模拟时间**，模型为带速度/加速度限制的点质量闭环，包含控制器和状态反馈，
不包含 PX4、ROS2 DDS、刚体姿态、电机或 Gazebo 物理引擎。

## 原生 WSL2 入口（无需 Docker）

本次续作增加了独立发行版部署方案：官方 Ubuntu Base 22.04.5，经 SHA256 校验后导入 `F450-SITL`。
安装仅作用于该发行版，不覆盖原有 Ubuntu 环境。详细步骤见 [NATIVE_WSL.md](docs/NATIVE_WSL.md)。
实际安装/飞行进度以测试报告和原始日志为准，存在启动脚本不等于已完成 SITL。

依赖就绪后，在专用发行版内运行已有工程：

```bash
export F450_PROJECT=/mnt/c/path/to/f450_autonomy
bash "$F450_PROJECT/scripts/run_native_suite.sh"
```

验收包含正常航线、ENU 目标访问和 Offboard 心跳中断三个独立场景。
启动器创建仅有 loopback 的网络 namespace；日志增加 DDS QoS、timesync、心跳间隔、模式状态和 PX4 ULog。
`tools/trajectory_metrics.py` 对实际日志计算目标点距离和正方形路径偏差；没有真实日志时明确输出不可用。
`tools/audit_ulog.py` 独立检查二进制日志及 Gazebo 真值位移，`tools/plot_trajectories.py` 生成实际航迹图。
二者所需 pyulog/Matplotlib 已由原生安装流程安装。该套件完成后会自动执行这些分析。

## Docker 入口：完整 PX4 + ROS2 + Gazebo（无图形窗口）

前提：可用的 Linux Docker Engine，或 Windows 的 Docker Desktop Linux 容器模式；建议至少
4 CPU、8 GB 内存及 25 GB 空闲空间。首次构建需联网获取固定 PX4 和 Agent 源码、子模块及系统依赖。

```bash
docker compose build
docker compose run --rm sitl
```

也可以不用 Compose：

```bash
docker build -t f450-autonomy:0.1.0 -f docker/Dockerfile .
mkdir -p reports/sitl
docker run --rm --init --network none --shm-size 1g \
  -v "$(pwd)/reports/sitl:/results" f450-autonomy:0.1.0
```

PowerShell 中手动 `docker run` 时，将挂载参数写成 `-v "${PWD}/reports/sitl:/results"`。
运行时所有 PX4、Agent、ROS2 节点都在同一隔离容器中，`--network none` 保留本地 loopback，
不映射硬件设备、串口或主机网络。不需要 QGroundControl；仅在模拟进程内禁用 RC 输入，
并设定 Offboard 失联降落动作。默认无图形窗口，使用 Gazebo 服务端和软件渲染。

启动脚本自动等待有效遥测、执行任务、检查完成状态并退出。330 秒外层超时不会被当成通过。
日志保存在 `reports/sitl/<UTC时间>-<进程号>/`：

- `px4.log`、`agent.log`、`ros.log`：进程日志。
- `mission.jsonl`：遥测、指令、ACK 和状态转移。
- `result.json`：状态机最终结论。
- `acceptance.json`：只有完整任务验收通过才生成。
- `versions/`：源码版本、apt 包、pip 包、PX4 子模块提交。

容器构建含消息字段检查、colcon 编译和核心测试；任一步失败都会退出。
初次出现构建问题先保留完整输出，不要跳过 schema 检查或随意切换 px4_msgs 到 main。

## 工程结构

```text
src/f450_mission/
  f450_mission/core.py        # 纯 Python 状态机及输入校验
  f450_mission/node.py        # ROS2 / PX4 DDS 适配
  f450_mission/mock_target.py # 模拟感知节点
  launch/                    # ROS2 launch
  config/mission.yaml         # 飞行任务和超时配置
src/px4_msgs/                 # 固定版本、保留原许可证的上游消息源码
tools/                       # 测试、闭环仿真、schema 和 SITL 验收工具
tests/                       # 自动化测试
docker/ + compose.yaml       # Linux 仿真环境
scripts/                     # 启动和测试入口
docs/INTERFACES.md            # 坐标、感知、异常处理和 F450 迁移契约
reports/                     # 实际执行产生的原始证据
versions.json                # 依赖版本及重现性边界
```

## 任务行为

`WAIT → PRESTREAM → MODE → ARM → TAKEOFF → HOVER → SQUARE ×4 → RETURN → LAND → DONE`

默认起飞到相对起点 3 m，悬停 3 秒，执行边长 4 m 的正方形，回到起点上方后交给 PX4 LAND。
正方形四段各自需要连续 0.5 秒进入 0.3 m 到点容差；每段最长 45 秒。
RETURN 是本地位置返回起飞点，不是依赖全球 GPS home 的 PX4 RTL。

可选 `TARGET` 阶段在正方形结束后访问已通过校验的感知目标；修改 YAML 中 `visit_target: true`。
调整配置后重新构建容器；源码开发者可在已有镜像内重新运行 colcon，保持消息与固件版本一致。
`ros2 launch f450_mission mission.launch.py` 可单独启动 ROS 节点，但须已有同容器中的 PX4/Agent，
并设定 `F450_SIMULATION_ONLY=1`。建议日常使用完整启动脚本，以免缺少进程清理和验收。

失联、无效位置、围栏、模式退出、估计器坐标重置和超时走 `ABORT`。
异常任务最终是 FAILED，即使已确认落地；正常任务才是 DONE。
进程意外死亡由 PX4 Offboard-loss 动作兜底，不能把发送过降落命令当成已经安全落地。

本工程当前使用官方 X500 仿真机型验证软件接口；F450 机体动力学参数尚未建模。
没有调用真实硬件，也没有提供实体飞行操作入口。具体扩展契约见 [INTERFACES.md](docs/INTERFACES.md)。
