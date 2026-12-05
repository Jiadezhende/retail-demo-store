"""实验身份与文件清单；三组对照的一致性检查以这些字段为输入。

``manifest.json`` 记录一组实验的身份字段与文件清单，是回溯入口（README_NEW
第 5 节）。三组对照之间只允许策略不同，其余条件必须逐项对上，检查直接以
:data:`MANIFEST_FIELDS` 的字段为输入。

TODO(D): 实现 build / write / validate；字段口径与 T02 的记录字段字典同源，
不在这里另立一套。
"""
from collections.abc import Mapping, Sequence
from pathlib import Path

MANIFEST_FIELDS: tuple[str, ...] = (
    "experimentId",  # 实验编号
    "mode",  # 模式
    "version",  # 版本
    "imageDigest",  # 镜像摘要
    "paramsSha256",  # 控制参数摘要
    "manifestSha256",  # 渲染后清单摘要（含探针、preStop、宽限期）
    "loadParams",  # 负载参数
    "nodeBudget",  # 节点预算
    "loadLocation",  # 压测位置
    "files",  # 文件清单
)


def build(
    *,
    experiment_id: str,
    mode: str,
    version: str,
    image_digest: str,
    params_sha256: str,
    manifest_sha256: str,
    load_params: Mapping[str, object],
    node_budget: Mapping[str, object],
    load_location: str,
    files: Sequence[str],
) -> dict[str, object]:
    """按 MANIFEST_FIELDS 组装 manifest 字典（骨架不写盘）。

    TODO(D): 逐项校验非空与格式；编号由 D 统一分配，这里只记录不生成。
    """
    raise NotImplementedError("TODO(D): 实现 manifest.build")


def write(manifest: Mapping[str, object], path: Path) -> Path:
    """把 manifest 原子写到 path（通常是 ``<id>/manifest.json``）并返回路径。

    TODO(D): 与 lib.storage 的原子写规则保持一致，失败不留半截文件。
    """
    raise NotImplementedError("TODO(D): 实现 manifest.write")


def validate(manifest: Mapping[str, object]) -> None:
    """校验字段齐全与三组对照的条件一致性，缺字段或不一致时抛 ValueError。

    TODO(D): 错误信息带字段名与组别；只比较条件字段，不比较策略与结果。
    """
    raise NotImplementedError("TODO(D): 实现 manifest.validate")
