"""扫描各类资源，产出覆盖率统计与待译槽位。

一律按文件流式处理，避免一次性把所有 JSON 留在内存里。
"""

from pathlib import Path

from . import jsonio, model


def iter_files(roots, category):
    """产出 (文件名, 中文路径或 None, 英文路径或 None)。

    以中文侧文件为主；英文侧新增、中文侧还没有的文件也会列出（中文路径按目标位置给出）。
    """
    target_dir = roots.target_dir(category)
    en_dir = roots.en_dir(category)
    metadata = model.CATEGORY_META[category]

    if metadata["bilingual"]:
        names = set()
        for directory in (target_dir, en_dir):
            if directory.is_dir():
                names.update(p.name for p in directory.glob("*.json"))
        for name in sorted(names):
            yield name, target_dir / name, en_dir / name
        return

    zh_names = {p.name for p in target_dir.glob("*.json")} if target_dir.is_dir() else set()
    en_names = {p.name for p in en_dir.glob("*.json")} if en_dir.is_dir() else set()
    for name in sorted(zh_names | en_names):
        zh_path = (target_dir / name) if name in zh_names else None
        en_path = (en_dir / name) if name in en_names else None
        yield name, zh_path, en_path


def _load(path):
    if path is None or not Path(path).exists():
        return None, None
    try:
        return jsonio.load(path)
    except (ValueError, OSError):
        return None, None


def iter_units(roots, category):
    """产出 (文件名, 中文路径, 英文路径, 单位列表, 中文文档是否缺失)。"""
    for name, zh_path, en_path in iter_files(roots, category):
        zh_doc, _ = _load(zh_path)
        en_doc, _ = _load(en_path)
        zh_absent = zh_doc is None
        if zh_doc is None and en_doc is None:
            continue
        if zh_doc is None:
            zh_doc = model.skeleton(category, en_doc)
        units = model.collect(category, zh_doc, en_doc, roots.language["enum_name"])
        yield name, zh_path, en_path, units, zh_absent


def empty_stats():
    return {
        "files": 0,
        "total": 0,
        "done": 0,
        "missing": 0,
        "extra": 0,
        "orphan": 0,
        "skip": 0,
        "empty": 0,
        "new_files": 0,
        "missing_files": 0,
    }


def summarize(roots, category):
    stats = empty_stats()
    per_file = []
    for name, zh_path, en_path, units, zh_absent in iter_units(roots, category):
        stats["files"] += 1
        file_done = 0
        file_missing = 0
        for unit in units:
            status = model.unit_status(unit)
            if status == "empty":
                stats["empty"] += 1
                continue
            if status == "orphan":
                stats["orphan"] += 1
                continue
            if status == "skip":
                stats["skip"] += 1
                continue
            stats["total"] += 1
            if status == "done":
                stats["done"] += 1
                file_done += 1
            elif status == "extra":
                stats["extra"] += 1
            else:
                stats["missing"] += 1
                file_missing += 1
        if zh_absent:
            stats["missing_files"] += 1
        per_file.append({
            "name": name,
            "total": file_done + file_missing,
            "done": file_done,
            "missing": file_missing,
            "new_file": zh_absent,
        })
    stats["per_file"] = per_file
    if stats["total"]:
        stats["coverage"] = round(100.0 * stats["done"] / stats["total"], 2)
    else:
        stats["coverage"] = 0.0
    return stats


def summarize_all(roots, on_progress=None):
    result = {}
    for category in model.CATEGORY_ORDER:
        if on_progress:
            on_progress("扫描 %s" % model.CATEGORY_META[category]["label"], category)
        result[category] = summarize(roots, category)
    return result


def pending_units(roots, category, limit=None):
    """返回需要翻译的槽位：(文件名, 槽位键, 英文原文)。"""
    pending = []
    for name, zh_path, en_path, units, _ in iter_units(roots, category):
        for unit in units:
            if not model.needs_translation(unit):
                continue
            pending.append((name, unit["key"], unit["en"]))
            if limit and len(pending) >= limit:
                return pending
    return pending
