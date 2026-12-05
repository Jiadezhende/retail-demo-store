"""`query services` 命令骨架：服务级只读视图。

TODO(B): 输出模式、期望/实际/就绪副本、endpoint 数与窗口指标；
只读，不改集群，缺失数据不得记成零。
"""

from cli import output

COMMAND = "query services"
STAGE = "cli.query"


def run() -> int:
    """TODO(B): 读取并输出服务级快照。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="query services 尚未实现；骨架阶段只提供命令面与输出契约",
    )
