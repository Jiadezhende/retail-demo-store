# 2026-12-10 A｜CLI 服务分层第一阶段

- PR：未创建；分支 `feat/cli-services`；提交 `0c429ca`（机械迁移）、`4dc9921`（服务接入）。
- 涉及路径：`course/src/cli/commands/deploy/`、`course/src/cli/services/`、`course/src/lib/kubernetes/`。
- 结论：主线 49 项离线测试通过；临时克隆合入观测提交 `a6f09d7` 后 95 项通过；未访问真实集群。

## 做了什么

- 部署流程迁入 commands；配置解析、清单目录/摘要、集群组装、实时控制模式提取为 services。
- 保留部署异常适配、证据、租约和恢复/失败阶段判定。
- 未修改 query/observe/load 与 lib.metrics/storage，留给观测分支正常合入。

## 卡点与处理

- 试合并只有 README 状态表冲突；保留新部署路径与观测已实现状态后测试通过，源码自动合并。

## 下一步（谁的什么）

- 第二阶段在独立集成分支合入观测，再迁移命令、事件、记录与文件工具；集群验收留维护窗口。

## 引用

- 任务：`course/docs/tasks/T01_实验平台需求.md`。
- 结构：`course/src/README.md`。
