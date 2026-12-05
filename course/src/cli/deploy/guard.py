"""操作锁接口：deploy / stop / restore / scale 共用的修改互斥。

TODO(A): 用集群 Lease 实现锁，避免并发切换模式或与 scale 交叉执行。
"""

from types import TracebackType


class OperationLock:
    """串行化所有会修改集群的命令。

    deploy / stop / restore / scale 共用本接口：进入上下文即加锁，
    退出即释放；TODO(A): 锁名、租约时长、超时错误与现场记录待定。
    """

    def __init__(self, name: str = "cli-operation") -> None:
        self.name = name

    def acquire(self, *, timeout_seconds: float | None = None) -> None:
        """获取操作锁。TODO(A): 等待上限与超时处理待定。"""
        raise NotImplementedError(f"TODO(A): 获取操作锁 {self.name}")

    def release(self) -> None:
        """释放操作锁。TODO(A): 幂等与租约过期处理待定。"""
        raise NotImplementedError(f"TODO(A): 释放操作锁 {self.name}")

    def __enter__(self) -> "OperationLock":
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.release()
