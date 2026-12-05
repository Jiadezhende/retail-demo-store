# 2026-12-04 A｜商城官方镜像基线与 Catalog 源码构建

- PR：未创建 · 分支 `docs/course-materials` · 提交：未提交（工作起点 `05fc5aa`）
- 涉及路径：`course/deploy/retail/`、`course/src/scripts/environment/`、T01、TEAM 与代码空间说明。
- 结论：官方镜像商城部署及 UI 购物/数据库核验通过；Catalog 原始源码与官方 Dockerfile 构建、替换验证通过；已恢复官方镜像固定副本基线。

## 做了什么

- 用户确认执行“官方镜像先建立基线，再验证单服务源码构建”的计划，进入第二阶段。
- 核实目标为 AWS Containers Retail Sample，按部署入口的锁文件固定发布清单、源码提交和镜像摘要；原有仓库根目录源码不作为五服务商城的构建来源。
- 保留官方发布清单，新增 Kustomize 本地覆盖、三个共享后端 PVC、统一 namespace requests 配额与镜像导入/渲染/部署/验证入口。
- 官方镜像和自建 Catalog 镜像各完成一次 UI 购物流程，页面订单 ID 与 PostgreSQL 新增记录一致。验证留下两笔演示订单，不作为实验初始状态或性能证据。
- 源码构建验证结束恢复官方 Catalog，并再次核对全部工作负载和存储状态。六项离线部署保护测试通过。

## 卡点与处理

- DaoCloud 拒绝 Catalog，不在白名单。记录阻塞后用户明确授权本次直接访问官方业务/后端镜像及构建依赖；Redis/PostgreSQL 仍经 DaoCloud。未修改集群镜像来源约定。
- Checkout 初次下载遇到 EOF，同一已授权源重试成功，失败运行证据保留。
- 修正 kubectl 多文档 JSON 输出解析；官方单副本 Deployment 的 Available 条件不足以证明 Pod Ready，入口增加全部 Pod Ready 等待。
- UI 代理保留服务路径前缀，冒烟脚本移除重复的 Catalog 前缀。应用原始源码未修改。
- Orders 冷启动时 PostgreSQL 尚未监听，出现一次连接失败重启；后端就绪后恢复，已保留当次证据。未将该现象解释为稳态实验结果。

## 下一步

由 T01 补齐数据恢复/模式切换及剩余平台验收；T02 接入指标和参数化压测，D 执行 S0 后确定伸缩目标与参数；T03 继续实现容量控制器。当前不启动 HPA/B2，不声称完成正式实验。

## 引用

- 需求：`course/docs/tasks/T01_实验平台需求.md`。
- 操作入口：`course/deploy/retail/README.md`，参数与版本沿其中指针查询。
- 环境证据：`course/.evidence/retail/` 内各独立运行目录及最终核验目录的 `acceptance-summary.json`；运行产物不入库。
