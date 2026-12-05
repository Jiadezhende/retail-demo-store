"""CLI 输出契约：stdout 只写一个 JSON，退出码固定为 0 / 1 / 2。"""
from __future__ import annotations

import json
import sys
from collections.abc import Mapping

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
SCHEMA_VERSION = 1


def emit(payload: Mapping[str, object]) -> int:
    """把一个结果对象写到 stdout 并返回 EXIT_OK。

    调用方保证每次进程只调用一次；日志与进度一律写 stderr。
    """
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
    return EXIT_OK


def success(command: str, payload: Mapping[str, object]) -> int:
    """输出成功结果，补齐 schemaVersion / command / ok。"""
    return emit({"schemaVersion": SCHEMA_VERSION, "command": command, "ok": True, **payload})


def fail(
    command: str,
    *,
    stage: str,
    message: str,
    code: str = "not_implemented",
    exit_code: int = EXIT_USAGE,
    evidence: str | None = None,
) -> int:
    """输出结构化失败结果；骨架命令使用默认 exit_code=2，运行失败传 1。"""
    error: dict[str, object] = {"code": code, "stage": stage, "message": message}
    if evidence:
        error["evidence"] = evidence
    emit({
        "schemaVersion": SCHEMA_VERSION,
        "command": command,
        "ok": False,
        "error": error,
    })
    return exit_code
