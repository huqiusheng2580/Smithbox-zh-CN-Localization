"""把译文写回 Assets/，写入前自动备份。"""

from collections import OrderedDict
from datetime import datetime

from openpyxl import load_workbook

from . import jsonio, model

DEFAULT_META = {"eol": "\r\n", "trailing": True, "bom": False}


def _backup_dir(roots, category, stamp):
    target = roots.backup_root / stamp / category
    target.mkdir(parents=True, exist_ok=True)
    return target


def apply_records(roots, category, records, stamp=None, on_progress=None):
    """records 形如 {"file": 文件名, "key": 槽位键, "target": 中文}。"""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    grouped = OrderedDict()
    for record in records:
        target = (record.get("target") or "").strip()
        if not target:
            continue
        grouped.setdefault(record["file"], OrderedDict())[record["key"]] = target

    summary = {"files": 0, "written": 0, "failed": [], "skipped_files": [], "stamp": stamp}
    backup = _backup_dir(roots, category, stamp)
    total = len(grouped)
    for index, (name, items) in enumerate(grouped.items(), 1):
        if on_progress:
            on_progress("写入 %s (%d/%d)" % (name, index, total), index, total)
        zh_path = roots.target_dir(category) / name
        en_path = roots.en_dir(category) / name
        zh_doc, meta = (None, None)
        if zh_path.exists():
            try:
                zh_doc, meta = jsonio.load(zh_path)
            except (ValueError, OSError):
                summary["skipped_files"].append({"file": name, "reason": "中文文件无法解析"})
                continue
        en_doc = None
        if en_path.exists():
            try:
                en_doc, _ = jsonio.load(en_path)
            except (ValueError, OSError):
                en_doc = None
        if zh_doc is None:
            if en_doc is None:
                summary["skipped_files"].append({"file": name, "reason": "中英文文件都不存在"})
                continue
            zh_doc = model.skeleton(category, en_doc)
            meta = dict(DEFAULT_META)

        model.normalize(category, zh_doc, en_doc, roots.language["enum_name"])
        written = 0
        for key, target in items.items():
            if model.set_text(category, zh_doc, key, target, roots.language["enum_name"]):
                written += 1
            else:
                summary["failed"].append({"file": name, "key": key, "reason": "结构定位失败"})
        if not written:
            continue
        jsonio.save(zh_path, zh_doc, meta, backup_dir=backup)
        summary["files"] += 1
        summary["written"] += written
    return summary


def apply_source_map(roots, category, mapping, only_missing=True, stamp=None, on_progress=None):
    """按英文原文批量套用译文（用于官方对照表、历史译文复用）。"""
    from . import scan

    records = []
    for name, zh_path, en_path, units, _ in scan.iter_units(roots, category):
        for unit in units:
            source = (unit["en"] or "").strip()
            if not source:
                continue
            if only_missing and not model.needs_translation(unit):
                continue
            target = mapping.get(source)
            if not target:
                continue
            records.append({"file": name, "key": unit["key"], "target": target})
    return apply_records(roots, category, records, stamp=stamp, on_progress=on_progress)


def read_workbook(path, target_label="中文"):
    """读取导出工作簿，返回 (records, issues)。

    优先使用「文件 + 键」精确定位；缺少键时退回按英文原文匹配。
    """
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    rows = sheet.iter_rows(values_only=True)
    try:
        header = [str(cell or "").strip() for cell in next(rows)]
    except StopIteration:
        return [], ["工作簿为空"]
    try:
        file_index = header.index("文件")
        key_index = header.index("键")
        target_headers = list(dict.fromkeys((target_label, "译文", "中文")))
        zh_index = next(header.index(name) for name in target_headers if name in header)
    except (ValueError, StopIteration):
        return [], ["表头需要包含「文件」「键」「译文」列（兼容旧的「中文」列）"]
    en_index = header.index("英文") if "英文" in header else None

    records = []
    issues = []
    for row_index, row in enumerate(rows, 2):
        target = row[zh_index] if zh_index < len(row) else None
        target = (str(target) if target is not None else "").strip()
        if not target:
            continue
        name = row[file_index] if file_index < len(row) else None
        key = row[key_index] if key_index < len(row) else None
        if not name or not key:
            issues.append("第 %d 行缺少文件或键" % row_index)
            continue
        record = {"file": str(name), "key": str(key), "target": target}
        if en_index is not None and en_index < len(row) and row[en_index]:
            record["source"] = str(row[en_index])
        records.append(record)
    workbook.close()
    return records, issues
