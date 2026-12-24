"""英文侧基线快照与版本差异比对。

基线只记录英文原文的指纹，因此：
  * Smithbox 升级后重新扫描安装目录即可知道哪些原文是新增 / 改动 / 删除；
  * 基线不依赖中文译文，改了译文不会误报为源文变化。
"""

from datetime import datetime

from . import jsonio, model, scan

SAMPLE_LIMIT = 12


def _en_index(roots, category):
    for name, _zh_path, en_path in scan.iter_files(roots, category):
        if en_path is None or not en_path.exists():
            continue
        try:
            doc, _ = jsonio.load(en_path)
        except (ValueError, OSError):
            continue
        slots = model.en_slots(category, doc)
        yield name, {
            key: model.en_hash(slot["text"])
            for key, slot in slots.items()
            if (slot["text"] or "").strip()
        }


def build(roots, on_progress=None):
    snapshot = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "install": str(roots.install),
        "categories": {},
    }
    for category in model.CATEGORY_ORDER:
        if on_progress:
            on_progress("记录 %s" % model.CATEGORY_META[category]["label"])
        files = {}
        for name, hashes in _en_index(roots, category):
            files[name] = hashes
        snapshot["categories"][category] = {"files": files}
    return snapshot


def save(roots, snapshot):
    jsonio.write_json(roots.baseline_path, snapshot)
    return roots.baseline_path


def load(roots):
    return jsonio.read_json(roots.baseline_path)


def diff(old, new):
    """返回新旧基线的差异报告。"""
    report = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "old_generated": (old or {}).get("generated"),
        "new_generated": (new or {}).get("generated"),
        "categories": {},
        "summary": {"new": 0, "changed": 0, "removed": 0, "new_files": 0, "removed_files": 0},
    }
    old_categories = (old or {}).get("categories") or {}
    for category in model.CATEGORY_ORDER:
        old_files = (old_categories.get(category) or {}).get("files") or {}
        new_files = ((new or {}).get("categories") or {}).get(category, {}).get("files") or {}
        entry = {"new_files": [], "removed_files": [], "files": {}, "counts": {"new": 0, "changed": 0, "removed": 0}}
        for name in new_files:
            current = new_files[name]
            if name not in old_files:
                entry["new_files"].append({"name": name, "units": len(current)})
                entry["counts"]["new"] += len(current)
                report["summary"]["new_files"] += 1
                continue
            previous = old_files[name]
            added = [key for key in current if key not in previous]
            changed = [key for key in current if key in previous and current[key] != previous[key]]
            removed = [key for key in previous if key not in current]
            if not (added or changed or removed):
                continue
            entry["files"][name] = {
                "new": len(added),
                "changed": len(changed),
                "removed": len(removed),
                "sample_new": added[:SAMPLE_LIMIT],
                "sample_changed": changed[:SAMPLE_LIMIT],
                "sample_removed": removed[:SAMPLE_LIMIT],
            }
            entry["counts"]["new"] += len(added)
            entry["counts"]["changed"] += len(changed)
            entry["counts"]["removed"] += len(removed)
        for name in old_files:
            if name not in new_files:
                entry["removed_files"].append({"name": name, "units": len(old_files[name])})
                entry["counts"]["removed"] += len(old_files[name])
                report["summary"]["removed_files"] += 1
        report["categories"][category] = entry
        for field in ("new", "changed", "removed"):
            report["summary"][field] += entry["counts"][field]
    return report


def save_report(roots, report):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = roots.work / "changes" / stamp
    jsonio.write_json(target / "changes.json", report)
    return target
