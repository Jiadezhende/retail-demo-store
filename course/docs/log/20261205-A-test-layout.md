# 2026-12-05 A｜测试入口统一为 discover，同包放置写成硬约束

- PR：#1 · 分支 `docs/test-layout` · 提交 `9c87356`
- 涉及路径：`course/src/README.md`、`course/deploy/README.md`、`course/deploy/retail/README.md`
- 结论：离线测试从手写 6 个模块改为 `unittest discover`，覆盖 34 → 41 项；测试与被测模块同包写入代码空间硬约束 8，部署侧文档只留指针。

## 做了什么

- 代码空间总纲硬约束新增第 8 条：`test_<模块>.py` 与被测模块同包，不设独立 `tests/` 目录；批量入口统一 `discover`，开发时仍可单跑某个模块。
- 附录 B 的离线测试命令改为 `python -B -m unittest discover -s . -p "test_*.py" -v`。
- 部署配置总纲与商城 README 删除重复的模块清单，改为指向代码空间附录 B。

## 卡点与处理

- 原清单漏掉 `autoscaler.test_autoscaler`、`experiments.test_experiments`：文档命令只覆盖 34 项，实际 41 项；改为发现式入口后不再依赖人工维护名单。
- 同一条命令原在三份文档各存一份，属单一真源漂移；保留代码空间一处，其余写指针。

## 下一步（谁的什么）

- 合入 `docs/course-materials` 后，各人新增测试只需放回被测包内，不必改文档命令。

## 引用

- 代码空间：[src/README.md](../../../src/README.md) 硬约束 8 与附录 B。
- 协作规范：[COLLABORATION.md](../COLLABORATION.md)「单一真源与文档同步」。
