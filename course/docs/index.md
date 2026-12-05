# 课程项目材料索引

本页只做导航：每份文档负责什么、该从哪里进入。项目目标、分工、执行规则与运行状态都在链接文档内维护，本页不复述、不摘要。

阅读按层级自顶向下：本页 → [TEAM.md](TEAM.md)（主线）→ 任务需求与协作规范 → [skills/](../skills/)（一项一个 SKILL.md，细节在各自子目录）。

## 文档索引

| 文档 | 负责内容 | 什么时候看 |
| --- | --- | --- |
| [TEAM.md](TEAM.md) | 主线：共同前提、T01—T06 任务清单、四人职责、两周交付节点、接口约定、实验场景、平台当前状态 | 领任务、看分工与排期、确认口径与状态 |
| [COLLABORATION.md](COLLABORATION.md) | 协作规范：目录归属、分支与提交、实验排期、数据归位、单一真源与文档同步 | 提代码、报数据、排实验 |
| [代码空间结构](../src/README_NEW.md) | 四个包的结构、边界、记录模型与命令面 | 开发与接入代码 |
| [迁移前实现](../src/README.md) | 现有控制器、脚本与共用库的接口与 TODO | 读现有代码时 |
| [商城部署](../deploy/retail/README.md) | 官方来源、Kustomize 覆盖、镜像锁、部署验证与单服务源码构建 | 部署或复现商城 |
| [tasks/](tasks/) | 六份任务需求 T01—T06：交付物、验收标准与协作边界 | 看某个任务要做到什么程度 |
| [log/README.md](log/README.md) | 开发记录的命名、模板与写入规则 | 记录一次开发 |
| [experiments/README.md](experiments/README.md) | 实验记录的目录、meta 模板与入库规则 | 归档一组实验 |
| [skills/](../skills/) | 操作 skill 目录：一项一个 SKILL.md；命名、归属与新增约定见协作规范 | 需要某类操作步骤时 |

> 迁移期：`src/` 的结构与命令面以[代码空间结构](../src/README_NEW.md)为准；[迁移前实现](../src/README.md)只描述迁移前的现状与 TODO。

## 目录结构

```text
course/
├─ docs/               课程文档（本页：docs/index.md）
│  ├─ index.md         本页：文档索引
│  ├─ TEAM.md          主线：分工、节点、接口、场景与状态
│  ├─ COLLABORATION.md 协作规范与单一真源
│  ├─ tasks/           任务需求 T01—T06
│  ├─ log/             开发记录（README.md 为规则与模板）
│  └─ experiments/     实验记录（README.md 为规则与模板）
├─ src/                本期实验平台代码空间（结构见 src/README_NEW.md）
├─ deploy/retail/      商城部署配置、锁文件与运行入口（见 README.md）
├─ skills/             操作 skill 目录（一项一个 SKILL.md，不设清单页）
├─ .evidence/          运行产物，不入库
└─ .local/             运行产物，不入库
```

## 维护约定

- 本页只放链接与定位信息；命令、参数、指标、结论与状态写在各自文档内，不在本页重复。
- 引用只沿层级走：上层指向下层，下层只回指上层或主线，不新增同级之间的互相引用。
- 同一事实只在一个文件维护，清单见 [COLLABORATION.md](COLLABORATION.md) 的「单一真源」；其他文档只写指针。
- skill 的增删不进本页：只加 `skills/<name>/` 目录与 `SKILL.md`，归属与命名见 [COLLABORATION.md](COLLABORATION.md) 的目录所有权。
- 新增、改名或删除文档时同步本页条目，保证每个链接可点击；目录规则说明用 `README.md`，项目级索引用 `index.md`，其余文档按主题命名。
