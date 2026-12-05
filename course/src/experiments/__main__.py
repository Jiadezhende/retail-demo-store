"""``python -m experiments`` 入口；骨架阶段只返回结构化 not_implemented。

评测层只通过 subprocess 调 ``python -m cli ...``：不直连集群、不改副本、
不 import cli/autoscaler（README_NEW 第 1、5 节）。

TODO(D): ``run`` 接入 batch.load_matrix / run_matrix 与 manifest 归档。
"""
import argparse
import json
from collections.abc import Sequence

SCHEMA_VERSION = 1


def build_parser() -> argparse.ArgumentParser:
    """构造命令行解析器；``run`` 是唯一子命令。"""
    parser = argparse.ArgumentParser(
        prog="experiments",
        description="批量评测入口：读实验矩阵，逐条调用 CLI 并归档（骨架阶段）",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="按实验矩阵执行一组实验")
    run_parser.add_argument(
        "--matrix",
        required=True,
        metavar="路径",
        help="实验矩阵 JSON 路径",
    )
    return parser


def not_implemented(command: str, message: str) -> int:
    """向 stdout 输出一个 not_implemented JSON，并返回退出码 2。"""
    payload = {
        "schemaVersion": SCHEMA_VERSION,
        "command": command,
        "ok": False,
        "error": {"code": "not_implemented", "message": message},
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数并分发；骨架阶段 ``run`` 一律返回 not_implemented。"""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "run":
        parser.error(f"unknown command: {args.command}")
    return not_implemented(
        "experiments.run",
        f"骨架阶段不执行编排：{args.matrix}",
    )


if __name__ == "__main__":
    raise SystemExit(main())
