"""控制器公开命令入口；当前只提供帮助和 TODO 失败提示。"""
import argparse
from collections.abc import Sequence
from pathlib import Path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B2 容量控制器（接口骨架）")
    parser.add_argument("command", choices=("start", "stop", "status"))
    parser.add_argument("--config", type=Path, required=True)
    parser.parse_args(argv)
    # TODO(C): start 前台常驻；stop/status 的进程定位与部署方式需一起确定。
    # TODO(C): 配置校验、适配器组装、信号处理；停止须等待在途写入结束。
    parser.exit(2, "TODO: 控制器启停与状态查询尚未实现。\n")


if __name__ == "__main__":
    raise SystemExit(main())
