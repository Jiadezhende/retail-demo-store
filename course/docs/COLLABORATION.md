# 组员协作规范

更新日期：2026-12-04 · 适用：四人小组在 `retail-demo-store` 上的课程项目实施期
分工与任务口径见 [TEAM.md](TEAM.md)；环境搭建见 [skills/kind-cluster/SKILL.md](../skills/kind-cluster/SKILL.md)。

## 1. 目录所有权

只改自己负责的目录，其他目录如需修改先在群里说明。

| 目录 / 文件 | 主责 | 其他人 |
| --- | --- | --- |
| `course/skills/<skill>/` | 交付该 skill 的任务负责人（当前 kind-cluster 属 T01 / A） | 只读；新增、改名或删除前先在群里确认归属 |
| `course/docs/tasks/T01` | A | T01 变更须同步 TEAM.md 的接口约定 |
| `course/docs/tasks/T02` | B | — |
| `course/docs/tasks/T03` | C | — |
| `course/docs/tasks/T04—T05` | D | — |
| `course/docs/tasks/T06` | 各自负责自己章节 | 合稿由 D 组织 |
| `course/docs/log/` | 各自的记录 | 只追加，不改别人的历史记录；命名规则见 [log/README.md](log/README.md) |
| `course/docs/experiments/` | D 主笔；meta 条件由 A/B/C 提供 | 在自己负责的目录内写入，不改已归档目录 |
| `course/docs/TEAM.md` | A 维护、D 复核 | 涉及分工变更须两人确认 |
| `course/docs/COLLABORATION.md` | D | 全员可提修改建议 |
| `course/src/capacity_scheduler/` | C：容量控制程序 | 通过公开入口接入，不导入内部实现 |
| `course/src/scripts/environment/` | A：部署、恢复与模式切换 | B2 启停调用控制器公开入口 |
| `course/src/scripts/{workload,collection,experiments,analysis}/` | B 开发工具；D 统一执行 | 评价口径仍由 T05 维护 |
| `course/src/scripts/continuity/` | D：连续性验证 | 正式 B2 中不得手动伸缩 |
| `course/src/lib/kubernetes/` | A：共用集群访问 | 不包含容量决策与模式切换流程 |
| `course/src/lib/{metrics,storage}/` | B：指标访问与数据读写 | 不反向依赖控制器或脚本 |
| 商城部署配置（Kustomize 覆盖） | A | T03 只改伸缩相关字段 |

新增 skill：目录用 `course/skills/<kebab-name>/`，入口为 `SKILL.md`（frontmatter 含 `name`、`description`，文末附参考索引），细节放 `references/`，配置放 `assets/`，脚本放 `scripts/`。归属由交付它的任务主责确认；课程索引只登记 `skills/` 目录，不逐个登记 SKILL。

## 2. 分支与提交

- `master` 保持可复现：随时能从干净克隆跑通 `course/skills/kind-cluster` 的 `check`。
- 工作分支短命名：`feat/<主题>`、`fix/<主题>`、`docs/<主题>`、`exp/<实验编号>`。
- 一次提交只做一件事；提交信息用 `feat:` `fix:` `docs:` `exp:` `chore:` 前缀，正文写"为什么"，不写"改了哪些文件"。
- 不提交：`course/.local/`、`course/.evidence/`、任何 `kubeconfig`、`private/` 目录、个人机器路径。
- 提交前自查：`git status` 里不该出现本机绝对路径与凭据；文档里的命令路径能被另一位组员原样复制执行。

## 3. 实验排期与互不干扰

