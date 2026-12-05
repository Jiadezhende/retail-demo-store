"""autoscaler 入口：集群内 start 为主，stop/status 仅宿主调试。"""
import argparse
from collections.abc import Sequence
from pathlib import Path


def start(config: Path) -> None:
    """集群内前台常驻；收到 SIGTERM 先停决策，等在途写入结束后再退出。

    TODO(C): 从 ConfigMap 或环境变量读取参数，组装适配器，启动只读接口
    与串行循环；参数不烘进镜像，配置不从命令行内容读取。
    """
    raise NotImplementedError("TODO(C): 实现集群内前台常驻启动")


def stop(config: Path) -> None:
    """宿主调试入口：停止控制器；集群内运维经 cli，不用本命令。

    TODO(C): 进程定位方式与部署方式需一起确定。
    """
    raise NotImplementedError("TODO(C): 实现宿主调试停止")


def status(config: Path) -> None:
    """宿主调试入口：只读状态快照，不写副本、不改模式。

    TODO(C): 输出当前周期、历史状态与最近一次决策结果。
    """
    raise NotImplementedError("TODO(C): 实现宿主调试状态查询")


def main(argv: Sequence[str] | None = None) -> int:
    """解析命令并分发；当前三个命令都以退出码 2 报告 TODO。"""
    parser = argparse.ArgumentParser(
        description="autoscaler 容量控制器（接口骨架）",
        epilog="start 在集群内前台常驻；stop/status 仅供宿主调试。",
    )
    parser.add_argument("command", choices=("start", "stop", "status"))
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    commands = {"start": start, "stop": stop, "status": status}
    # TODO(C): 实现后移除该捕获，让 start 常驻、stop/status 正常返回。
    try:
        commands[args.command](args.config)
    except NotImplementedError:
        parser.exit(2, "TODO(C): 控制器启停与状态查询尚未实现。\n")


if __name__ == "__main__":
    raise SystemExit(main())
