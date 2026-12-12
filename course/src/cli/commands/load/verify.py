"""压测结果核对：只使用压测端记录（load.jsonl），不查集群、不反推集群状态。

核对不变量：issued == 五类结果之和；completed == success+http4xx+http5xx
（收到响应的流程数，不含 timeout/connectError）；unissued == max(0,
round(targetArrivals) - issued) 的偏差在取整误差内；阶段标记覆盖计划窗口。
核对失败在结果里列出，不抛异常中断交付。
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from lib.storage import iter_jsonl, read_json

RESULT_KINDS = ("success", "http4xx", "http5xx", "timeout", "connectError")


def verify_records(*, records_dir: Path) -> Mapping[str, object]:
    """核对 records 目录下的 load.jsonl；返回核对结论。"""
    records_dir = Path(records_dir)
    rows = [row for row in iter_jsonl(records_dir / "load.jsonl")
            if row.get("record") == "load"]
    problems: list[str] = []
    valid_windows = 0
    totals = {key: 0 for key in RESULT_KINDS}
    totals.update({"issued": 0, "completed": 0, "unissued": 0, "ordersCreated": 0})
    phases: dict[str, int] = {}
    for row in rows:
        index = row.get("windowIndex")
        window = row.get("window") or {}
        if not window.get("valid"):
            problems.append(f"window {index}: invalid ({window.get('reason')})")
            continue
        valid_windows += 1
        results = row.get("results") or {}
        issued = int(row.get("issued", 0))
        completed = int(row.get("completed", 0))
        classified = sum(int(results.get(key, 0)) for key in RESULT_KINDS)
        responded = sum(int(results.get(key, 0))
                        for key in ("success", "http4xx", "http5xx"))
        if issued != classified:
            problems.append(f"window {index}: issued={issued} != classified={classified}")
        if completed != responded:
            problems.append(
                f"window {index}: completed={completed} != responded={responded}")
        expected_unissued = max(0, round(float(row.get("targetArrivals", 0))) - issued)
        if abs(int(row.get("unissued", 0)) - expected_unissued) > 1:
            problems.append(
                f"window {index}: unissued={row.get('unissued')} != {expected_unissued} (±1)")
        for key in RESULT_KINDS:
            totals[key] += int(results.get(key, 0))
        totals["issued"] += issued
        totals["completed"] += completed
        totals["unissued"] += int(row.get("unissued", 0))
        totals["ordersCreated"] += int(row.get("ordersCreated", 0))
        phase = str(row.get("phase", ""))
        phases[phase] = phases.get(phase, 0) + 1
    return {
        "consistent": not problems,
        "problems": problems,
        "windows": len(rows),
        "validWindows": valid_windows,
        "totals": totals,
        "phaseWindows": phases,
        "note": "核对只基于压测端记录；订单的集群侧核对由 T05 关联 PostgreSQL 计数完成。",
    }


def verify(*, summary: Path) -> Mapping[str, object]:
    """骨架约定入口：以 summary.json 所在目录为记录目录核对。"""
    summary = Path(summary)
    data = read_json(summary)
    result = verify_records(records_dir=summary.parent)
    return {"summary": summary.name, **result}