- 正式对照实验由 D 统一排期、串行执行；排期确定后在群里公告时间段，期间其他人不在共享集群上做部署、手动伸缩或压力测试。
- 开发与自测使用独立 namespace（例如 `dev-<姓名>`），不占用正式实验使用的 namespace 与端口。
- 正式实验前按 [TEAM 的对照方案](TEAM.md#实验场景与对照方案) 确认"只有一个副本控制方"；切换动作统一走 A 提供的入口，不在集群上手工并启两套控制器。
- 实验过程中出现异常，先记录现场（时间、现象、`kubectl` 输出），再决定是否中止；中止的实验保留记录，不覆盖重跑。

## 4. 开发记录、实验数据与环境产物

三类东西三个位置，不混放：

| 位置 | 放什么 | 谁写 | 入库 |
| --- | --- | --- | --- |
| `course/docs/log/` | 一次 PR / 一个功能一条记录 | 每人自己 | 是 |
| `course/docs/experiments/` | 一组实验条件一个目录 | D 主笔，A/B/C 提供片段 | 是（只 `meta` / `result` / `notes` / 图） |
| `course/.evidence/` | 环境验收产物（`check`/`build` 输出） | A | 否 |

- 两类记录的命名、模板与写入规则分别在 [log/README.md](log/README.md) 与 [experiments/README.md](experiments/README.md)，本节只定位置与归属，不重复格式。
- 实验编号由 D 统一分配并写入 `meta.md`；共用数据字段按 [TEAM.md](TEAM.md) 的接口约定，不在此另立一套。
- 阶段验收确需留证时，把 `result.json`、`preflight.json` 这类结论性文件复制进对应 `experiments/` 目录，而不是提交整个 `.evidence/`。

## 5. 单一真源与文档同步

同一事实只在一个文件维护，其他文件写指针，不抄写取值：

| 事实类别 | 唯一维护位置 |
| --- | --- |
| 项目前提、任务清单、角色职责、阶段边界、实验场景、决策、平台当前状态 | [TEAM.md](TEAM.md) |
| 单个任务的交付物、验收标准与协作边界 | [tasks/](tasks/) 中对应文档 |
| 分支、提交、排期、数据归位与文档同步流程 | 本文件 |
| 开发记录、实验记录的命名、模板与入库规则 | [log/README.md](log/README.md)、[experiments/README.md](experiments/README.md) |
| 节点规格、kind/Kubernetes 版本、镜像、网段、端口、预算参数 | [cluster.json](../skills/kind-cluster/assets/cluster.json) |
| 商城部署版本与 Kustomize 覆盖 | T01 交付物 |
| 预算公式与预期 Allocatable | `skills/kind-cluster/references/budget-correction.md` |
| skill 的命名、目录结构与归属 | 本文件「目录所有权」 |
| 各 skill 的操作步骤、配置字段与排错 | 对应 skill 的 `SKILL.md` 及其 `references/` |
| 指标字段字典与采集口径 | T02 交付物 |
| 代码包结构、接口与初始化状态 | [代码空间](../src/README.md)；签名与 TODO 以源码为准 |
| 决策规则与参数 | T03 交付物 |
| 实验评价口径与结论 | T05 交付物 |

数值类事实（版本、配额、预算、超时、镜像摘要）以配置或运行证据为准；其他文档只引用文件与字段，或标明来源与推导，不另立一份“当前值”。

- 需求或约束变化：先判断是否触及 TEAM 的共同前提或实验场景；触及则先改 `TEAM.md` 并补决策记录，再落到 `tasks/T0x`；只影响单个任务交付细节的，直接改对应 `T0x`。
- 平台状态（通过/未验证）只在 `TEAM.md` 的"平台当前状态"用三行维护，不逐条抄实验日志。
- 命令与路径变更（目录移动、配置字段改名）由改动者负责同步该 skill 的 `SKILL.md` 与相关需求文档，否则视为未完成。
- skill 内部引用保持单向：`SKILL.md` → 其 `references/`，`references/` 只回指该 `SKILL.md`；skill 之间不互链。

## 6. 检查点与交接

- 每日 10 分钟同步：昨天完成什么、今天做什么、卡在哪；阻塞超过半天要在群里说明。
- 第 4 天检查点：真实链路、可用指标、有效扩容是否成立；不成立则调整方案，不增加任务。
- 冻结后只做必要修复与重跑；新增想法记入待办，不临时改口径。
- 交接：每个任务交付时留下"起点—入口—命令—预期输出"，保证他人无需口头解释即可接手；最终交付索引由 T06 整理，只汇总源码、数据与运行入口，课程文档导航见 [index.md](index.md)。

## 7. 变更与争议

- 技术方案分歧：先按 `TEAM.md` 的共同前提判断；前提未覆盖的，由主责角色提出方案，D 组织 10 分钟内决策并记录，不长期悬置。
- 影响验收口径的变更必须全员知情；只在个人分支里改口径不算数。
- 与他人实验冲突时，以已公告的正式实验排期优先。
