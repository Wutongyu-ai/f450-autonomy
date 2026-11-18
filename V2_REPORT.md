# F450 Autonomy V2 验收报告

生成：2026-11-17T16:18:57.282305+00:00

**结论：这是软件与假设 F450-like 模型的 SITL 交付，不是实体 F450 已完成适配。**

V1 源码及完整记录已先封存，原 ZIP SHA256 为 `6b86afecfba56c5f0711a566ff93542823eb8abf28c4f45ab69e90c283f41a4f`。V1 历史报告见 [原报告](reports/v1-test-report.md)，所有原始 ULog 仍在 `reports/sitl/`。

## A：实际执行的验证

- 真实 PX4 + ROS2 + Gazebo：执行 55/55 个计划配置，共 61 次尝试，56 次满足验收。失败尝试见下表，不算通过。
- 其中 55/55 个配置具有至少一次通过记录；仍无通过记录的配置：无。
- 技术栈沿用 PX4 v1.16.2、ROS2 Humble、Gazebo Harmonic，现有 F450-SITL WSL；未重新部署旧环境。
- windows：实际执行 44 项自动化测试，失败 0、错误 0、跳过 0。
- linux：实际执行 44 项自动化测试，失败 0、错误 0、跳过 0。
- 七种参数化模型、20 组离线参数计算和三条假设电池曲线的范围与实际结果分别记录。离线计算不是飞行验证。

详细的重复统计、飞行成功比例、故障反应、参数整定对照和图表见 [V2 完整运行报告](reports/v2/REPORT.md)。每次实验保留任务、观察节点、参数读回、源码快照与 ULog。

修复原因和实际复测结论见 [问题记录](reports/v2/ISSUES.md) 与 [复测验收](reports/v2/FIX_VERIFICATION.md)。

## 未通过与待修复记录

| 运行 | 未满足的验收条件 |
|---|---|
| 20261117T154546Z-estimator_reset_r01-24176 | binary_safe_flight, injection |
| 20261117T154734Z-return_telemetry_loss_r01-26796 | task_aborted |
| 20261117T155035Z-mode_reject_r01-29422 | rejected_ack |
| 20261117T155726Z-agent_restart_r01-36410 | native_failsafe, native_land, dds_interruption_observed, agent_recovery_without_bind_error |
| 20261117T155827Z-agent_restart_r02-37285 | native_failsafe, native_land, dds_interruption_observed, agent_recovery_without_bind_error |

尚未执行的计划配置：无。

## B：实现范围或验证尚不完整

- 接收侧估计器 reset 注入已实现；不能把它称为 PX4 EKF 实际原点重置。
- 电池离线电气模型和静态低电压电机上限已实现；连续电气—机械耦合尚未实现验证。
- 视觉接口和接入方案已完成；当前使用模拟检测消息，相机图像识别算法、深度恢复及真实传感器融合尚未实现验证。
- Gazebo 固定随机种子尚未接入启动器；重复配置可复现，噪声序列不承诺逐位一致。
- 有限增益搜索仅比较仿真假设，不属于完整控制器优化或实机整定；长期可靠性、极端环境与穷尽故障覆盖未验证。
- Docker 方案保留历史文件；本轮使用已验证的原生 WSL 路径，没有重新声称 Docker 构建通过。

## C：必须等待硬件和真实测量

- 实际机架/载荷/电池质量、重心、惯量、推力/反扭矩、ESC 响应和放电曲线。
- 具体飞控输出、传感器校准、相机/激光雷达外参、伴飞计算机供电与热管理。
- 无桨台架、受控实飞和实机可靠性数据。没有操作真实无人机或采购设备。

对应步骤与前置条件见 [硬件迁移清单](docs/HARDWARE_MIGRATION.md)。

## 复现入口

```powershell
./scripts/v2.ps1 check
./scripts/v2.ps1 run -Experiment nominal_r01
./scripts/v2.ps1 matrix
./scripts/v2.ps1 test
./scripts/v2.ps1 report
```

ZIP 包含代码、参数、模型和飞行证据，不包含完整 WSL VHDX 或系统包缓存。SHA256 由打包脚本实际计算，不能代替飞行验收。
