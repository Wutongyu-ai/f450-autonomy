# 独立 WSL2 原生部署

本入口继续使用本工程源码，不要求 Docker。依赖装入新发行版 `F450-SITL`，
与原有 `Ubuntu`、`Ubuntu-22.04` 的 Linux 软件包、用户目录和配置分开。
不会改变默认 WSL 发行版，也不修改 Windows `.wslconfig`、VPN 或代理。

## 1. 获取并校验官方最小系统

官方目录：https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/

文件：`ubuntu-base-22.04.5-base-amd64.tar.gz`

SHA256：`242cd8898b33ea806ef5f13b1076ed7c76f9f989d18384452f7166692438ff1a`

在 PowerShell 中从工程根目录执行，安装目录应在有充足空间的本地磁盘：

```powershell
curl.exe --fail --location --max-time 180 `
  https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/ubuntu-base-22.04.5-base-amd64.tar.gz `
  --output ubuntu-base.tar.gz
# 若出现连接重置且留下部分文件，允许有限次断点续传；校验不通过不得导入。
curl.exe --fail --location --continue-at - --max-time 120 `
  https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/ubuntu-base-22.04.5-base-amd64.tar.gz `
  --output ubuntu-base.tar.gz
./scripts/import_wsl.ps1 -Archive ./ubuntu-base.tar.gz -InstallDirectory C:/WSL/F450-SITL
```

`import_wsl.ps1` 会检查固定 SHA256 和发行版是否重名，然后导入并写入隔离环境标记。
不要对已经有重要数据的发行版创建该标记。本次实际安装目录在原工作目录的 `work/` 内。

## 2. 在专用发行版安装

先进入新发行版：`wsl -d F450-SITL -u root`。
把下面路径替换为**已有本工程**在 WSL 中的路径（Windows C 盘映射为 `/mnt/c`）。

```bash
export F450_PROJECT=/mnt/c/path/to/f450_autonomy
cp "$F450_PROJECT/scripts/setup_native.sh" /tmp/f450-setup-run.sh
bash -n /tmp/f450-setup-run.sh
bash /tmp/f450-setup-run.sh 2>&1 | tee "$F450_PROJECT/reports/native-setup.log"
```

执行快照可避免开发时修改正在运行的 Bash 文件。脚本要求隔离标记和 root，
会安装该发行版内的 apt/pip 依赖，源码编译目录是 `/opt/f450`。
ROS 软件源使用官方文档中的 HTTP + GPG 签名验证方式，不关闭 TLS 校验，不使用 trusted=yes。
Gazebo 和 PX4 安装仍按照固定 PX4 提交的官方脚本执行。

## 3. 运行实际仿真

```bash
bash "$F450_PROJECT/scripts/run_native_suite.sh"
```

三个场景依次运行，前一项失败则停止并保留日志：

1. 3 m 起飞、悬停、4 m 正方形、返回、落地。
2. 增加 ENU 目标 `(1,2,3)` 访问，转成 PX4 NED `(2,1,-3)`。
3. 悬停后停止所有控制命令和心跳，观察 PX4 自主切换 AUTO_LAND 并落地解除解锁。

启动使用独立网络 namespace，仅启用 loopback，PX4、XRCE Agent、ROS2、Gazebo 在其中通信。
不提供串口/USB/实体无人机入口。运行失败不代表已验证失联保护。

## 4. 证据与对照

每次运行保存独立目录：`reports/sitl/<UTC时间>-<场景>-<进程号>/`。
`dds-graph.json` 记录实际发现的发布者和 QoS；`mission.jsonl` 包含 ACK、时间同步、
20 Hz 心跳实际发送标记、ROS/PX4 时间戳、NED 位置与目标点、模式状态。
PX4 原生日志位于 `ulog/`（若该次启动生成了日志）。
`verified-parameters.txt` 是 PX4 启动完成后的参数读回；启动包装脚本先加载官方 rcS，
再应用并核验仿真参数。这样避免 X500 的 `param set-default NAV_DLL_ACT 2` 覆盖此前设置的零值。
没有改动固定 PX4 固件源码，也没有使用强制解锁。

```bash
python3 "$F450_PROJECT/tools/trajectory_metrics.py"
python3 "$F450_PROJECT/tools/audit_ulog.py"
python3 "$F450_PROJECT/tools/plot_trajectories.py"
```

对照指标是三维目标点距离和正方形线段距离的 RMSE/最大值。
目标点距离包含正常的航段转移，不能当作到点后的稳态误差。
真实 SITL 指标基于 PX4 估计位置，不等于 Gazebo ground truth，也不证明定位精度。
若没有真实 SITL 日志，输出 `sitl_available: false`，不填造航迹数字。

X500 是软件接口验证机型；F450 的惯量、质量、推力、电机和控制参数尚需单独适配。
