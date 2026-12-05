"""`events [--since <时段>] [--service <名>]` 命令骨架：事件流查询。

TODO(B): 归一伸缩触发、Pod 生命周期、控制器决策与异常；--since 的时段
解析与记录来源待定，查询不依赖后台进程在线。
"""

from cli import output

COMMAND = "events"
STAGE = "cli.query"


def run(*, since: str | None = None, service: str | None = None) -> int:
    """TODO(B): 读取并输出事件流。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="events 尚未实现；骨架阶段只提供命令面与输出契约",
    )
