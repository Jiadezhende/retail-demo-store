"""`query pods --service <名>` 命令骨架：Pod 级只读视图。

TODO(B): 输出 UID、节点、状态、就绪与逐 Pod 请求计数；只读。
"""

from cli import output

COMMAND = "query pods"
STAGE = "cli.query"


def run(*, service: str) -> int:
    """TODO(B): 读取并输出指定服务的 Pod 明细。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="query pods 尚未实现；骨架阶段只提供命令面与输出契约",
    )
