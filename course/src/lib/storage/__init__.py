"""记录读写：原子 JSON 写入与严格读取；格式由各记录拥有者定义。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def write_json_atomic(path: Path, data: object) -> Path:
    """同目录临时文件写完后原子替换，失败不留半截文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    handle, temporary = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return target


def read_json(path: Path) -> object:
    """读取 JSON；缺失或损坏必须报错，不静默忽略。"""
    target = Path(path)
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"Missing record: {target}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"Corrupt record: {target}: {error}") from error
