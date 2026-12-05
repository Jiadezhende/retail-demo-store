# 开发记录

一次 PR / 一个功能完成时写一条，文件写完不再修改。历史记录靠 git 追溯，不靠回改文档。

## 规则

- 命名：`YYYYMMDD-<角色>-<主题>.md`，例如 `20261206-A-kind-cluster-skill.md`。
- 只追加新文件；发现旧记录有错，在新记录里写"更正 `<文件名>`"，不回去改。
- 只写指针与结论，不贴大段命令输出/数据；数据放 `course/docs/experiments/`，环境产物放 `course/.evidence/`。
- 与 PR 对齐：一个 PR 一条记录，PR 号与提交短哈希写进文件头。

## 模板

复制下面这段改：

```markdown
# 2026-12-06 A｜kind-cluster skill 入库

- PR：#12 · 分支 `feat/course-skill` · 提交 `a1b2c3d`
- 涉及路径：`course/skills/kind-cluster/`
- 结论：`check` 通过；`build` 未跑（Docker Desktop 未启动）

## 做了什么

## 卡点与处理

## 下一步（谁的什么）

## 引用

- 任务：`course/docs/tasks/T01_实验平台需求.md`
- 实验：`course/docs/experiments/<目录>`（如有）
```
