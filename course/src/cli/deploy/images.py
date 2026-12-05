"""deploy 内部步骤：镜像准备骨架，不作为独立命令暴露。

TODO(A): 按镜像锁准备、校验并加载镜像，返回锁定的摘要与本地引用。
"""

from collections.abc import Mapping


def prepare() -> Mapping[str, object]:
    """TODO(A): 准备 deploy 所需镜像；由 deploy 在加锁后调用。"""
    raise NotImplementedError("TODO(A): 实现镜像准备")
