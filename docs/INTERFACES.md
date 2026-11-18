# 接口与扩展约定

## V2 增量接口

V2 入口是 `experiment_node.py`，复用下述任务核心和 PX4 DDS 适配器。新的原始视觉输入为
`f450_interfaces/VisualTarget`，话题 `/perception/detections`，包含 Header、map ENU 三维点、confidence、track_id 和 SEARCHING/TRACKING/LOST 状态。
`vision_node.Gateway` 负责坐标标签、时间戳、确认次数和跳点校验，输出原有 `/perception/target_pose` 与新 `/perception/target_status`。
目标访问中若跟踪不再确认，或 Gateway 状态超过 0.6 s 未刷新，则中止任务并降落。目标是可选任务：进入 TARGET 前没有有效目标时跳过访问并返回。

任务取消接口是 `/mission/cancel` 的 `std_msgs/Bool`；`/mission/state` 输出状态字符串。
独立 `observer.py` 仅订阅未修改 PX4 遥测，不发送控制命令。
下文 `mock_target` 和官方 X500 是 V1 基线；V2 使用参数化 `f450_like_*`，见 [模型说明](F450_MODEL.md)。

## 进程与坐标

`f450_mission.core.Mission` 不依赖 ROS；输入 `Telemetry`，输出位置设定点及抽象命令。
`node.py` 负责 DDS、时钟、消息转换和日志；`simulate.py` 是单独的点质量测试器。
PX4 自己执行姿态、角速度、电机控制；伴飞计算机只产生高层任务设定点。

PX4 侧：local NED，单位米，x 北、y 东、z 向下，航向 0 指北。
感知侧：`geometry_msgs/PoseStamped`，话题 `/perception/target_pose`，`frame_id=map`，ENU。
本工程 `map` 原点必须与 PX4 EKF local origin 一致，转换 `(E,N,U) -> (N,E,-U)`。
这不是任意视觉 SLAM map 的自动配准；未来应由 tf2/标定节点先把 camera、lidar、odom 坐标转换到约定 map。
起飞点取首次有效位置，正方形和返航相对该起点生成。

## 模拟视觉输入

`mock_target` 每 0.1 秒发布 ENU `(1,2,3)`，带 ROS 系统时钟时间戳。
默认 `visit_target: false`：接收并记录输入，但不改变正方形任务。
改为 true 后，正方形结束时会使用一个仍有效的目标快照，访问后返航。
动态目标不在飞行途中连续重规划；目标缺失或过期就跳过该阶段。
检查包括 frame、有限数、时间戳年龄、围栏、高度；目标不是 EKF 观测，不会直接注入 PX4 估计器。

后续 OpenCV 检测器可发布同一消息；仅像素坐标不够，需要深度、相机内参、外参和位姿。
激光雷达可接 `sensor_msgs/PointCloud2`，但本项目未实现点云避障、建图或融合。
若未来接入 VIO/外部定位，应单独实现 `/fmu/in/vehicle_visual_odometry` 适配，包含姿态、协方差、延迟和正确 frame；不要把目标检测当作机体定位。

## PX4 DDS

读取 VehicleLocalPosition、VehicleStatus、VehicleLandDetected、VehicleCommandAck、TimesyncStatus；
写入 OffboardControlMode、TrajectorySetpoint、VehicleCommand。
QoS 为 BEST_EFFORT、VOLATILE、depth 1，兼容 PX4 发布端。
话题根据消息类 `MESSAGE_VERSION` 自动追加 `_vN`；此版本 VehicleStatus 使用 `_v1`。
构建时 `tools/check_schemas.py` 对八类消息的字段和常量与固件源码逐项比较，不一致就停止构建。

心跳/设定点 20 Hz，预发送至少 2 秒。模式和解锁命令每秒最多发送一次，
只有状态消息确认成功才进入下一阶段；ACK 记录到日志，不把 ACK 接受直接等同于飞行状态完成。
重复或乱序 PX4 时间戳不刷新接收超时。飞行 watchdog 使用本地 monotonic 时钟。
默认 ROS `use_sim_time=false`，PX4 DDS 时钟同步保持默认设置；不要直接启用模拟时钟却不提供 `/clock`。
该模式要求 Gazebo 实时因子接近 1，启动脚本固定 `PX4_SIM_SPEED_FACTOR=1`。
运行指标记录 ROS 时间与已转换的 PX4 位置时间戳之差，以及 DDS timesync 的 offset/RTT；
这些差值同时包含传输和采样延迟，不应全部解释为时钟误差。
若将来要加速/减速仿真，需要一致切换到 Gazebo `/clock`，并关闭 PX4 的 DDS 时间同步，不能只改一个节点。

## 异常与边界

位置或状态超过 0.75 秒未更新、落地检测超过 2.5 秒未更新，估计器 xy/z reset counter 变化，
位置为 NaN/Inf、越界、PX4 failsafe、Offboard 丢失、阶段/总时限到期，都会终止任务并请求 LAND。
降落阶段停止 Offboard 心跳，由 PX4 原生模式接管；配置的 Offboard loss 动作为 Land。
只有新鲜 landed=true 且 armed=false 才确认落地，40 秒未确认则 FAILED。
异常任务即使成功落地也保持 FAILED，便于自动验收区分正常完成和异常退出。

落地检测必须使用独立阈值：固定 PX4 源码 `LandDetector.cpp` 在状态不变时仅以 1 Hz 发布，
不能与高频位置遥测共用 0.75 秒超时。已有对应回归测试。

进程崩溃/链路完全断开时，ROS 无法保证 LAND 命令送达，必须依赖 PX4 机载失联动作。
当前位置无效时真实降落也可能依赖估计器剩余能力；本工程没有证明这类真实飞行安全性。
模拟器暂停超过 watchdog 阈值会被视为故障。测试的点质量模型不能检验电机、姿态稳定性或传感器物理模型。

## F450 迁移

V1 真实 SITL 使用官方 `gz_x500`；V2 使用未实测的参数化 `gz_f450_like_*`。两者都不是已经标定的实体 F450 数字模型。
F450 的质量、惯量、轴距、推力曲线、桨、电机/电调延迟、载荷和控制参数需要另行测量与仿真标定。
任务核心可以复用；当前 launcher 明确限定模拟环境，未提供硬件串口、刷写或实体飞行入口。
