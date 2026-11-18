# 官方资料与源码核对记录

查询日期：2026-11-17。没有使用论坛帖子作为兼容性结论依据。

| 决策 | 官方依据 |
|---|---|
| Humble / Ubuntu 22.04 | https://docs.px4.io/v1.16/en/ros2/user_guide |
| Gazebo Harmonic | https://docs.px4.io/v1.16/en/dev_setup/dev_env_linux_ubuntu |
| Harmonic Ubuntu 软件包 | https://gazebosim.org/docs/harmonic/install_ubuntu/ |
| Agent v2.4.3 独立构建 | https://docs.px4.io/v1.16/en/middleware/uxrce_dds |
| Offboard 心跳和状态机基础 | https://docs.px4.io/v1.16/en/ros2/offboard_control |
| 官方缓存重试来源 | https://docs.cloud.google.com/artifact-registry/docs/pull-cached-dockerhub-images |

ROS 官方安装网页在本次浏览时返回访问拒绝，因此没有声称成功读取该页；
Humble 安装和 Ubuntu 匹配依据为 PX4 对应版本官方文档。

通过 `git ls-remote` 得到并固定：

- PX4 v1.16.2 annotated tag 解引用提交 `54f0455ffcd755534539a7cf33a09a20bf71d29d`。
- px4_msgs release/1.16 提交 `392e831c1f659429ca83902e66820d7094591410`；实际 clone 后再次 rev-parse 验证。
- Agent v2.4.3 提交 `73622810d984349b80bbac0ef55fc0b694d62222`。

固件源码检查（全部是上述 PX4 固定提交）：

- `src/modules/uxrce_dds_client/dds_topics.yaml`：七类控制/反馈消息在 DDS 映射中。
- `ROMFS/px4fmu_common/init.d-posix/rcS`：支持 `PX4_PARAM_*` 环境变量覆盖，读取 ROS_DOMAIN_ID。
- `Tools/setup/ubuntu.sh`：Jammy 使用 Harmonic，支持 `--no-nuttx`。
- `src/modules/land_detector/LandDetector.cpp:155`：状态不变时 1 Hz 发布，因此使用 2.5 秒独立超时。
- `src/modules/commander/Commander.cpp:1907`：VehicleStatus 在状态不变时 2 Hz 发布。
- `msg/` 与 `msg/versioned/` 中七个消息定义：字段/常量与随工程提供的 px4_msgs 一致。

这些是官方文档和静态源码证据，不代表该环境已执行 PX4 或验证 DDS 通信。

续作补充：

- WSL2 官方开发说明：https://docs.px4.io/v1.16/en/dev_setup/dev_env_windows_wsl
- Ubuntu Base 22.04.5 镜像与 SHA256SUMS：https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/
- 固定固件 `src/modules/uxrce_dds_client/utilities.hpp`：PX4 writer 为 Best Effort + Transient Local，reader 为 Best Effort + Volatile；本节点的 Best Effort + Volatile 接收/发送配置兼容该组合。
- 官方 ROS2 指南的时间同步章节：默认使用 OS 时钟和 XRCE 自动同步时，仿真实时因子须接近 1。
- 新增 TimesyncStatus 字段/常量比较，当前共八类接口消息通过静态一致性检查。
