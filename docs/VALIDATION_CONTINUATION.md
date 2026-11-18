# 本次续作的证据与边界

本次继续修改已有 f450_autonomy，保留首次报告和失败日志。最终结果以 TEST_REPORT.md、
reports/native-outcome.json 和每次实际运行目录为准。本文件记录方法及已观察到的结果。

## 本次实际结果

2026-11-17 已在专用 WSL 中完成完整构建，且真实 PX4 + ROS2 + Gazebo X500 三项任务通过：

| 场景 | 运行目录（reports/sitl/ 下） | 结果 |
|---|---|---|
| 正常起飞、方形、返回、降落 | 20261117T144556Z-nominal-348 | DONE，落地且解除解锁 |
| 额外访问 ENU 目标 | 20261117T144648Z-enu-target-1076 | DONE，实际 NED 目标为 (2,1,-3) |
| 悬停后停止全部命令与心跳 | 20261117T144746Z-heartbeat-loss-1830 | PX4 原生 AUTO_LAND，中断到落地解除解锁约 8.950 s |

任务日志验收与 PX4 ULog 独立核验均通过；三份成功日志没有报告 dropout。
ULog 中的 Gazebo 真值也确认模型实际发生垂直和相应水平位移。
正常任务的方形路径 RMSE 为 0.2400 m，最大 0.4543 m；运动学基线分别为 0.0700 m 和 0.1592 m。
这说明点质量模型的跟踪结果不能直接代表真实飞控/物理仿真表现。没有把路径误差称为定位精度。

首次真实尝试 `20261117T144336Z-nominal-46275` 进入 Offboard，但始终未解锁，最后阶段超时。
PX4 的 `4001_gz_x500` 在环境参数应用之后执行 `param set-default NAV_DLL_ACT 2`。
早先设置的 0 与编译默认值相同，未阻止此后默认值更新，因此触发缺少地面站连接的解锁检查。
修复采用 `scripts/px4_sitl_startup.sh`：先运行官方 rcS，再设置、比较和读回仿真参数，
启动器等待参数验证标记后才启动任务。固定固件源码和其他健康检查没有被整体绕过，未强制解锁。
该失败日志完整保留，其 ULog 只出现未解锁状态，不能算一次成功飞行。

完整 Gazebo 依赖安装实际下载 333 MB，用时 44 min 18 s。Docker 仍未完成构建，
本次成功来自原生 WSL；不能将原生成功描述为 Docker 镜像已经验证。
`reports/environment.json`、`build-outcome.json` 和首次报告属于此前环境/容器尝试的历史记录；
当前环境以 `native-outcome.json` 和 `native-versions/` 为准。

## Docker 下载排查

此前 Docker Hub 与 Google 官方缓存下载镜像层均发生连接重置。本次只做有限连接探测，
没有继续无限重拉镜像。registry 返回 401 表明 HTTP/TLS 入口可达，需要正常认证；
不能由此认定镜像层可下载，也不能把 401 当成本次镜像下载失败的根因。
证据见 reports/network-probe.json、此前 docker-build*.log 和 docker-daemon*.log。

网络故障的具体根源仍未被唯一确定。既有 WSL 自动继承本机 127.0.0.1:7897 代理；
部分 apt 下载曾由这个代理返回 502，之后同一小包经同一路径复测返回 200。
这支持存在间歇性传输问题，但不证明代理软件、上游节点或仓库中哪一方有故障。
没有关闭 VPN、绕过代理或修改 Windows 网络设置。

一次相同包的 512 KiB Range 读取中，archive.ubuntu.com 用时 12.836 s，
us.archive.ubuntu.com 用时 8.812 s，均返回 206。差异不足以证明持续吞吐量改善，
因此没有中断正在推进的安装或切换源。结果在 reports/native-archive-probe.json；
可用 `timeout 30s python3 tools/probe_archive_speed.py` 有限复测。

ROS 仓库 HTTPS 探测报证书主机名不匹配。原生安装采用 ROS 官方 Debian 安装入口的
HTTP + GPG 签名验证；没有设置 trusted=yes 或禁用证书校验。其他 HTTPS 下载保持验证。

## 隔离环境

Ubuntu Base 22.04.5 官方 tar.gz 一次连接重置后通过断点续传完成，并验证固定 SHA256。
新建 F450-SITL WSL2 发行版，文件系统位于本工作目录 work/wsl-F450-SITL。
未覆盖原 Ubuntu / Ubuntu-22.04，未修改默认发行版或 Windows .wslconfig。
专用标记 /etc/f450-isolated 用来防止安装脚本误用于原环境。

apt 有限重试、30 s 连接超时和 HTTP pipelining 设置只写入新发行版。
主源码与编译产物在 /opt/f450，交付源码仍是原 outputs/f450_autonomy。
脚本使用执行快照，避免编辑正在执行的 Bash 文件导致读取偏移错误；最初失败日志保留。

## 闭环证据要求

- 启动器创建仅有 loopback 的独立网络 namespace；不开放真实硬件接口。
- 固定 PX4 rcS 会读取 ROS_DOMAIN_ID，将 UXRCE_DDS_DOM_ID 设为同一值，当前为 45。
- PX4 固定源码中的 DDS writer 使用 BEST_EFFORT + TRANSIENT_LOCAL；节点订阅使用
  BEST_EFFORT + VOLATILE。动态发现信息由 dds-graph.json 记录，静态分析不是连通证明。
- ROS 使用系统时钟，PX4 启用默认 XRCE 时间同步，Gazebo 目标实时倍率 1。
  TimesyncStatus 中 SOURCE_PROTOCOL_DDS=2 的样本、往返时间和偏移均记录。
  ROS 时刻减去转换后 PX4 时间戳还包含数据传输和采样延迟，不能解释为纯时钟误差。
- 20 Hz Offboard 心跳不使用阻塞回调，正常任务验收要求最大实际发布间隔小于 0.5 s。
  心跳日志只证明发布调用；Offboard 实际生效还需 PX4 状态确认。
- 位置采用 PX4 本地 NED，目标输入要求 frame_id 为 map（本工程约定 ENU），变换为 (y,x,-z)。
  (1,2,3) 的 ENU 目标必须在任务中变成 (2,1,-3)。这里只是位置接口，不包含姿态变换。
- 失联试验在悬停后停止全部命令与心跳，要求看到 PX4 AUTO_LAND、落地、解除解锁。
  任务脚本主动发送 LAND 会使验收失败；不能把主动降落冒充飞控自身失联保护。
- 位置与状态 watchdog 为 0.75 s；落地检测采用 2.5 s，因为固定 PX4 在状态不变时约 1 Hz 发布。

## 航迹指标

tools/trajectory_metrics.py 从实际 CSV/JSONL 算三维目标点距离和方形线段距离。
运动学 nominal 基线方形路径 RMSE 约 0.06995 m、最大约 0.15916 m。
目标点距离包含正常运动过程，不能称为稳态误差。
真实 SITL 的指标基于 PX4 估计位置，不是 Gazebo 真值。没有真实飞行数据时不补造对照值。

X500 通过只能说明相应软件链路和任务在该模型有效。F450 的机体、质量、惯量、动力系统、
传感器和控制参数都需独立适配。相机、OpenCV、激光雷达与伴飞计算机目前保留接口，
不能由模拟 PoseStamped 目标推导为这些传感器功能已完成。
