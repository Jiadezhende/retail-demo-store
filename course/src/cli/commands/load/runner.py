"""`load run --plan <路径> --records-dir <目录>`：前台执行分阶段负载并写压测端记录。

负载由固定执行器 Pod 内的有界 Node 进程发出（与 T01 诊断负载同一形态，
三组对照压测位置一致）；每窗口一条 load.jsonl 记录：目标到达率、实际发出率、
完成量、未发出量、五类结果计数、关键操作 P50/P95/P99、订单创建数与阶段标记。
本命令不查集群业务状态；窗口失败记为无效并继续，绝不填零。

CLI 只处理单次 run：记录目录由调用方显式传入，本命令不感知实验编号；
跨 run 的定位与归档归 experiments 层。

计划文件（JSON，样例见 cli/commands/load/plans/smoke.json）：
{
  "name": "smoke",
  "windowSeconds": 15,
  "drainSeconds": 10,              // 可选；窗口收尾等待在飞请求
  "timeoutMs": 8000,
  "maxConcurrency": 64,
  "mix": {"browse": 70, "cart": 20, "checkout": 10},
  "phases": [                     // 四阶段：低负载 / 阶跃 / 渐增 / 回落
    {"name": "baseline", "rps": 1, "durationSeconds": 60},
    {"name": "step", "rps": 5, "durationSeconds": 60},
    {"name": "ramp", "fromRps": 5, "toRps": 12, "durationSeconds": 120},
    {"name": "recover", "rps": 1, "durationSeconds": 60}
  ]
}
"""
from __future__ import annotations

import json
import signal
import sys
import threading
import time
from pathlib import Path

from lib.config import load as load_config
from lib.storage import append_jsonl, write_json_atomic

from cli import output
from cli.commands.load.verify import verify_records
from cli.services.runtime import DEFAULT_EXECUTOR, Session, utc_now
from cli.services.state import pod_ready

COMMAND = "load run"
STAGE = "cli.load"

EXECUTOR_SCRIPT = Path(__file__).with_name("executor.js")
FLOW_KINDS = ("browse", "cart", "checkout")
RESULT_KINDS = ("success", "http4xx", "http5xx", "timeout", "connectError")


class PlanError(ValueError):
    """负载计划非法；对应退出码 2（用法错误）。"""


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------- 计划解析（纯函数）

def parse_plan(data: dict) -> dict:
    if not isinstance(data, dict):
        raise PlanError("plan must be a JSON object")
    phases = data.get("phases")
    if not isinstance(phases, list) or not phases:
        raise PlanError("plan.phases must be a non-empty list")
    parsed_phases = []
    for index, phase in enumerate(phases):
        if not isinstance(phase, dict):
            raise PlanError(f"phases[{index}] must be an object")
        name = phase.get("name")
        duration = phase.get("durationSeconds")
        if not name or not isinstance(name, str):
            raise PlanError(f"phases[{index}].name is required")
        if not isinstance(duration, (int, float)) or duration <= 0:
            raise PlanError(f"phases[{index}].durationSeconds must be positive")
        if "rps" in phase:
            start = end = _rate(phase["rps"], f"phases[{index}].rps")
        elif "fromRps" in phase and "toRps" in phase:
            start = _rate(phase["fromRps"], f"phases[{index}].fromRps")
            end = _rate(phase["toRps"], f"phases[{index}].toRps")
        else:
            raise PlanError(f"phases[{index}] needs rps or fromRps+toRps")
        parsed_phases.append({"name": name, "durationSeconds": float(duration),
                              "fromRps": start, "toRps": end})
    mix = data.get("mix", {"browse": 70, "cart": 20, "checkout": 10})
    if not isinstance(mix, dict) or any(k not in mix or not isinstance(mix[k], (int, float))
                                        or mix[k] < 0 for k in FLOW_KINDS):
        raise PlanError(f"plan.mix must cover {FLOW_KINDS} with non-negative weights")
    if not any(mix[k] > 0 for k in FLOW_KINDS):
        raise PlanError("plan.mix must not be all zero")
    window = data.get("windowSeconds", 15)
    if not isinstance(window, (int, float)) or window <= 0:
        raise PlanError("plan.windowSeconds must be positive")
    return {
        "name": str(data.get("name", "load")),
        "windowSeconds": float(window),
        "drainSeconds": float(data.get("drainSeconds", 10)),
        "timeoutMs": int(data.get("timeoutMs", 8000)),
        "maxConcurrency": int(data.get("maxConcurrency", 64)),
        "mix": {k: float(mix[k]) for k in FLOW_KINDS},
        "phases": parsed_phases,
    }


