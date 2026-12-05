"""`observe [--experiment <编号>] [--duration <秒>]` 命令骨架：前台采样。

TODO(B): 采样指标、Pod 状态与事件并归一伸缩触发、Pod 生命周期与指标窗口；
写 cluster/events 记录，SIGINT/SIGTERM 优雅收尾，不设常驻服务。
"""

from cli import output

COMMAND = "observe"
STAGE = "cli.observe"


def run(*, experiment: str | None = None, duration: int | None = None) -> int:
    """TODO(B): 前台采样指定时长并写记录。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="observe 尚未实现；骨架阶段只提供命令面与输出契约",
    )
