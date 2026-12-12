"""记录读写：原子 JSON 写入、严格读取与 JSONL 追加/读取（T02 维护）。

三类实验记录（load / cluster / events）都以 JSONL 落盘：一行一个 JSON 对象，
字段字典见 course/docs/tasks/T02_字段字典.md。缺失或损坏必须报错，不静默忽略。
"""
from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator, Mapping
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


def append_jsonl(path: Path, record: Mapping[str, object]) -> Path:
    """追加一行 JSON 记录并 fsync；单行序列化失败时不碰文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with target.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
    return target


def read_jsonl(path: Path) -> list[dict[str, object]]:
    """严格读取 JSONL：空文件返回空表，坏行带行号报错。"""
    return list(iter_jsonl(path))


def iter_jsonl(path: Path) -> Iterator[dict[str, object]]:
    """逐行读取 JSONL；缺失文件返回空迭代（记录尚未产生不是错误）。"""
    target = Path(path)
    if not target.is_file():
        return
    with target.open("r", encoding="utf-8") as stream:
        for number, line in enumerate(stream, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                value = json.loads(text)
            except json.JSONDecodeError as error:
                raise ValueError(f"Corrupt JSONL record: {target}:{number}: {error}") from error
            if not isinstance(value, dict):
                raise ValueError(f"JSONL record must be an object: {target}:{number}")
            yield value
