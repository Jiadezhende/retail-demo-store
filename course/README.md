# 课程项目材料（4 人 · 约 2 周）

本地 kind 三节点集群 + AWS Retail Store 1.6.3，主线是两个服务在固定资源预算下的容量管理，单服务请求连续性作为配套验证。

## 我该看哪一页

| 我是 | 先看 |
| --- | --- |
| 刚加入，想知道要做什么 | [TEAM.md](TEAM.md) 的任务清单与四人职责 |
| A 平台与集成 | [TEAM.md](TEAM.md) → [skill/kind-cluster/SKILL.md](skill/kind-cluster/SKILL.md) |
| B 观测与压测 | [tasks/T02](tasks/T02_观测与压测工具需求.md) → TEAM.md 的接口约定 |
| C 容量策略 | [tasks/T03](tasks/T03_弹性容量改造需求.md) → TEAM.md 的实验场景 |
| D 连续性 / 实验 / 演示 | [tasks/T04](tasks/T04_请求连续性探索需求.md)、[T05](tasks/T05_实验评价需求.md) |
| 要写论文与演示 | [tasks/T06](tasks/T06_论文与演示需求.md) |
| 要提代码、报数据、排实验 | [COLLABORATION.md](COLLABORATION.md) |
| 要记录进展 / 归档一次实验 | [log/README.md](log/README.md)、[experiments/README.md](experiments/README.md) |

## 5 分钟上手

前置：Windows + Docker Desktop（Linux 引擎、cgroup v2）运行中；Python 3.10+；kind 二进制由脚本按固定 SHA256 校验。

在**仓库根目录**执行：

```powershell
$cfg = "course/skill/kind-cluster/assets/cluster.json"

# 1. 预检：只读，不创建任何对象
python -u course/skill/kind-cluster/scripts/kind_cluster.py check --config $cfg

# 2. 建集群 + 预算校正 + 验证（默认跑完清理；加 --keep 保留）
python -u course/skill/kind-cluster/scripts/kind_cluster.py build --config $cfg --keep

# 3. 连上集群
kubectl --kubeconfig course/.local/kind-cluster/private/kubeconfig get nodes
```

退出码：`0` 通过、`1` 预检或执行失败、`2` 集群建成但验收断言不通过。细节与排错见 [SKILL.md](skill/kind-cluster/SKILL.md) 及其 `references/`。

## 材料地图

```text
course/
├─ README.md                 本页
├─ TEAM.md                   任务分工：共同前提、T01—T06、四人职责、两周节点、接口约定、实验场景
├─ COLLABORATION.md          协作规范：目录所有权、分支提交、实验排期、记录与数据
├─ tasks/                    六份任务需求（交付物、验收标准、协作边界）
├─ log/                      开发记录：一次 PR 一条，写完不改
├─ experiments/              实验记录：一组条件一个目录（meta + result + 图 + 结论）
├─ .evidence/                环境验收产物（运行生成，不入库）
└─ skill/kind-cluster/       kind 三节点集群构建 skill
   ├─ SKILL.md               入口：适用边界、快速开始、通过标准、硬约束
   ├─ assets/cluster.json    唯一配置源（版本、网段、端口、节点资源、预算、超时）
   ├─ scripts/kind_cluster.py  check / build / cleanup
   └─ references/            预检项、构建流水线、配置字段、预算推导、排错
```

## 当前状态

- 已通过：三节点启动、预算校正、跨节点 DNS/Service、调度探针。
- 未验证：PVC、Metrics Server、宿主重启恢复、16GB 宿主机复现。
- 商城第二阶段未开始。

## 三个常见坑

1. 预检不过就不要建集群，先修环境或清理上次留下的对象。
2. 容器节点的默认 Allocatable 是 Docker VM 容量，必须按 `references/budget-correction.md` 校正后再登记预算。
3. `course/.local/` 与 `course/.evidence/` 是运行产物，不入库；换机器后需重新 `check` 与 `build`，不要复制别人的状态目录。
