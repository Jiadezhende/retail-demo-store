# 2026-12-19 B｜高负载全档位验证（HIGHLOAD01）与字段字典冻结核对

- 分支：`docs/b-highload-validation`（自 `9bcdeb6` 切出）。
- 背景：正式实验前的 B 侧准备（A 分工：确认高负载可用，准备观测与压测资料）；同时核对 PR #27（压测达并发上限后继续按计划发压）在真机的表现。
- 环境：kind 集群用本地覆盖网段重建（同 `20261214-B-verify-real-cluster.md` 环境备注），`cli deploy fixed`，`retail-dev`。
- 证据目录：`course/.evidence/experiments/HIGHLOAD01/records`（observe 840s + `s0-unified.json` 全档位压测同目录）。
- 结论：高负载全档位可用；三类记录字段与 `T02_字段字典.md` 一致，字典可进入冻结确认。

## 验证项与结果

| 验证项 | 实测 | 结果 |
| --- | --- | --- |
| 全档位压测执行 | `s0-unified`（基线 1rps/120s → 阶跃 6rps/180s → 渐增 6→16rps/240s → 回落 1rps/180s），48/48 窗口全部写入且 valid，`stoppedEarly=false` | 通过 |
| 高档位成功率 | 全程 4020 次发出、4020 次完成、0 unissued、0 4xx/5xx/timeout/connectError，订单 402；ramp 尾部窗口实测 13.99→14.32→15.12 rps（窗口内渐升，峰值贴合 16 rps 目标） | 通过 |
| PR #27 并发修复 | maxConcurrency=64 下全程 `unissued=0`，压测未因并发上限中断或丢窗口 | 通过 |
| load 口径 | 48/48 窗口 `completed == success+http4xx+http5xx`；`issuedRate == issued / window.seconds`（实测秒） | 通过 |
| cluster 记录 | 342 条（57 采样 × 6 序列）；无效窗口 11 = 首窗口 6 + `counters invalid` 5（全部在压测流量开始前，计数器序列尚不存在，符合「缺失≠零」）；目标服务流量期间 qps 缺失窗口 0；275 个有效服务窗口 | 通过 |
| 事件基线 | 启动标记 70 条历史事件；events.jsonl 0 条（运行期间无扩缩/重启/异常，干净基线符合预期） | 通过 |
| 字段字典一致性 | 抽查 load / cluster / events 三类记录字段名、单位、有效性标记与 `T02_字段字典.md` 一致（含 `unissued`、`window.seconds`、`qps.valid`、`stale/ageSeconds` 等） | 通过 |

## 说明

- 压测峰值窗口 `issuedRate=15.1` 低于名义 16 rps 属计划形态使然：ramp 在窗口内线性上升，窗口均值为区间中值，非工具欠发；`targetArrivals` 与实测发出一致。
- 集群侧 carts 峰值窗口：qps 22.13、CPU 112m、内存 275Mi（requests 256m/512Mi 内，余量充足，高档位未触及资源瓶颈）。
- 验证结束后 `cli stop`，集群保留可恢复。
- 字典冻结：内容已与实现核对一致，待 C/D 在群内确认字段格式与窗口参数后，单独提交把 `T02_字段字典.md` 状态改为「已冻结」；`s0-unified.json` 档位待 C 的 S0 标定结果冻结后替换。

## 下一步（谁的什么）

- C/D：群内确认字段字典 → B 提交冻结。
- C：S0 标定 → 替换 `s0-unified.json` 正式档位。
- B：T06「负载、采集与图表方法」章节草稿已备（数据随正式实验填充）。

## 引用

- 字典：`course/docs/tasks/T02_字段字典.md`；计划：`course/src/cli/commands/load/plans/s0-unified.json`。
- 上次真机复核：`course/docs/log/20261214-B-verify-real-cluster.md`。
