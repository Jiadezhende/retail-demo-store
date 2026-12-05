# 实验平台代码

主线见 [TEAM.md](../docs/TEAM.md)，归属见 [协作规范](../docs/COLLABORATION.md)。
重构目标为 CLI 形式：结构与接口以 [README_NEW.md](README_NEW.md) 为准。本文只描述迁移前的现状与 TODO，不是设计依据，迁移完成后删除。

## 包结构

```text
course/src/
├─ autoscaler/               集群内常驻容量控制器（新骨架）
│  ├─ core/                  纯容量计算与业务规则
│  ├─ controller/            串行协调循环与执行状态
│  ├─ ports/                 控制器需要的能力接口
│  ├─ adapters/              共用库到控制器端口的转换
│  └─ main.py                公开命令与组件组装入口
├─ scripts/                  按需执行的开发与实验脚本
│  ├─ environment/           部署、恢复、模式切换
│  ├─ workload/              购物负载与业务结果校验
│  ├─ collection/            指标与事件采集
│  ├─ continuity/            C1/C2 隔离验证
│  ├─ experiments/           标定与对照实验编排
│  └─ analysis/              数据关联、统计与绘图
└─ lib/                      共用技术库
   ├─ metrics/               指标访问
   ├─ kubernetes/            集群访问
   └─ storage/               结构化数据读写
```

旧路径 `capacity_scheduler/` 已改名为 `autoscaler/`，旧包不再保留；旧入口 `scripts/environment/` 保留到迁移完成。

## 依赖与运行边界

- 顶层区分程序、脚本和库，控制器内部再按职责分层。
- 控制器和脚本可依赖 `lib`，不互相导入内部实现；环境脚本通过公开命令控制 B2。
- `lib` 不反向依赖上述两包，不包含容量规则或实验编排。
- `core` 不访问网络、文件、系统时钟；时间和历史状态由调用方传入。
- `controller` 依赖核心及端口，`adapters` 复用共用库实现端口，`main.py` 组装组件。
- 脚本可以调用其他脚本包的公开函数完成编排。
- 控制器采用单进程、单串行循环，统一处理双服务预算；不替代 Kubernetes Scheduler。
  部署方式与控制组件预算遵循 TEAM.md A09：正式运行作为同集群的单副本容量控制微服务，宿主机运行用于开发调试。容器构建、部署清单、集群内身份认证、控制周期与启停实现仍为 TODO。

## 接口与 TODO

沿用仓库 Python 工具路线，语法按根目录配置兼容 Python 3.12，当前仅依赖标准库。
包的 `__init__.py` 提供最小接口，代码增多后再拆文件。
除下述商城部署入口外，操作函数仍抛出 `NotImplementedError`；Protocol 仅声明接口。
导入包不会启动线程、子进程或访问集群。

| 包 | 公开接口 | 待实现重点 |
| --- | --- | --- |
| [core](autoscaler/core/__init__.py) | `decide` | 预算分配、最低副本、稳定窗口与异常数据保护 |
| [ports](autoscaler/ports/__init__.py) | 四个 Reader/Executor/Recorder 协议 | 冻结输入输出类型 |
| [controller](autoscaler/controller/__init__.py) | `CapacityController.reconcile / run` | 资源释放确认、停止与重启保护 |
| [adapters](autoscaler/adapters/__init__.py) | 四个 `build_*` 工厂 | 复用共用库实现端口 |
| [main](autoscaler/main.py) | `start / stop / status` | 容器内前台常驻、信号与在途操作处理；启停契约须兼顾集群部署和宿主机调试 |
| [environment](scripts/environment/__init__.py) | `deploy / restore / switch_mode` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；`deploy` 已接入商城固定副本部署；数据恢复与模式切换待实现 |
| [workload](scripts/workload/__init__.py) | `run` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；核实并复用匹配部署基线的上游 Artillery 起点，隔离会话并核对购物结果 |
| [collection](scripts/collection/__init__.py) | `collect` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；可停止的指标和事件采集 |
| [continuity](scripts/continuity/__init__.py) | `run` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；HPA/B2 停用后执行 C1/C2 |
| [experiments](scripts/experiments/__init__.py) | `run` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；冻结配置、管理子进程、失败留证与清理 |
| [analysis](scripts/analysis/__init__.py) | `analyze` | 迁移期实现，目标包见 [README_NEW.md](README_NEW.md)；关联数据、统计及绘图 |
| [metrics](lib/metrics/__init__.py) | `query` | 后端、超时及数据有效性 |
| [kubernetes](lib/kubernetes/__init__.py) | `read_resources / scale_deployment` | 显式集群上下文，区分请求成功与就绪 |
| [storage](lib/storage/__init__.py) | `append_records / read_records` | 格式、追加规则与损坏数据处理 |

`Mapping[str, object]` 是未冻结的数据契约占位，不是已完成的字段字典。
TODO：由 T02 维护字段、单位和窗口，T03 定义计划及执行记录，然后收紧为明确类型与校验。
共用记录遵守主线中的实验编号、UTC 时间、服务名约定；实例事件另带 Pod UID。
不在骨架中写死容量、预算、窗口或实验负载参数。

## 开发入口

从仓库根目录运行（Python 3.12+）：

```powershell
Push-Location course/src
python -B -m autoscaler.main --help
Pop-Location
```

预期显示帮助。执行 `start/stop/status --config <路径>` 当前均以状态码 2 报告 TODO，
不读取配置、不操作实际控制器。`python -B -m cli --help` 是迁移完成后的目标入口；骨架阶段只有命令面，业务命令返回未实现。商城环境 CLI 见 [部署说明](../deploy/retail/README.md)；其余实验脚本的 CLI 仍待实现。
源码根为 `course/src`，不安装名为 `lib` 的全局包。

下一步先对齐接口数据结构，再实现规则、共用库和适配器，最后接通控制循环与脚本。
现有集群 skill 保持原位置；包骨架初始化不代表功能完成，商城阶段进展与验收范围统一见 TEAM.md 的平台当前状态。
