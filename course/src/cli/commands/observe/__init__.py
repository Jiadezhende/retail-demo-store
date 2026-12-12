"""观测与导出：前台采样并写 cluster / events 记录。

sampler 前台运行：逐窗口写 cluster.jsonl（服务级 + Pod 级 + 预算），
事件归一规则在 cli.services.events，收尾汇总在 cli.services.records；
不设后台常驻服务；窗口缺失标无效，不填零。
"""
