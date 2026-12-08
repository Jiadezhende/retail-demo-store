"""观测与导出：前台采样并写 cluster / events 记录。

sampler 前台运行：逐窗口写 cluster.jsonl（服务级 + Pod 级 + 预算），
并把伸缩触发、Pod 生命周期、控制器决策与异常归一后追加 events.jsonl；
export 在收尾时汇总记录目录。不设后台常驻服务；窗口缺失标无效，不填零。
"""
