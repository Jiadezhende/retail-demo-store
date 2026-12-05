# 本地商城部署与单服务构建

上层需求：[T01](../../docs/tasks/T01_实验平台需求.md)。本目录属于 T01 / A；使用 AWS Containers Retail Sample，与仓库根目录原有的 Retail Demo Store 源码区分。

## 配置来源

| 文件 | 唯一负责内容 |
| --- | --- |
| `upstream.lock.json` | 官方仓库、标签、提交、发布清单与源码归档 SHA256 |
| `base/kubernetes.yaml` | 官方发布清单原件，不手改；许可证见 `base/LICENSE` |
| `overlays/local/` | namespace、共享后端、PVC、配额与业务配置 |
| `environment.json` | 集群配置指针、服务名单、端口、镜像源及暂定伸缩候选 |
| `images.lock.json` | 镜像 digest、image ID、导入 kind 的本地引用 |
| `platform/metrics-server.yaml` | 固定版本 Metrics Server 原始清单；摘要和本地覆盖参数由 `environment.json` 登记 |

节点资源和 kind 版本沿用集群配置。候选伸缩服务需 S0 确认，尚未冻结。

2026-12-04 用户已确认进入商城部署阶段，并明确允许：DaoCloud 拒绝 Catalog 后，本次可从官方仓库拉取业务镜像、DynamoDB Local、源码构建基础镜像与依赖；Redis/PostgreSQL 优先 DaoCloud。该授权不改变集群镜像与 kind 下载约定。脚本只访问登记的镜像源，临时失败仅重试同一源，不自动回退。

## 本地覆盖

- 保留 UI、Catalog、Carts、Checkout、Orders 的官方业务实现与请求资源规格。
- Catalog 使用原生内存 SQLite 与同版本内嵌商品数据，移除 MySQL。
- Carts 连接 DynamoDB Local，Checkout 连接 Redis；Checkout 保留真实 Orders Service 下游。关闭 Carts 的 `CREATE_TABLE`，由平台只在表缺失时建表：官方实现开启该选项会在每个新副本启动时删表重建，不能用于多副本实验。
- Orders 使用 PostgreSQL，消息发布设为 `in-memory`，移除 RabbitMQ。支付与配送仍为模拟行为。
- 三个后端各有一个 PVC；local-path 依赖所在节点，不提供存储跨节点故障恢复。重建 kind 会丢失节点内数据。
- 工作负载不调度到控制平面，namespace requests 配额覆盖业务及后端。CPU 不设置 limits，延续官方清单；内存 limits 明确设置。
- `images` 把镜像标记为包含 image ID 的本地引用并导入两个工作节点；`render` 根据锁文件替换镜像，设置 `imagePullPolicy: Never`。
- ConfigMap/Secret 摘要写入业务 Pod 模板，配置变化会触发更新；共享后端和 DynamoDB 表就绪后才启动依赖它们的业务服务。

## 共同预算与模式

`environment.json` 集中维护业务配额、控制组件预留、B0 副本及 B1 参数。`budget` 根据实时 Node/Pod requests 生成 JSON 和 Markdown 表，覆盖节点 Allocatable、固定组件、后端、固定业务、两个目标、控制组件和逐节点余量；预留额度与其实际组件只计一次。

Metrics Server 使用锁定的 DaoCloud 镜像，固定到控制平面；本地 kind 配置允许跳过 kubelet 服务端证书验证。B0/B1 在 `retail-control` 运行相同 requests 的占位组件，B2 将用真实控制器替换它。占位组件不执行容量策略，不作为 B2 完成证据。实际控制组件用量单独记录；kube-controller-manager 的共享开销不能全部归因于 HPA。

B0 为配置声明的固定副本；B1 为两个目标的独立 CPU HPA，使用相同最低保障、业务配额和控制预留。当前参数标记为联调初值，正式实验前仍需 S0 确认目标和冻结参数。

## 起点、入口、命令、预期结果

起点：仓库根目录、Python 3.12+、Docker Desktop Linux 引擎、已验收并保留的项目 kind 集群、kubectl（带 Kustomize）。脚本只使用标准库，无需 PyYAML。集群访问始终显式指定 kubeconfig/context。

以下命令是迁移期的旧入口，迁移完成后统一为 `python -m cli ...`。
目标命令面见[代码空间结构](../../src/README_NEW.md)第 3 节。

```powershell
# 准备镜像、锁定实际摘要并导入节点，需要 Docker 与网络访问。
python -B -u course/src/scripts/environment/retail.py images

# 渲染最终 JSON 清单，不部署。
python -B course/src/scripts/environment/retail.py render

# 预检预算/归属/配额/基本可放置性，服务端 dry-run 后部署。
python -B -u course/src/scripts/environment/retail.py deploy

# 核验 Pod、三个 PVC 与 HPA 状态。
python -B course/src/scripts/environment/retail.py verify

# 读取实际模式、期望/实际/就绪副本，以及控制组件用量。
python -B course/src/scripts/environment/retail.py status

# 生成当前资源预算表，不修改副本。
python -B course/src/scripts/environment/retail.py budget

# 切换控制方，保留当前业务数据。
python -B -u course/src/scripts/environment/retail.py switch --mode B1
python -B -u course/src/scripts/environment/retail.py switch --mode B0

# 清空演示业务数据、保留 PVC/PV，恢复 B0。
python -B -u course/src/scripts/environment/retail.py restore

# 一次 UI 购物流程，确认页面订单确实新增到 PostgreSQL。
python -B course/src/scripts/environment/retail.py smoke

# 前台保持本地 UI 入口，端口由 environment.json 定义；Ctrl+C 停止。
python -B -u course/src/scripts/environment/retail.py serve
```

