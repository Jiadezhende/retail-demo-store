# kubelet Allocatable 预算校正

## 公式

kubelet 启动时从 `/proc/cpuinfo`、`/proc/meminfo` 探测 Capacity，然后按配置做减法，把结果发布到 `Node.Status.Allocatable`：

```
Allocatable = Capacity − systemReserved − kubeReserved − evictionHard
```

kind 的默认配置里 `systemReserved`、`kubeReserved` 为空，`evictionHard` 为 `0%`，所以 `Allocatable = Capacity`。容器节点的 `/proc` 不被命名空间隔离，Capacity 等于 Docker Desktop 的 WSL2 虚拟机容量（实测值记录在 `course/.evidence/engine.json`），而容器 cgroup 的真实上限是 2–3GiB。

## 差额的意义

差额是“虚拟机容量超出容器上限”的部分，容器永远用不到，但调度器看得见：

```
mask = Capacity − 容器上限
```

把 mask 加进 `systemReserved`：

```
systemReserved = mask + 真实系统预留
```

代入：

```
Allocatable = Capacity − (Capacity − 容器上限 + 真实预留) − kubeReserved − evictionHard
            = 容器上限 − 真实预留 − kubeReserved − evictionHard
```

Capacity 被抵消。无论虚拟机报多少核、多少内存，Allocatable 只由容器上限和固定开销决定。

## 本项目的数值

以下数值取自 `assets/cluster.json` 的 `budget`：真实系统预留 100m / 256MiB，`kubeReserved` 100m / 128MiB，`evictionHard.memory.available` 100MiB。改配置后需按公式重算。

| 节点 | 容器上限 | 固定预留 | 预期 Allocatable |
| --- | --- | --- | --- |
| control-plane | 2 核 / 2048MiB | system 100m / 256MiB，kube 100m / 128MiB，eviction 100MiB | 1800m / 1564Mi |
| worker | 2 核 / 3072MiB | 同上 | 1800m / 2588Mi |

差额 mask = 当次 Capacity − 容器上限，由脚本现场计算并写入 `systemReserved`；不同机器的 Capacity 不同，但代入后抵消，最终 Allocatable 只由容器上限与固定预留决定。

校验：`1564 = 2048 − 256 − 128 − 100`，`2588 = 3072 − 256 − 128 − 100`。

## 为什么写 `/var/lib/kubelet/config.yaml` 能生效

kind 节点由 kubeadm 创建，kubelet 的 systemd 服务通过 `--config=/var/lib/kubelet/config.yaml` 读取配置。脚本基于 `configz` 快照只修改四个字段：

- `systemReserved`：放入差额与真实预留；
- `kubeReserved`：放入 Kubernetes 守护进程预留；
- `evictionHard`：设置 `memory.available: 100Mi` 等阈值；
- `enforceNodeAllocatable: ['pods']`：保持只对 Pod 做 cgroup 强制。

保留 `cgroupDriver: systemd`、认证、运行时等其余字段；写回后 `systemctl restart kubelet`。kubelet 启动时重新做减法并上报新的 Allocatable。写文件本身不改变容量，重启只是触发重新计算与上报。

`enforceNodeAllocatable` 保持 `['pods']` 时，`systemReserved` 只是记账，不会创建 cgroup 去限制系统进程——所以它能容纳较大的差额而不影响容器。

没有用 `kubeReserved` 或 `evictionHard` 装差额：抬高 `evictionHard` 会直接改变驱逐阈值，`kubeReserved` 通常要配合强制项才有意义，二者都有运行时副作用。

## 校正是调度口径，不是运行上限

- cgroup 的 `memory.max`、`cpu.max` 仍是容器上限；Pod 真实用量超限会被外层 cgroup OOM 或限流。
- `evictionHard` 的 `memory.available` 仍相对虚拟机 `/proc/meminfo` 判断，真实内存压力会先撞外层 cgroup，而不是 kubelet 驱逐。
- 因此不能把校正理解为“节点真的多了这么多可用内存”。

## Docker Desktop 重启后的重校

Capacity 在两次启动之间可能变化（实测见过几 KiB 的 `MemTotal` 漂移）。旧 `systemReserved` 是按上次 Capacity 写的 mask，Capacity 一变，`Allocatable` 就偏离预期值，平台入口会以 `Allocatable correction lost` 拒绝继续。

保留数据的恢复方式：

```powershell
python -u course/skills/kind-cluster/scripts/kind_cluster.py correct --config course/skills/kind-cluster/assets/cluster.json
```

`correct` 只对 ownership 标记与 kind 标签匹配的既有集群操作：读取当前 `Capacity`，重算每个节点的 mask 与 `systemReserved`，重启 kubelet，等待三节点 Ready 且 Allocatable 精确收敛；不重建集群、不触碰工作负载/PVC。证据写在 `course/.evidence/<UTC>-budget-correction/`（`before-nodes.json`、`budget-correction.json`、`corrected-nodes.json`、`result.json`）。

## 失败模式

| 现象 | 原因与处理 |
| --- | --- |
| 差额为负 | 容器上限大于上报容量，脚本拒绝校正；检查节点上限与 VM 分配 |
| Allocatable 不变 | kubelet 未重启、配置路径不对，或写入了错误字段；检查 `state/private/*-config-before.json` 与 `corrected-nodes.json` |
| 收敛超时 | 节点未 Ready 或配置被 kubelet 拒绝；看 kubelet 日志与 `configz` |
| 预期值与实际差几 MiB | 内存按字节计算，注意 `Ki/Mi/Gi` 与 `evictionHard` 项的叠加 |
| Docker Desktop 重启后 Allocatable 偏离 | 虚拟机 Capacity 变了；先跑 `correct`，不要放宽平台校验或重建集群 |

## 版本与环境相关性

- 公式与 `systemReserved`/`kubeReserved`/`evictionHard` 语义在多个 Kubernetes 版本间稳定（`KubeletConfiguration` 长期为 `v1beta1`），该现象属于“容器节点 + 共享内核”的环境问题，不是某个小版本的特性。
- 但配置路径、systemd 启动方式、`configz` 默认字段、cgroup 版本（本工具要求 cgroup v2）由 kind/kubeadm 与 Docker 环境决定；换 kind 大版本或 cgroup v1 需要重新核对。
