"""集群内传输：ServiceAccount token/CA 直连 API server。

集群内运行是 autoscaler 的默认形态；token 与 CA 由挂载的 ServiceAccount
提供。本层仍是唯一集群访问入口，上层不得自行读取 token、拼接 HTTP 请求，
也不得回退到宿主 kubectl。
"""
from collections.abc import Mapping


def load_config() -> Mapping[str, object]:
    """TODO(A): 从 ServiceAccount 挂载读取地址、token 与 CA；缺失必须报错。"""
    raise NotImplementedError("TODO(A): 实现集群内配置加载")


def request(
    path: str,
    method: str = "GET",
    body: Mapping[str, object] | None = None,
) -> Mapping[str, object]:
    """TODO(A): 发送单次集群 API 请求并解析响应；失败必须抛出，不降级为空。"""
    raise NotImplementedError("TODO(A): 实现集群内 API 请求")
