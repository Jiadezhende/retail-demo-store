"""显式上下文的集群访问，不包含模式切换或容量策略。"""
from . import incluster
from .client import effective_requests, quantity, read_resources, scale_deployment

__all__ = [
    "effective_requests",
    "incluster",
    "quantity",
    "read_resources",
    "scale_deployment",
]
