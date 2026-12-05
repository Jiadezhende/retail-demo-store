"""配置与哈希契约；只做加载、校验与哈希，不含业务规则。

manifestSha256 针对渲染后的清单本身，覆盖探针、preStop 与宽限期等
生命周期配置；paramsSha256 只针对输入参数。两者用途不同，不得互相替代。
"""
from collections.abc import Mapping
from pathlib import Path


def load(path: Path) -> Mapping[str, object]:
    """TODO(A): 读取配置文件；缺失或格式错误必须报错，不用默认值掩盖。"""
    raise NotImplementedError("TODO(A): 实现配置加载")


def validate(data: Mapping[str, object]) -> Mapping[str, object]:
    """TODO(A): 校验字段、类型与必填项，返回校验后的数据；不解释容量规则。"""
    raise NotImplementedError("TODO(A): 实现配置校验")


def sha256_bytes(data: bytes) -> str:
    """TODO(A): 计算字节数据的 sha256 摘要。"""
    raise NotImplementedError("TODO(A): 实现字节摘要")


def sha256_file(path: Path) -> str:
    """TODO(A): 计算文件内容的 sha256 摘要，用于清单与镜像锁定值。"""
    raise NotImplementedError("TODO(A): 实现文件摘要")


def params_sha256(params: Mapping[str, object]) -> str:
    """TODO(A): 以稳定键序规范化后计算参数摘要，避免字典顺序影响结果。"""
    raise NotImplementedError("TODO(A): 实现参数摘要")
