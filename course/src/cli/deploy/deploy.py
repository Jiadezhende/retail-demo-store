"""`deploy [fixed|hpa|autoscaler] [--smoke]` 命令骨架。

TODO(A): 实现加锁、镜像准备、停旧控制方、启动目标模式、断言只有一个副本
控制方，并记录 mode/version/digest/paramsSha256/manifestSha256。
"""

from cli import output

COMMAND = "deploy"
STAGE = "cli.deploy"


def run(*, mode: str = "fixed", smoke: bool = False) -> int:
    """TODO(A): 执行声明式部署或模式切换，返回退出码。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="deploy 尚未实现；骨架阶段只提供命令面与输出契约",
    )
