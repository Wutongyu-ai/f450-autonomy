# F450 Autonomy V3

本目录从已核验的 V2 压缩包独立派生。运行环境是专用 F450-SITL WSL2，使用 PX4 v1.16.2、ROS 2 Humble 和 Gazebo Harmonic。基准机体继续使用 V2 未实测的 F450-like 质量与惯量。V3 使用额外命名的仿真模型连接电池和电机。

[验收结果](TEST_REPORT.md) · [电池、图像和 EKF 试验方法](docs/V3_MODEL_AND_VISION.md) · [实机测量表](docs/F450_MEASUREMENTS.md) · [硬件迁移清单](docs/HARDWARE_MIGRATION.md)

## GitHub 归档

仓库保留冻结源码、假设参数、测试、验证摘要和性能图。完整实验目录、9 份原始 ULog 与冻结环境使用的二进制位于 [v3.0.0 Release](../../releases/tag/v3.0.0)。各附件的 SHA256 见同一 Release 的 SHA256SUMS.txt。

在已有的 F450-SITL 环境复现实验时，请先解压 Release 的完整项目附件，再在解压目录执行 `python3 archive/restore_manifest.py`。该步骤按固定上游提交和 SHA256 取回 px4_msgs 的原始包清单。GitHub 托管回归可单独运行 `python3 archive/portable_tests.py`。发布用诊断文本与本地冻结原件的差异见 `archive/distribution.json`。

## 在现有环境复现

将 ZIP 解压到 Windows 工作目录，在解压后的工程根目录用 PowerShell 执行：

```powershell
.\scripts\v3.ps1
```

入口只使用 F450-SITL。它在运行前核对冻结文件、仿真器二进制、模型及请求参数，并创建新的 `evidence/acceptance-<UTC>-<随机后缀>/`。锁避免两个 V3 批次同时运行。全批次包括单元回归、两次图像航线、一次原点故障、一次低电量保护和两次连续 150 秒悬停再飞航线的实验。每次飞行重新启动 PX4、Agent 和 ROS 节点。全部满足已冻结的条件时返回 0，即使个别故障用例的任务进程按设计返回 2。

运行结果包括 ULog、飞行日志、像素和视觉确认记录、模型与参数读回、电池电压电流、进程树 RSS 采样、逐次 JSON 验收和 Markdown 报告。冻结后的汇总见批次内 `summary.json` 和 `REPORT.md`。开发记录单独保存在 `evidence/development/`。所有时间戳以日志自身时基解释，目录名使用 UTC。

## 复现条件

默认使用已有 `/opt/f450` 中的 PX4 编译树、Humble 工作空间和 Micro XRCE-DDS Agent。飞行启动器创建只有 loopback 的网络命名空间。包内附有 V3 原生程序源文件和该次编译的 Linux 二进制。需要在兼容的独立环境安装两个 V3 模型时，可运行：

```bash
python3 v3/setup.py
```

源码重新编译入口为 `bash v3/build.sh`。冻结门禁会拒绝同一验收批次中不匹配的二进制或源码。若希望验证不同编译器、模型参数或代码版本，应在独立副本上生成新的冻结清单并保留旧清单。系统软件部署背景见 [WSL 说明](docs/NATIVE_WSL.md)。项目包不含 WSL 系统镜像。

## 冻结与指标

`evidence/freeze.json` 记录待测源码、场景、图片、模型、运行与分析工具、PX4/Agent 二进制摘要、逐用例参数集与次序。运行前后核对冻结清单。PX4 从固定机型默认值启动，原有 BSON 归档到当次运行目录，每次保存所有参数文本并核对请求的覆盖项。飞行日志的随机噪声未固定，同配置重复飞行允许出现数值差异。

验收要求实际空中飞行后落地并解除武装、DDS 同步、发布心跳最大间隔小于 0.5 秒，以及 ULog 可读。正常任务还要求完成四边航线，冻结门槛为水平航段 RMSE < 0.5 m、最大误差 < 1 m。图像用例验证实际像素检测和访问目标。原点与低电量用例要求指定原因触发保护。较长飞行要求解锁至少 175 秒、稳定悬停窗口进程树 RSS 增量小于 64 MiB、清理后跟踪到的进程无残留。RSS 容差是本次工程假设，各项阈值均不代表实机性能规范。

V2 完整历史 ULog 和 5 次早期不满足条件的尝试保存在原 V2 归档。V3 内含 [V2 原始测试报告](V2_REPORT.md) 和 [基线校验结果](evidence/v2-baseline.json)。
