"""打包语言包：剔除 mod 新增词条后生成 zip 与 SHA256。

清洗规则（写死在 model.filter_extra 里，可复用于任何版本）：
  * 中文侧存在、英文侧不存在的条目 / 字段 / 选项 / 行 ID 一律剔除；
  * 行名称里英文为空、中文有值的槽位视为 mod 追加，清空；
  * 英文侧完全没有对应文件时（例如仅中文存在的界面文件）不做处理，整份保留。
"""

import hashlib
import shutil
import zipfile
from datetime import datetime

from . import jsonio, model, scan


def _sha256(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _registration_doc(roots, staging_assets, relative, collection):
    target = staging_assets / relative
    candidates = (target, roots.install_assets / relative)
    doc = None
    meta = None
    for path in candidates:
        if not path.exists():
            continue
        try:
            doc, meta = jsonio.load(path)
            break
        except (ValueError, OSError):
            continue
    if not isinstance(doc, dict):
        doc = {}
        meta = {"eol": "\n", "trailing": True, "bom": False}
    if not isinstance(doc.get(collection), list):
        doc[collection] = []
    return target, doc, meta


def _upsert_registration(roots, staging_assets, relative, collection, entry):
    target, doc, meta = _registration_doc(roots, staging_assets, relative, collection)
    items = [
        item for item in doc[collection]
        if item.get("Key") != entry["Key"] and item.get("Folder") != entry.get("Folder")
    ]
    items.append(entry)
    doc[collection] = items
    jsonio.save(target, doc, meta)
    return {"path": relative, "key": entry["Key"], "folder": entry.get("Folder")}


def _upsert_language_text(roots, staging_assets, folder, key, text):
    relative = "Localization/%s/System-Languages.json" % folder
    target, doc, meta = _registration_doc(roots, staging_assets, relative, "Entries")
    entries = [item for item in doc["Entries"] if item.get("Key") != key]
    entries.append({"Key": key, "Text": text})
    doc["Entries"] = entries
    jsonio.save(target, doc, meta)
    return {"path": relative, "key": key, "folder": folder}


def register_languages(roots, staging_assets):
    """保留现有注册，生成目标语言的界面、注解和行导入选项。"""
    language = roots.language
    param_entry = {
        "Key": language["param_key"],
        "Name": language["name"],
        "Folder": language["folder"],
    }
    generated = [
        _upsert_registration(
            roots, staging_assets, "PARAM/Annotation Languages.json", "Languages", dict(param_entry)
        ),
        _upsert_registration(
            roots, staging_assets, "PARAM/ER/Row Import Languages.json", "Options", dict(param_entry)
        ),
        _upsert_registration(
            roots, staging_assets, "Localization/Languages.json", "Languages", {
                "Key": language["system_key"],
                "Name": language["name"],
                "Folder": language["folder"],
                "UICulture": language["culture"],
            }
        ),
        _upsert_language_text(
            roots, staging_assets, "English", language["system_key"], language["name"]
        ),
    ]
    if language["folder"] != "English":
        generated.append(_upsert_language_text(
            roots, staging_assets, language["folder"], language["system_key"], language["native_name"]
        ))
    return generated


def clean(roots, staging_assets, on_progress=None):
    """就地清洗 staging 里的中文资源，返回剔除报告。"""
    report = {"categories": {}, "total_removed": 0, "files_touched": 0}
    for category in model.CATEGORY_ORDER:
        if on_progress:
            on_progress("清洗 %s" % model.CATEGORY_META[category]["label"])
        stats = {"removed": 0, "files": 0, "samples": []}
        for name, zh_path, en_path in scan.iter_files(roots, category):
            if zh_path is None:
                continue
            en_doc = None
            if en_path is not None and en_path.exists():
                try:
                    en_doc, _ = jsonio.load(en_path)
                except (ValueError, OSError):
                    en_doc = None
            if en_doc is None:
                continue
            target = staging_assets / zh_path.relative_to(roots.assets)
            if not target.exists():
                continue
            try:
                doc, meta = jsonio.load(target)
            except (ValueError, OSError):
                continue
            removed = model.filter_extra(category, doc, en_doc)
            if removed:
                jsonio.save(target, doc, meta)
                stats["removed"] += removed
                stats["files"] += 1
                if len(stats["samples"]) < 20:
                    stats["samples"].append({"file": name, "removed": removed})
        report["categories"][category] = stats
        report["total_removed"] += stats["removed"]
        report["files_touched"] += stats["files"]
    return report


def build(roots, version=None, on_progress=None):
    version = version or "dev"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    work_dir = roots.work / "package" / stamp
    staging = work_dir / "Assets"
    if work_dir.exists():
        shutil.rmtree(str(work_dir))
    work_dir.mkdir(parents=True, exist_ok=True)

    if on_progress:
        on_progress("复制 Assets 到临时目录")
    shutil.copytree(str(roots.assets), str(staging))

    report = clean(roots, staging, on_progress=on_progress)
    jsonio.write_json(work_dir / "excluded.json", report)

    if on_progress:
        on_progress("生成 %s 语言注册项" % roots.language["label"])
    registrations = register_languages(roots, staging)

    if on_progress:
        on_progress("压缩语言包")
    roots.dist.mkdir(parents=True, exist_ok=True)
    zip_path = roots.dist / ("Smithbox-%s-%s-Assets.zip" % (version, roots.language["code"]))
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                archive.write(str(path), str(path.relative_to(staging.parent)))

    digest = _sha256(zip_path)
    checksum_path = roots.dist / "SHA256SUMS.txt"
    checksum_path.write_text("%s  %s\n" % (digest, zip_path.name), encoding="utf-8")

    with zipfile.ZipFile(str(zip_path)) as archive:
        file_count = len(archive.namelist())

    return {
        "zip": str(zip_path),
        "sha256": digest,
        "checksum_file": str(checksum_path),
        "files": file_count,
        "size_mb": round(zip_path.stat().st_size / 1024.0 / 1024.0, 2),
        "excluded": report,
        "registrations": registrations,
        "target_language": roots.language["id"],
        "staging": str(staging),
    }


def deploy(roots, on_progress=None):
    """生成语言注册项，再把工作副本覆盖到安装目录。"""
    registrations = register_languages(roots, roots.assets)
    copied = 0
    total = sum(1 for path in roots.assets.rglob("*") if path.is_file())
    for index, source in enumerate(sorted(roots.assets.rglob("*")), 1):
        if not source.is_file():
            continue
        target = roots.install_assets / source.relative_to(roots.assets)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source), str(target))
        copied += 1
        if on_progress and copied % 100 == 0:
            on_progress("部署 %d/%d" % (copied, total), copied, total)
    return {"copied": copied, "total": total, "target": str(roots.install_assets),
            "registrations": registrations}
