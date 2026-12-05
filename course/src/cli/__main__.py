"""`python -m cli` 命令分发：只解析参数并调用命令模块，不承载业务逻辑。"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from cli.deploy import deploy, restore, scale, status, stop
from cli.deploy.modes import MODES
from cli.load import runner as load_runner
from cli.observe import sampler
from cli.query import events, pods, services


def build_parser() -> argparse.ArgumentParser:
    """按 README_NEW 第 3 节命令表构造子命令与参数。"""
    parser = argparse.ArgumentParser(
        prog="python -m cli",
        description="实验平台 CLI（骨架阶段：业务命令返回 not_implemented）",
    )
    commands = parser.add_subparsers(
        dest="command", required=True, metavar="<command>"
    )

    deploy_parser = commands.add_parser("deploy", help="安装商城或切换部署模式")
    deploy_parser.add_argument(
        "mode",
        nargs="?",
        choices=tuple(MODES),
        default="fixed",
        help="部署模式，缺省 fixed",
    )
    deploy_parser.add_argument(
        "--smoke", action="store_true", help="部署后执行快速验证"
    )
    deploy_parser.set_defaults(
        handler=lambda args: deploy.run(mode=args.mode, smoke=args.smoke)
    )

    stop_parser = commands.add_parser("stop", help="停止控制方并把业务副本缩到 0")
    stop_parser.set_defaults(handler=lambda args: stop.run())

    status_parser = commands.add_parser("status", help="查看当前模式、副本与指标")
    status_parser.add_argument("--check", action="store_true", help="附加环境检查")
    status_parser.set_defaults(handler=lambda args: status.run(check=args.check))

    restore_parser = commands.add_parser("restore", help="清空业务数据并回到 fixed")
    restore_parser.set_defaults(handler=lambda args: restore.run())

    scale_parser = commands.add_parser("scale", help="仅 fixed 模式下调整单服务副本")
    scale_parser.add_argument("--service", required=True, help="已登记的服务名")
    scale_parser.add_argument("--replicas", required=True, type=int, help="目标副本数")
    scale_parser.set_defaults(
        handler=lambda args: scale.run(service=args.service, replicas=args.replicas)
    )

    query_parser = commands.add_parser("query", help="只读查询")
    query_commands = query_parser.add_subparsers(
        dest="query_command", required=True, metavar="<query>"
    )
    services_parser = query_commands.add_parser("services", help="服务级视图")
    services_parser.set_defaults(handler=lambda args: services.run())
    pods_parser = query_commands.add_parser("pods", help="某服务的 Pod 明细")
    pods_parser.add_argument("--service", required=True, help="服务名")
    pods_parser.set_defaults(handler=lambda args: pods.run(service=args.service))

    events_parser = commands.add_parser("events", help="事件流查询")
    events_parser.add_argument("--since", help="时间窗口，例如 10m")
    events_parser.add_argument("--service", help="只查某个服务")
    events_parser.set_defaults(
        handler=lambda args: events.run(since=args.since, service=args.service)
    )

    observe_parser = commands.add_parser("observe", help="前台采样并写记录")
    observe_parser.add_argument("--experiment", help="实验编号")
    observe_parser.add_argument("--duration", type=int, help="采样时长（秒）")
    observe_parser.set_defaults(
        handler=lambda args: sampler.run(
            experiment=args.experiment, duration=args.duration
        )
    )

    load_parser = commands.add_parser("load", help="压测")
    load_commands = load_parser.add_subparsers(
        dest="load_command", required=True, metavar="<load>"
    )
    load_run_parser = load_commands.add_parser("run", help="前台执行四阶段负载")
    load_run_parser.add_argument(
        "--plan", required=True, type=Path, help="负载计划路径"
    )
    load_run_parser.set_defaults(handler=lambda args: load_runner.run(plan=args.plan))

    return parser


def _configure_streams() -> None:
    """固定 stdout / stderr 为 UTF-8，避免本地编码破坏 JSON 与帮助文本。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """解析 argv 并调用所选命令；未知命令由 argparse 以退出码 2 结束。"""
    _configure_streams()
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
