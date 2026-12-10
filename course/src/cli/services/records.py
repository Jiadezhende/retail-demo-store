"""记录定位与检索：实验记录目录布局、跨实验检索与收尾汇总。

记录根目录为 `course/.evidence/experiments/<实验编号>/records/`；本模块只定位、
读取与汇总记录，不访问集群。字段口径见 course/docs/tasks/T02_字段字典.md。
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from lib.storage import iter_jsonl, write_json_atomic

from .settings import COURSE_ROOT, REPO_ROOT


def records_root() -> Path:
    """全部实验记录的根目录。"""
    return COURSE_ROOT / ".evidence/experiments"


def experiment_records_dir(experiment: str) -> Path:
    """某次实验的记录目录（不创建）。"""
    return records_root() / experiment / "records"


def recorded_files(name: str, root: Path | None = None) -> list[Path]:
    """所有实验目录下的某类记录文件（按实验编号排序）。"""
    base = Path(root) if root is not None else records_root()
    if not base.is_dir():
        return []
    return sorted(
        (path for path in base.glob(f"*/records/{name}") if path.is_file()),
        key=lambda path: path.parent.parent.name,
    )


def evidence_rel(path: Path) -> str:
    """证据/记录文件的仓库相对路径，用于输出契约。"""
    try:
        return str(Path(path).resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def summarize(*, records_dir: Path) -> Mapping[str, object]:
    """收尾汇总：统计记录目录内容并写 summary.json，返回汇总。"""
    records_dir = Path(records_dir)
    summary: dict[str, object] = {"recordsDir": str(records_dir), "files": {}}
    files: dict[str, object] = {}
    for name in ("cluster.jsonl", "events.jsonl", "load.jsonl"):
        path = records_dir / name
        rows = list(iter_jsonl(path))  # 缺失文件返回空表
        info: dict[str, object] = {"records": len(rows)}
        if rows:
            stamps = [str(row.get("ts") or (row.get("window") or {}).get("end") or "")
                      for row in rows]
            stamps = [stamp for stamp in stamps if stamp]
            if stamps:
                info["first"] = min(stamps)
                info["last"] = max(stamps)
        if name == "cluster.jsonl":
            invalid = [row for row in rows
                       if row.get("kind") == "service"
                       and not (row.get("window") or {}).get("valid", False)]
            info["invalidWindows"] = len(invalid)
        if name == "events.jsonl":
            categories: dict[str, int] = {}
            for row in rows:
                category = str(row.get("category", "unknown"))
                categories[category] = categories.get(category, 0) + 1
            info["categories"] = categories
        files[name] = info
    summary["files"] = files
    write_json_atomic(records_dir / "summary.json", summary)
    return summary
