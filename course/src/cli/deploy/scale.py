"""`scale --service <名> --replicas <n>` 命令骨架。

仅 fixed 模式可用：要求无 HPA、无控制器在跑，服务已登记。
TODO(A): 实现前置校验、改副本、等待就绪与触发消息证据；不与 deploy 并发。
"""

from cli import output

COMMAND = "scale"
STAGE = "cli.deploy"


def run(*, service: str, replicas: int) -> int:
    """TODO(A): 调整单个已登记服务的副本数并输出触发消息。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="scale 尚未实现；骨架阶段只提供命令面与输出契约",
    )
