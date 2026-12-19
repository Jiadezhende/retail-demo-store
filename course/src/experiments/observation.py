"""只读 T02 记录，按真实 UTC 时间区间校验基线与压测覆盖。"""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from lib.storage import iter_jsonl

from experiments.records import parse_ts


@dataclass
class Sample:
    """同一轮 observe 的服务和预算行共用一个区间，Pod 嵌在服务行中。"""

    start: datetime
    end: datetime
    services: set[str] = field(default_factory=set)
    valid_services: set[str] = field(default_factory=set)
    partial_services: set[str] = field(default_factory=set)
    budget: bool = False
    valid_budget: bool = False

    def add(self, row: dict) -> None:
        valid = row["window"].get("valid") is True
        if row.get("kind") == "budget":
            self.budget = True
            self.valid_budget = valid
        elif row.get("kind") == "service" and row.get("target") is True:
            name = row.get("service")
            pods = row.get("pods")
            if (isinstance(name, str) and name and isinstance(pods, list) and pods
                    and all(isinstance(p, dict) and p.get("uid") for p in pods)):
                self.services.add(name)
                if valid:
                    self.valid_services.add(name)
                elif row["window"].get("partial") is True:
                    self.partial_services.add(name)


def interval(row: dict) -> tuple[datetime, datetime]:
    window = row.get("window")
    if not isinstance(window, dict):
        raise ValueError("missing window")
    start, end = parse_ts(window.get("start")), parse_ts(window.get("end"))
    if start is None or end is None:
        raise ValueError(f"invalid UTC interval: {window}")
    # 观测首轮 tick 在粗时钟粒度下可能是零长度（start == end），它不是覆盖证据，
    # 但不应让整批采样解析失败；零长区间天然不与其他窗口形成正长度交集。
    if start > end:
        raise ValueError(f"invalid UTC interval: {window}")
    return start, end


def samples(records: Path) -> list[Sample]:
    ticks = {}
    for row in iter_jsonl(records / "cluster.jsonl"):
        if row.get("record") != "cluster":
            continue
        key = interval(row)
        if key not in ticks:
            ticks[key] = Sample(*key)
        ticks[key].add(row)
    return list(ticks.values())


def baseline(ticks: list[Sample]) -> set[str]:
    # TEAM A02 约定两个目标，名称沿用 T02 的 target 标记。首轮无差分，允许 valid=false。
    for tick in ticks:
        if tick.budget and len(tick.services) == 2:
            return tick.services
    return set()


def load_windows(records: Path, written: int) -> list[tuple[datetime, datetime]]:
    windows = []
    for row in iter_jsonl(records / "load.jsonl"):
        window = interval(row)
        if (row.get("record") != "load" or row.get("windowIndex") != len(windows)
                or row["window"].get("valid") is not True
                or window[0] >= window[1]):
            raise ValueError(f"invalid or out-of-order load window {len(windows)}")
        windows.append(window)
    if not windows or len(windows) != written:
        raise ValueError(f"load.jsonl has {len(windows)} windows, expected {written}")
    return windows


def check_coverage(ticks: list[Sample], targets: set[str],
                   windows: list[tuple[datetime, datetime]], *,
                   partial_services: Collection[str] = ()) -> str | None:
    """每个负载窗口应与至少一轮有效采样有正交集，不要求边界对齐或发生伸缩。

    ``partial_services`` 指定允许在指标补齐过渡窗中以 ``valid=false,
    partial=true`` 参与覆盖的目标（Pod 身份完整、同轮其余目标与预算有效）。
    原始无效采样保持不变；多窗口实验仍要求压测期间至少一次两个目标都完整
    的有效采样。
    """
    allowed = set(partial_services)

    def covered(tick: Sample) -> bool:
        if not tick.valid_budget:
            return False
        for service in targets:
            if service in tick.valid_services:
                continue
            if service in allowed and service in tick.partial_services:
                continue
            return False
        return True

    for index, (start, end) in enumerate(windows):
        overlapping = [tick for tick in ticks if tick.start < end and start < tick.end]
        if any(covered(tick) for tick in overlapping):
            continue
        missing = []
        if not any(tick.valid_budget for tick in overlapping):
            missing.append("budget")
        for service in sorted(targets):
            if not any(service in tick.valid_services for tick in overlapping):
                missing.append(f"{service} service/pods")
        detail = ", ".join(missing) or "complete simultaneous sample"
        return f"load window {index} missing valid observe coverage: {detail}"
    # 多窗口实验至少要在压测期间完成一次有效采样。收尾时才恢复的单个长窗
    # 可能与所有负载窗口相交，却没有任何中间观测点。
    if len(windows) > 1 and not any(
        windows[0][0] < tick.end <= windows[-1][1] and tick.valid_budget
        and targets <= tick.valid_services for tick in ticks
    ):
        return "no complete target/pod/budget sample during load"
    return None
