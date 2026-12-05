# 常见问题与限制

何时读：运行报错、行为与预期不符，或在判断本 skill 是否适用于当前任务。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 镜像导入后 `ctr` 找不到 tar | 用 `kind load docker-image`，不要 `docker cp` 后再 `ctr import` |
| `kubectl delete` 在 30s 超时 | Pod 默认终止宽限期 30s；删除探针加 `--grace-period=1 --timeout=120s`（脚本已带） |
| 校正后探针立刻跑却 Pending/异常 | kubelet 重启后节点需重新 Ready；脚本已等 Allocatable 收敛且 Ready 后再探针 |
| `Allocatable` 仍是虚拟机容量，或校正不收敛 | 先看 [参考索引](../SKILL.md#参考索引) 的 budget-correction.md 失败模式与 `budget-correction.json`、`corrected-nodes.json` |
| 端口/网段冲突 | 先确认是否本机其他进程、VPN 或 Docker 网络真实占用；网段属内部参数，见 [参考索引](../SKILL.md#参考索引) 的 configuration.md；确需调整时记录变更并重采证据 |
| 清理报 ownership mismatch | 存在非本工具创建的同名容器/网络；先人工确认，不要强删 |
| 上次 `--keep` 后再次 `build` 被预检拒绝 | ownership 标记还在；先 `cleanup` |
| 创建过程中宿主机内存骤降导致中止 | 脚本在 `kind create` 期间监视宿主空闲内存，跌破阈值主动中止；关掉其他占内存程序后从 `check` 重来 |

## 限制

- 仅支持本项目的三节点单控制平面实验环境；不做 HA，也不做跨机调度。
- 容器节点共享 WSL2 内核，性能与真实虚拟机不完全等价；正式对照需固定环境。
- 只安装 kindnet，不装 CNI 之外的组件；PVC、Metrics Server、宿主重启恢复需另行验证。
- 仅支持 cgroup v2，cgroup v1 环境不适用。
- 预算是运行时修改，不是声明式配置；集群重建后必须重新执行 `build`。
