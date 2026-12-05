"""`restore` 命令骨架：清空已登记卷内业务数据并回到 fixed 模式。

TODO(A): 实现停止写入、清空登记卷、保留 PVC/PV、回到 fixed 并写状态记录。
"""

from cli import output

COMMAND = "restore"
STAGE = "cli.deploy"


def run() -> int:
    """TODO(A): 执行数据与环境恢复并返回退出码。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="restore 尚未实现；骨架阶段只提供命令面与输出契约",
    )