预期：退出码 `0`；`deploy`、`verify`、`smoke` 的证据中 `passed=true`。退出码 `1` 保留失败原因与日志，不删除现场。镜像与源码构建可能耗时较长，详细输出在当次证据目录。

`serve` 会在 UI Pod 更新或 API 短暂断开后重连。若已有后台入口，进程信息在 `course/.local/retail/ui-forward.json`，输出在同目录 `ui-forward.*.log`，无需重复启动。停止后台入口前，核对记录的父/子 PID 确为本项目入口进程和 `kubectl port-forward`，再停止两者；停止入口不会停止商城 Pod。

请通过入口脚本部署，不直接 `kubectl apply -k` 绕过镜像锁和预检。`deploy` 仅允许空闲 B0，不会覆盖 B1/B2。所有部署、切换、恢复和验收通过同一集群 Lease 串行执行；并发请求被拒绝。目标模式先校验，旧控制方停止确认后才启用新模式；失败不自动并启其他控制方。`status` 以实际 HPA、Deployment 和 Pod 为依据，不只读取状态记录。

## 空数据恢复

`restore` 会清空登记的三个卷内的购物车、结算和演示订单数据，并恢复固定商品及 B0。它不会删除 PVC/PV、namespace 或集群，也不会改变镜像和节点规格。

顺序为：停止控制方 → 停止全部业务写入进程 → 停止后端 → 校验卷归属与挂载并等待残留维护 Job 退出 → 受控 Job 清理卷内数据 → 启动后端并幂等初始化表 → 启动业务 → 核对数据为空、商品指纹及 PVC/PV 身份不变。恢复失败保留阶段和证据，禁止启用 B1/B2；排障后可重复执行恢复。

`deploy` 和 `switch` 均不代替数据恢复。正式实验调用顺序为恢复、只读检查初始状态、切换目标模式、运行统一负载。`smoke` 会产生演示订单，正式采集前须再次恢复。

## B2 交接契约

平台部署受限的 ServiceAccount/RBAC：读取节点、Pod 和资源指标；仅允许修改两个目标 Deployment 的 scale。T03 交付单进程、单副本、Recreate 的真实控制器镜像和部署描述，由 `environment.json` 的 `platform.controller` 接入；入口仍为公开的 `autoscaler.main start --config ...`。控制器以集群内运行为默认：ServiceAccount 访问 API、配置经 ConfigMap 挂载、暴露 `/healthz`、`/readyz`、`/status`、`/metrics`，收到 `SIGTERM` 先停决策再退出。

控制器必须确认 `SIGTERM-quiesce-before-exit`：停止新决策、结束在途写入，再退出。平台停止时等待真实 Pod 退出，不能以期望副本为零代替停止确认。B2 必须替换相同 requests 的占位额度。默认 `platform.controller=null`，此时切换 B2 会在停止原控制方之前失败，保留当前 B0/B1。

真实 B2 控制器和联调仍由 T03 提供；离线契约测试、RBAC 或占位组件均不计作真实 B2 运行通过。

## 平台验收

```powershell
# 完整平台验收；会运行受控请求、伸缩、重启后端和现有节点容器，最后清空业务数据并返回 B0。
python -B -u course/src/scripts/environment/retail.py acceptance

# 排错后仅重跑受影响项，结果同样独立留证。
python -B -u course/src/scripts/environment/retail.py acceptance --checks shared,persistence
```

可选检查为 `budget`、`ownership`、`shared`、`persistence`、`hpa-catalog`、`hpa-carts`、`restart`、`restore`。验收在空闲集群执行，不与正式实验并行。请求发生器是固定 Checkout Pod 中的有界 Node 进程，针对真实 Service 发送业务请求；该位置和开销写入记录，不作为正式压测工具。

分别记录配额创建拒绝与节点不足 Pending；多实例接流使用 Service 请求和逐 Pod UID/计数证明，定向 Pod 读取仅用于共享状态核验。HPA 必须实际扩容并在撤载后缩容，不能用手工改副本或降低阈值替代。节点恢复仅 stop/start 现有容器，不重建集群；不等同于 Windows/Docker Desktop 重启验证。

## 单服务源码构建

```powershell
# 校验锁定提交源码未修改，用 Catalog 官方 Dockerfile 构建。
python -B -u course/src/scripts/environment/retail.py build-catalog

# 导入自建镜像，临时替换单副本 Catalog，验证购物，最后恢复官方镜像。
python -B -u course/src/scripts/environment/retail.py verify-source
```

源码缓存和构建镜像状态保存在忽略的 `course/.local/`。官方 Dockerfile 使用浮动基础镜像、包更新和依赖下载，本练习不声称产物与官方镜像逐字节相同。`verify-source` 无论购物验证成功与否都会尝试恢复锁定的官方 Catalog；恢复失败时先排障，再运行实验。

## 证据与范围

- 每次运行在 `course/.evidence/retail/<UTC>-<command>/` 留下独立证据；失败现场不覆盖，原集群验收证据保持原位置。
- `smoke` 是一次真实业务调用与数据库核验，支付/配送为模拟；不构成压测、扩缩容或正式对照实验。
- `verify` 检查当前模式、就绪和存储；持久性、共享状态、接流及 HPA 由各独立验收项证明。
- 公共接口保留 `deploy(config)`、`restore(config)`、`switch_mode(config, mode=...)`，均已接入统一入口。
- T01 自有功能验收、真实 B2 联调、S0 参数冻结分别登记，不能以任一项替代其他项。
- 离线测试：在 `course/src` 运行 `python -B -m unittest scripts.environment.test_retail scripts.environment.test_platform -v`。
