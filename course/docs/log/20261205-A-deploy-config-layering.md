# 2026-12-05 A｜部署配置分层改造：K8s 事实回到 Kustomize

- PR：未创建 · 分支 `docs/course-materials` · 提交 `9d1878a`
- 涉及路径：`course/deploy/`、`course/src/cli/deploy/`、`course/src/README.md`、`course/docs/{index,COLLABORATION}.md`、`course/docs/tasks/T01_实验平台需求.md`
- 结论：商城对象改由 `retail/overlays/local` 的 Kustomize 渲染结果唯一表达；`environment.json`、`retail/images.json`、`retail/volumes.json`、`lab/params.json` 删除，`index/local`、`lab/control-plane.json`、`lab/metrics.json`、`control/targets.json` 接位。离线测试 34 项通过；`kubectl kustomize` 渲染与保留集群上的 `cli status` 通过。

## 做了什么

- 把入口拆成纯指针 `course/deploy/index.json` 与本机工具配置 `local.json`；`context` 由 cluster name 派生，`namespace/quota` 回到 `retail/overlays/local/`。
- 删除 `retail/images.json` 与 `retail/volumes.json`：镜像改由 Kustomize `images` 覆盖 + 渲染后的容器镜像派生，PVC claim、业务/后端集合由渲染结果派生；`images.lock.json` 仍是生成物。
- 新增 `cli/deploy/manifest.py`：`render_raw()` 负责 Kustomize 渲染，`Catalog` 派生 namespace/quota/workloads/claims/images/baseline replicas，`render()` 注入镜像与目标副本；`Environment` 删除 `lab/images` 旧属性，改为 `catalog/control_plane/metrics_config`。
- `deploy/images/status/stop/restore/scale/guard/selfcheck/modes` 改读派生事实；`verify` 不再硬编码 7/1/3/8、`BACKENDS`、`retail-budget`；`selfcheck._correct_budget` 改用 `clusterConfig` 指针。
- `lab` 拆成 `control-plane.json` + `metrics.json`；新增 `controlQuotaName`，去掉 `control-budget` 硬编码；`control/targets.json` 接替入口里的伸缩候选。
- 文档同步：新增 `deploy/README.md`，重写 retail/lab README，更新代码空间、索引、协作规范与 T01。

## 卡点与处理

- Kustomize 的 `images` 对 `public.ecr.aws/docker/library/postgres` 需要写完整镜像名，不能只写 `postgres`；已在 `kustomization.yaml` 使用完整名并实测渲染为 DaoCloud 镜像。
- `status` 现在需要渲染 overlay 才能取得 namespace/quota/workloads；因此 `kubectl` 由“部署前置条件”变成“全部 deploy 系命令的前置条件”，失败仍走统一证据路径。
- 保留集群当前处于 `stop` 后的 0 副本状态；本次只跑只读 `status`，未执行 `deploy fixed`/`status --check`，避免打断现有停止状态。

## 下一步（谁的什么）

- A：在维护窗口执行一次 `deploy fixed` → `status` → `restore` 回归，确认全链路；再按需重跑 `status --check` 并同步 TEAM 平台状态。
- C/T03：交付真实控制器清单后，把 `lab/control-plane.json` 的 `controller` 指向它并联调。
- D/T05：S0 后更新 `control/*/params.json`；不再修改已删除的 JSON 清单。

## 引用

- 任务：[T01](../tasks/T01_实验平台需求.md)。
- 分层原则：[部署配置总纲](../../deploy/README.md)。
- 商城运行：[本地商城部署与运行说明](../../deploy/retail/README.md)。
- 实验台：[实验台配置](../../deploy/lab/README.md)。
- 渲染检查：`kubectl kustomize course/deploy/retail/overlays/local`；只读状态证据在 `course/.evidence/retail/`。
