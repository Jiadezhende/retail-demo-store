# T06 课程设计论文与最终交付索引

本目录存放第十组选题 6《零售商城弹性容量管理》的课程设计论文 LaTeX 源码、编译成品 PDF 及项目最终成果交付索引。演示 PPT（v4，15 页）、逐页讲稿与录屏资产位于 [../presentation/README.md](../presentation/README.md)；课程文档总导航见 [../index.md](../index.md)。

## 一、论文文件与编译方式

- 论文源码：[T06-paper.tex](T06-paper.tex)（中文学术排版，基于 `ctexart`，直接引用 `../presentation/assets/figs/` 中的高分辨率配图）
- 排版成品：[T06-paper.pdf](T06-paper.pdf)（XeLaTeX 编译输出）
- 基线版本：AWS Containers Retail Sample `v1.6.3`（镜像摘要 `sha256:d479627f…`），参数冻结提交 `cccd74a`，执行器修复提交 `60f84cd`

在 `course/docs/paper/` 目录下使用 XeLaTeX 编译两次以生成完整交叉引用与页码：

```powershell
xelatex -interaction=nonstopmode T06-paper.tex
xelatex -interaction=nonstopmode T06-paper.tex
```

> 说明：编译需本机安装支持中文的 XeLaTeX 环境（如 TeX Live / MiKTeX，含 `ctex`、`algorithm2e`、`tcolorbox`、`xurl` 等宏包）；若使用便携版 TeX Live，将其 `bin/windows`（或对应平台 `bin` 目录）加入 `PATH` 后运行上述命令即可复编。

## 二、最终成果交付索引（T06 要求）

| 成果类别 | 仓库路径 | 说明 |
| --- | --- | --- |
| 公共库与 CLI / 控制器 / 实验编排 | `course/src/{lib,cli,autoscaler,experiments}/` | 仅依赖 Python 标准库（绘图按需 `matplotlib`）；总入口与依赖约束见 [src/README.md](../../src/README.md)；全仓离线测试 485 项 |
| 平台集成测试 | `course/integration/` | T01 真实平台验收与离线测试（71 项）；说明见 [integration/README.md](../../integration/README.md) |
| 部署资产与冻结参数 | `course/deploy/`、`course/skills/kind-cluster/` | `retail/overlays/local/`（含 `quota.yaml`、`lifecycle.yaml`）、`control/autoscaler/params.json`（10/6 冻结）、`cluster.json`（三节点预算校正参数） |
| S0 容量标定记录 | `course/docs/experiments/20261220-s0-capacity/` | 单副本容量参考探测、瓶颈定位与离线回放选参依据 |
| T04 连续性验证记录 | `course/docs/experiments/20261215-continuity-baseline/` | `carts` 无 `preStop` 基线与 `preStop sleep 10` 修正前后对照记录 |
| E01 正式对照记录 | `course/docs/experiments/20261220-t05-formal/` | B0 / B1 / B2 正式对照 `meta.md`、`notes.md`、`result.json` 与 `analysis/` 下的 CSV、汇总 JSON 及图表 |
| 答辩演示与录屏资产 | `course/docs/presentation/` | `T06-presentation-v4.pptx/.pdf`（15 页）、`逐页讲稿.md`、`演示脚本.md`、`assets/demo/demo-recording.mp4` 及全部配图 |

## 三、核心运行入口（无需口头解释）

以下均在 `course/src/` 目录下使用 Python 3.12+ 执行：

```powershell
# 1. 无需集群：运行全仓离线单元测试
python -B -m unittest discover -s . -p "test_*.py" -v

# 2. 检查集群就绪状态与实时预算快照（建群与校正见 course/skills/kind-cluster/SKILL.md）
python -B -m cli check
python -B -m cli status

# 3. 重置实验数据初态并切换至 B2 自研共享预算控制器
python -B -m cli restore
python -B -m cli deploy autoscaler

# 4. 串行执行 E01 正式三组对照矩阵（B0 -> B1 -> B2，约 45-50 分钟）
python -B -m experiments run --matrix experiments/plans/modes.json --output-dir ..\.evidence\experiments\E01-replay --timeout 1800

# 5. 离线分析与连续性窗口归因
python -B -m experiments analyze --records-dir <records_dir> --output-dir <out_dir>
python -B -m experiments continuity-analyze --records-dir <records_dir> --service carts --output-dir <out_dir>
```

## 四、团队分工（第十组 · 选题 6）

| 角色 | 成员 | 主责范围 |
| --- | --- | --- |
| A | 印伟辰 | 三节点平台环境、系统架构、部署/切换 CLI 与集成测试（论文第 2、3 节） |
| B | 文启舟 | 四阶段购物压测与观测采集工具链、字段字典与自检（论文第 4 节） |
| C | 邓昊夫 | 共享预算容量策略、集群内 `autoscaler` 控制器与 S0 离线回放（论文第 5、6 节） |
| D | 朱泽霖（组长） | 正式对照实验执行、连续性验证与工程修复、合稿与最终演示（论文第 6、7、8、9 节） |
