# 实验平台代码

主线见 [TEAM.md](../docs/TEAM.md)，归属见 [协作规范](../docs/COLLABORATION.md)。

## 包结构

```text
course/src/
├─ capacity_scheduler/       B2 常驻容量控制程序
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

## 依赖与运行边界

- 顶层区分程序、脚本和库，控制器内部再按职责分层。
- 控制器和脚本可依赖 `lib`，不互相导入内部实现；环境脚本通过公开命令控制 B2。
- `lib` 不反向依赖上述两包，不包含容量规则或实验编排。
- `core` 不访问网络、文件、系统时钟；时间和历史状态由调用方传入。
- `controller` 依赖核心及端口，`adapters` 复用共用库实现端口，`main.py` 组装组件。
- 脚本可以调用其他脚本包的公开函数完成编排。
- 控制器采用单进程、单串行循环，统一处理双服务预算；不替代 Kubernetes Scheduler。
  部署清单、控制周期和进程管理仍为 TODO。

## 接口与 TODO

沿用仓库 Python 工具路线，语法按根目录配置兼容 Python 3.12，当前仅依赖标准库。
包的 `__init__.py` 提供最小接口，代码增多后再拆文件。
所有操作函数均抛出 `NotImplementedError`；Protocol 仅声明接口。
导入包不会启动线程、子进程或访问集群。

| 包 | 公开接口 | 待实现重点 |
| --- | --- | --- |
| [core](capacity_scheduler/core/__init__.py) | `decide` | 预算分配、最低副本、稳定窗口与异常数据保护 |
| [ports](capacity_scheduler/ports/__init__.py) | 四个 Reader/Executor/Recorder 协议 | 冻结输入输出类型 |
| [controller](capacity_scheduler/controller/__init__.py) | `CapacityController.reconcile / run` | 资源释放确认、停止与重启保护 |
| [adapters](capacity_scheduler/adapters/__init__.py) | 四个 `build_*` 工厂 | 复用共用库实现端口 |
| [main](capacity_scheduler/main.py) | `start / stop / status` | 前台常驻、进程定位、信号及在途操作处理 |
| [environment](scripts/environment/__init__.py) | `deploy / restore / switch_mode` | 阶段边界与控制方互斥 |
| [workload](scripts/workload/__init__.py) | `run` | 复用 Artillery 起点，隔离会话并核对购物结果 |
| [collection](scripts/collection/__init__.py) | `collect` | 可停止的指标和事件采集 |
| [continuity](scripts/continuity/__init__.py) | `run` | HPA/B2 停用后执行 C1/C2 |
| [experiments](scripts/experiments/__init__.py) | `run` | 冻结配置、管理子进程、失败留证与清理 |
| [analysis](scripts/analysis/__init__.py) | `analyze` | 关联数据、统计及绘图 |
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
python -B -m capacity_scheduler.main --help
Pop-Location
```

预期显示帮助。执行 `start/stop/status --config <路径>` 当前均以状态码 2 报告 TODO，
不读取配置、不操作实际控制器。脚本暂仅有可导入函数，CLI 参数仍待实现。
源码根为 `course/src`，不安装名为 `lib` 的全局包。

下一步先对齐接口数据结构，再实现规则、共用库和适配器，最后接通控制循环与脚本。
现有集群 skill 保持原位置；初始化不代表商城阶段开始或验收完成。
