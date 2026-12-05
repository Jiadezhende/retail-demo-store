"""CLI 输出契约：stdout 只写一个 JSON，退出码固定为 0 / 1 / 2。"""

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


def fail(
    command: str,
    *,
    stage: str,
    message: str,
    code: str = "not_implemented",
    exit_code: int = EXIT_USAGE,
) -> int:
    """输出结构化失败结果并返回对应退出码；骨架命令统一使用默认的 2。"""
    emit(
        {
            "schemaVersion": SCHEMA_VERSION,
            "command": command,
            "ok": False,
            "error": {"code": code, "stage": stage, "message": message},
        }
    )
    return exit_code