def _rate(value: object, where: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise PlanError(f"{where} must be a non-negative number")
    return float(value)


def windows(plan: dict) -> list[dict]:
    """把阶段切成固定窗口；每窗口给出起止速率与目标到达量（梯形积分）。"""
    result = []
    width = plan["windowSeconds"]
    offset = 0.0
    for phase in plan["phases"]:
        span = phase["durationSeconds"]
        cursor = 0.0
        while cursor < span - 1e-9:
            length = min(width, span - cursor)
            rate_start = phase["fromRps"] + (phase["toRps"] - phase["fromRps"]) * (cursor / span)
            rate_end = phase["fromRps"] + (phase["toRps"] - phase["fromRps"]) * ((cursor + length) / span)
            result.append({
                "phase": phase["name"],
                "offsetSeconds": offset,
                "seconds": length,
                "fromRps": rate_start,
                "toRps": rate_end,
                "targetArrivals": (rate_start + rate_end) / 2 * length,
            })
            cursor += length
            offset += length
    return result


def rates_per_second(window: dict) -> list[int]:
    """窗口内逐秒目标到达数；总量按窗口目标取整，逐秒线性插值。"""
    whole = int(round(window["targetArrivals"]))
    seconds = max(1, int(round(window["seconds"])))
    if whole <= 0:
        return [0] * seconds
    base, remainder = divmod(whole, seconds)
    rates = [base] * seconds
    ascending = window["toRps"] > window["fromRps"]
    descending = window["toRps"] < window["fromRps"]
    if ascending or descending:
        # 斜率方向体现在余数分布上：ramp 上升时余数靠后，下降时靠前
        order = range(seconds) if ascending else reversed(range(seconds))
        for index in list(order)[:remainder]:
            rates[index] += 1
    else:
        # 平坦窗口：余数均匀间隔铺开，避免低速率到达集中在窗口前段
        step = seconds / remainder if remainder else 0
        for k in range(remainder):
            rates[min(seconds - 1, int((k + 0.5) * step))] += 1
    return rates


# ---------------------------------------------------------------------- 执行

def _build_script(params: dict) -> str:
    return "const PARAMS = " + json.dumps(params, separators=(",", ":")) + ";\n" + \
        EXECUTOR_SCRIPT.read_text(encoding="utf-8").replace("const P = PARAMS;", "const P = PARAMS;", 1)


def _executor_target(session: Session, executor: str) -> str:
    """把 deployment/checkout 解析为具体就绪 Pod，保证压测位置可记录、可复现。"""
    if executor.startswith("pod/"):
        return executor
    if executor.startswith("deployment/"):
        name = executor.split("/", 1)[1]
        pods = [pod for pod in session.cluster.workload_pods("deployment", name,
                                                             namespace=session.namespace)
                if not pod["metadata"].get("deletionTimestamp")
                and pod_ready(pod)]
        if not pods:
            raise RuntimeError(f"执行器 {executor} 没有就绪 Pod；先确认商城已 deploy")
        return "pod/" + sorted(p["metadata"]["name"] for p in pods)[0]
    raise PlanError(f"unsupported executor: {executor}")


def run(*, plan: Path, records_dir: Path) -> int:
    try:
        raw = load_config(Path(plan))
        parsed = parse_plan(raw)
    except PlanError as error:
        return output.fail(COMMAND, stage=STAGE, message=str(error), exit_code=2)
    except Exception as error:
        return output.fail(COMMAND, stage=STAGE, message=f"plan 读取失败: {error}", exit_code=2)

    session = Session()
    if not session.namespace_exists():
        raise RuntimeError(f"namespace {session.namespace} 不存在；先运行 python -B -m cli deploy fixed")
    executor = _executor_target(session, DEFAULT_EXECUTOR)
    records_dir = Path(records_dir)
    records_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = records_dir.parent / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    load_path = records_dir / "load.jsonl"

    plan_windows = windows(parsed)
    stop = threading.Event()

    def handler(signum, frame):  # noqa: ARG001
        stop.set()

    signal.signal(signal.SIGINT, handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handler)

    endpoints = {"catalog": "http://catalog:80", "carts": "http://carts:80",
                 "ui": "http://ui:80"}
    log(f"load windows={len(plan_windows)} executor={executor} -> {load_path}")

    started = utc_now()
    written = 0
    stopped_early = False
    phase_seen: dict[str, int] = {}
    for index, window in enumerate(plan_windows):
        if stop.is_set():
            stopped_early = True
            break
        first_in_phase = phase_seen.get(window["phase"], 0) == 0
        phase_seen[window["phase"]] = phase_seen.get(window["phase"], 0) + 1
        params = {
            "windowSeconds": window["seconds"],
            "drainSeconds": parsed["drainSeconds"],
            "ratesPerSecond": rates_per_second(window),
            "timeoutMs": parsed["timeoutMs"],
            "maxConcurrency": parsed["maxConcurrency"],
            "mix": parsed["mix"],
            "endpoints": endpoints,
        }
        script = _build_script(params)
        wstart = utc_now()
        record: dict[str, object] = {
            "record": "load", "windowIndex": index,
            "phase": window["phase"], "phaseStart": first_in_phase,
            "window": {"start": wstart.isoformat(), "end": None,
                       "seconds": window["seconds"], "valid": False,
                       "reason": "not executed"},
            "targetArrivals": window["targetArrivals"],
            "fromRps": round(window["fromRps"], 3), "toRps": round(window["toRps"], 3),
            "location": {"executor": executor, "namespace": session.namespace},
        }
        timeout = window["seconds"] + parsed["drainSeconds"] + 45
        try:
            text = session.cluster.run(
                ["exec", "-i", "-n", session.namespace, executor, "--", "node"],
                stdin=script, timeout=timeout)
        except Exception as error:
            record["window"]["end"] = utc_now().isoformat()
            record["window"]["reason"] = f"executor failed: {error}"
            append_jsonl(load_path, record)
            (raw_dir / f"window-{index:04d}.log").write_text(str(error), encoding="utf-8")
            written += 1
            continue
        (raw_dir / f"window-{index:04d}.log").write_text(text, encoding="utf-8")
        wend = utc_now()
        record["window"]["end"] = wend.isoformat()
        record["window"]["seconds"] = round((wend - wstart).total_seconds(), 3)
        try:
            result = json.loads(text.strip().splitlines()[-1])
            for key in RESULT_KINDS:
                int(result["results"][key])
            issued = int(result["issued"])
            completed = int(result["completed"])
            responded = sum(int(result["results"][key])
                            for key in ("success", "http4xx", "http5xx"))
            classified = sum(int(result["results"][key]) for key in RESULT_KINDS)
            if completed != responded or issued != classified:
                raise ValueError("inconsistent executor counters")
            update = {
                "window": {**record["window"], "valid": True, "reason": None},
                "targetArrivals": result["targetArrivals"],
                "issued": issued,
                # 分母用实测窗口秒数（含 drain），与记录自洽
                "issuedRate": round(issued / record["window"]["seconds"], 3),
                "completed": completed,
                "unissued": int(result["unissued"]),
                "results": {key: int(result["results"][key]) for key in RESULT_KINDS},
                "latencyMs": result["latencyMs"],
                "ordersCreated": int(result["ordersCreated"]),
            }
        except Exception as error:
            record["window"]["reason"] = f"bad executor output: {error}"
            append_jsonl(load_path, record)
            written += 1
            continue
        record.update(update)
        append_jsonl(load_path, record)
        written += 1

    finished = utc_now()
    verification = verify_records(records_dir=records_dir)
    summary = {
        "record": "loadSummary", "plan": parsed["name"],
        "mix": parsed["mix"], "windowSeconds": parsed["windowSeconds"],
        "timeoutMs": parsed["timeoutMs"], "maxConcurrency": parsed["maxConcurrency"],
        "phases": [{"name": p["name"], "durationSeconds": p["durationSeconds"],
                    "fromRps": p["fromRps"], "toRps": p["toRps"]} for p in parsed["phases"]],
        "startedAt": started.isoformat(), "finishedAt": finished.isoformat(),
        "stoppedEarly": stopped_early,
        "windowsPlanned": len(plan_windows), "windowsWritten": written,
        "location": {"executor": executor, "namespace": session.namespace},
        "verification": verification,
    }
    write_json_atomic(records_dir / "load-summary.json", summary)
    return output.emit({
        "schemaVersion": output.SCHEMA_VERSION, "command": COMMAND, "ok": True,
        "records": session.evidence_rel(records_dir),
        "evidence": session.evidence_rel(records_dir),
        "summary": summary,
    })
