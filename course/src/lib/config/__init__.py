"""配置加载、校验与摘要；只做文件/字段处理，不含容量规则。"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path


class ConfigError(ValueError):
    """配置缺失或格式错误；调用方不得用默认值掩盖。"""


def load(path: Path) -> dict[str, object]:
    """读取 UTF-8 JSON 配置；缺失、非法 JSON 或非对象都抛 ConfigError。"""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ConfigError(f"Missing config file: {target}") from error
    except OSError as error:
        raise ConfigError(f"Cannot read config file: {target}: {error}") from error
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ConfigError(f"Invalid JSON in {target}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"Config must be a JSON object: {target}")
    return data


def require_keys(data: Mapping[str, object], keys: Sequence[str], *, where: str) -> Mapping[str, object]:
    """校验必填键；一次性报告全部缺失字段。"""
    missing = [key for key in keys if key not in data]
    if missing:
        raise ConfigError(f"{where}: missing keys: {', '.join(missing)}")
    return data


def require_mapping(value: object, *, where: str) -> Mapping[str, object]:
    """校验字段是 JSON 对象。"""
    if not isinstance(value, Mapping):
        raise ConfigError(f"{where}: expected a JSON object")
    return value


def canonical_json(value: object) -> str:
    """稳定键序、无多余空白的 JSON，用于摘要与比较。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    """返回十六进制 sha256。"""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """返回文件内容 sha256；文件缺失时抛 ConfigError。"""
    target = Path(path)
    try:
        return sha256_bytes(target.read_bytes())
    except FileNotFoundError as error:
        raise ConfigError(f"Missing file: {target}") from error
    except OSError as error:
        raise ConfigError(f"Cannot read file: {target}: {error}") from error


def params_sha256(params: Mapping[str, object]) -> str:
    """控制参数摘要：按值规范化，忽略文件格式与键序。"""
    return sha256_bytes(canonical_json(params).encode("utf-8"))


def manifest_sha256(items: Sequence[Mapping[str, object]]) -> str:
    """渲染清单摘要：按 kind/namespace/name 排序后规范化。"""
    ordered = sorted(
        items,
        key=lambda item: (
            str(item.get("kind", "")),
            str((item.get("metadata") or {}).get("namespace", "")),
            str((item.get("metadata") or {}).get("name", "")),
        ),
    )
    return sha256_bytes(canonical_json(ordered).encode("utf-8"))
