# V2 实验、故障注入和验收解释

所有实验运行于已有 F450-SITL Ubuntu 22.04 WSL，使用 headless Gazebo，PX4 和 ROS 2 位于仅有 loopback 的独立网络命名空间。没有硬件连接。V1 日志不覆盖。

`config/experiment-matrix.json` 定义 54 项初始实验配置，并追加一项视觉 Gateway 退出测试，共 55 种配置。重复实验不共享 PX4 参数文件：旧参数先保存到该次运行的 `prior-rootfs-state`，然后从官方机型默认值和明确覆盖项重新开始。参数变化只限模型分配、分析计算的悬停前馈、有限速度/位置增益、日志设置和明确的故障注入。未使用强制解锁、禁用估计器检查或绕过 failsafe。

每次启动需要正常的有效位置、状态和落地遥测。V1 的无 QGC 仿真基线配置继续使用，读回值保存在日志中。它不是实机通信安全配置。

## 注入层级

| 场景 | 注入条件 | 能证明什么 |
|---|---|---|
| telemetry_delay | 悬停后 ROS 位置回调延迟 1.2 s | 接收间断与过期源时间戳保护；不是网络延迟整形 |
| telemetry_loss / return_telemetry_loss | 悬停/返回时停止向任务核心递送位置 | 接收层 watchdog 与安全降落 |
| position_invalid | ROS 消费端 xy_valid=false | 任务对无效定位标志的处理；不是 EKF 真实失效 |
| estimator_reset | ROS 消费端位置重置计数递增 | 坐标原点变更检测；不是实际 PX4 EKF 重置 |
| heartbeat_burst | 暂停发布心跳 0.3 s | 短间隔异常是否可容忍 |
| heartbeat_loss | 悬停后永久停止控制心跳，不发 LAND | PX4 原生 Offboard 失联保护 |
| node_exit | 悬停后进程以 77 退出 | 伴飞节点退出后的 PX4 独立保护 |
| agent_restart | 核对 PID 后使本次 Agent 崩溃，3 s 后重启；任务保持只观察不发控制命令 | DDS 中断、重新建立连接及 PX4 原生保护，不能自动恢复原航线；主动遥测 watchdog 另由接收中断场景验证 |
| cancel | 向真实 ROS `/mission/cancel` 发布 Bool | 中途取消、落地退出 |
| route_breach | 将下一航点改到 100 m | 发送之前的航线边界检查 |
| land_command_drop | 丢弃任务 LAND 命令并停止心跳 | 原生失联降落是否能接管 |
| mode_reject | 请求 AUTO main=4、非法 submode=255 | 飞控拒绝 ACK 后不解锁，任务超时退出；初版 unknown main=255 得到 ACK 接受但未切换，记录另行保留 |
| battery_low | 改变原生 SIM_BAT_DRAIN 与 MIN_PCT | PX4 模拟 SOC 低电量保护；无实际电气动态 |
| gps_loss | 悬停时将 SIM_GPS_USED 改为 0，最多观察 30 s | gz_bridge 原生模拟 GPS 无 fix，ULog 必须看到 3D fix→无 fix；这是传感器输入故障而非接收层标志修改 |
| coordinate_error | 检测消息使用 camera_optical 而非 map | 拒绝错误坐标标签，不证明错误标签下数值也能被识别 |
| target_jump | 相同 track_id 目标突然跳到 x=10 m | 视觉跳点过滤和超时安全退出 |
| vision_loss | TARGET 阶段停止检测发布 | 目标丢失后安全退出 |
| gateway_exit | TARGET 阶段视觉 Gateway 进程以 78 退出 | 状态话题停止刷新后中止任务，检测源继续运行也不能掩盖 Gateway 失效 |
| disturbance | 世界 ENU x 方向 2 N 外力持续 2 s | 适度外力下的姿态和跟踪响应；不是风场标定 |

## 如何读结果

任务状态 `FAILED` 可以表示按预期取消任务并安全落地，不能简单视为保护失败。相反，进程返回 0 也不能单独证明飞行成功。`acceptance-v2.json` 同时读取独立观察节点和二进制 ULog。原生保护场景须看到 PX4 failsafe、AUTO_LAND，以及落地解除武装；还检查首次 AUTO_LAND 早于外部 LAND，防止主动指令掩盖保护。

`observer.jsonl` 是独立节点对未修改 PX4 遥测的记录，控制节点退出不会使观察节点停止。ULog 是另外一条证据链。没有证据、注入不支持或仅生成了代码的项目不能归入 A 级通过。

轨迹误差分两类：任务日志记录相对目标点距离和正方形线段误差；ULog 独立对 Gazebo 真值与 PX4 轨迹设定线段计算误差。目标点切换后距离较大是正常飞行过程，不能把它误称为稳态定位精度。高度超调相对该场景设定高度，返回误差为最终地面水平位置相对初始位置。模型来源和估计器/真值坐标差异必须一并说明。

心跳间隔统计来自实际 ROS publisher 调用；它不等同于逐包 DDS 到达时间。永久停止后的静默另记录 `last_heartbeat_to_observed_safe_s`，不能只用停止之前的最大间隔描述失联。原生 Offboard 接管由 PX4 ULog 独立确认。

重复实验配置中的 `seed` 是预留记录，目前启动器未向 `gz sim --seed` 传入该值。不得声称噪声序列固定或逐位确定性复现。当前复现承诺是固定源码、参数、场景与统计方法，实际重复差异如实报告。

## 有限参数搜索

原始 MPC_XY_P=0.95，候选 0.75 和 1.15；两个模型 base/payload 各重复两次。允许搜索边界为 0.6–1.2，拒绝未知参数和越界数值。其余速度等约束在 `tools/prepare_experiments.py`。逐次全参数读回保留，没有在一次试验中临时手动“调到能飞”。对比完成率、误差、超调、倾角和保护，不以单次最小误差选择实机参数。结果只对这些假设模型和任务有效；未经真实测量不能形成实机整定推荐。
