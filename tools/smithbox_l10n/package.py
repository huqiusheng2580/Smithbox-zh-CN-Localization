"""打包语言包：按资源策略筛选正式资源、剔除 mod 新增词条后生成 zip 与 SHA256。

一次打包产出两个包：

  * 通用语言包 ``Smithbox-<版本>-<语言>-Assets.zip``：只含 ``OFFICIAL_MULTILANG`` 资源；
  * 项目级翻译包 ``Smithbox-<版本>-<语言>-Project.zip``：只含项目级别名，
    包内为 ``.smithbox/Assets/Aliases/*.json``（Smithbox 从项目文件夹读取的真实路径），
    解压到项目根生效，不混入通用包。

打包规则：
  * 中文侧存在、英文侧不存在的条目 / 字段 / 选项 / 行 ID 一律剔除；
  * 行名称里英文为空、中文有值的槽位视为 mod 追加，清空；
  * 英文侧完全没有对应文件时（例如仅中文存在的界面文件）不做处理，整份保留；
  * 压缩完成后逐个检查 ZIP 条目，命中排除策略或不在对应清单内直接判定失败。

白名单与排除清单统一定义在 ``model.RESOURCE_POLICY``，避免只标记分类却仍被复制进包。
"""

import hashlib
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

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
    key = entry.get("Key")
    folder = entry.get("Folder")

    def same(item):
        if key is not None and item.get("Key") == key:
            return True
        return folder is not None and item.get("Folder") == folder

    items = [item for item in doc[collection] if not same(item)]
    items.append(entry)
    doc[collection] = items
    jsonio.save(target, doc, meta)
    return {"path": relative, "key": key, "folder": folder}


def _upsert_language_text(roots, staging_assets, folder, key, text):
    relative = "Localization/%s/System-Languages.json" % folder
    target, doc, meta = _registration_doc(roots, staging_assets, relative, "Entries")
    entries = [item for item in doc["Entries"] if item.get("Key") != key]
    entries.append({"Key": key, "Text": text})
    doc["Entries"] = entries
    jsonio.save(target, doc, meta)
    return {"path": relative, "key": key, "folder": folder}


def register_languages(roots, staging_assets):
    """保留现有注册，生成目标语言的界面、注解、行导入和 GPARAM 选项。"""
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
            roots, staging_assets, "GPARAM/Annotation Languages.json", "Languages", {
                "Name": language["name"],
                "Folder": language["folder"],
            }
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


def release_resources(roots):
    """返回 (允许进入 Release 的相对路径, 禁止进入 Release 的相对路径)。"""
    return model.release_paths(roots.language), model.excluded_paths()


def project_resources(roots):
    """返回项目级包内的相对路径（以项目根为基准）。"""
    return model.project_paths(roots.language)


def _copy_paths(roots, staging, relatives, on_progress=None, label="资源"):
    copied = []
    for relative in relatives:
        source = roots.assets / relative
        if source.is_file():
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(source), str(target))
            copied.append(relative)
        elif source.is_dir():
            shutil.copytree(str(source), str(staging / relative), dirs_exist_ok=True)
            copied.append(relative + "/")
        elif on_progress:
            on_progress("未找到%s，已跳过：%s" % (label, relative))
    return copied


def _copy_release_resources(roots, staging, on_progress=None):
    """按白名单复制正式资源，未列入白名单的目录不会被带入 staging。"""
    allowed, _ = release_resources(roots)
    return _copy_paths(roots, staging, allowed, on_progress, label="正式资源")


def _archive_violations(names, roots):
    """检查 zip 内每个文件是否都在白名单内，且没有命中排除策略。"""
    allowed, forbidden = release_resources(roots)
    allowed_prefixes = ["Assets/" + path.rstrip("/") for path in allowed]
    forbidden_prefixes = ["Assets/" + path.rstrip("/") for path in forbidden]
    violations = []
    for name in names:
        entry = name.replace("\\", "/")
        if not entry.startswith("Assets/"):
            violations.append({"path": entry, "reason": "不在 Assets/ 下"})
            continue
        if any(entry == prefix or entry.startswith(prefix + "/") for prefix in forbidden_prefixes):
            violations.append({"path": entry, "reason": "命中排除策略"})
            continue
        if not any(entry == prefix or entry.startswith(prefix + "/") for prefix in allowed_prefixes):
            violations.append({"path": entry, "reason": "不在白名单内"})
    return violations


def _project_violations(names, roots):
    """项目级包只允许出现 PROJECT_ONLY 清单内的文件。"""
    prefixes = [path.strip("/") for path in project_resources(roots)]
    violations = []
    for name in names:
        entry = name.replace("\\", "/").strip("/")
        if not any(entry == prefix or entry.startswith(prefix + "/") for prefix in prefixes):
            violations.append({"path": entry, "reason": "不在项目级清单内"})
    return violations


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


def build_project(roots, version=None, work_dir=None, on_progress=None):
    """单独打包项目级别名。

    Smithbox 的项目级覆盖放在 ``<项目>/.smithbox/Assets/Aliases/*.json``（不带 ``ER``
    子目录），因此包内结构是 ``.smithbox/Assets/Aliases``，解压到项目文件夹即可生效。
    """
    version = version or "dev"
    source_dir = roots.assets / "Aliases" / "ER"
    files = sorted(source_dir.glob("*.json")) if source_dir.exists() else []
    if not files:
        if on_progress:
            on_progress("没有项目级别名，跳过项目级翻译包")
        return None
    if work_dir is None:
        work_dir = roots.work / "package" / datetime.now().strftime("%Y%m%d-%H%M%S")
    staging = work_dir / "Project"
    if staging.exists():
        shutil.rmtree(str(staging))
    target_dir = staging / ".smithbox" / "Assets" / "Aliases"
    target_dir.mkdir(parents=True, exist_ok=True)

    if on_progress:
        on_progress("复制项目级别名 %d 个" % len(files))
    for path in files:
        shutil.copy2(str(path), str(target_dir / path.name))

    roots.dist.mkdir(parents=True, exist_ok=True)
    zip_path = roots.dist / ("Smithbox-%s-%s-Project.zip" % (version, roots.language["code"]))
    if zip_path.exists():
        zip_path.unlink()
    if on_progress:
        on_progress("压缩项目级翻译包")
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                archive.write(str(path), str(path.relative_to(staging)))

    with zipfile.ZipFile(str(zip_path)) as archive:
        names = archive.namelist()
    violations = _project_violations(names, roots)
    if violations:
        zip_path.unlink()
        raise RuntimeError("项目级翻译包校验失败：违规 %d 个；首个违规：%s" % (
            len(violations), violations[0]))

    return {
        "zip": str(zip_path),
        "name": zip_path.name,
        "sha256": _sha256(zip_path),
        "files": len(names),
        "size_mb": round(zip_path.stat().st_size / 1024.0 / 1024.0, 2),
        "entries": names,
        "root": "项目目录",
        "inner": ".smithbox/Assets/Aliases",
        "staging": str(staging),
        "policy": {"allowed": project_resources(roots), "verified": True},
    }


def build(roots, version=None, on_progress=None):
    version = version or "dev"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    work_dir = roots.work / "package" / stamp
    staging = work_dir / "Assets"
    if work_dir.exists():
        shutil.rmtree(str(work_dir))
    work_dir.mkdir(parents=True, exist_ok=True)

    if on_progress:
        on_progress("按资源策略复制正式资源")
    copied = _copy_release_resources(roots, staging, on_progress=on_progress)

    report = clean(roots, staging, on_progress=on_progress)
    jsonio.write_json(work_dir / "excluded.json", report)

    if on_progress:
        on_progress("生成 %s 语言注册项" % roots.language["label"])
    registrations = register_languages(roots, staging)

    allowed, excluded = release_resources(roots)
    jsonio.write_json(work_dir / "policy.json", {
        "allowed": allowed,
        "excluded": excluded,
        "project_allowed": project_resources(roots),
        "copied": copied,
    })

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

    with zipfile.ZipFile(str(zip_path)) as archive:
        names = archive.namelist()

    violations = _archive_violations(names, roots)
    missing = [
        item["path"] for item in registrations
        if "Assets/" + item["path"] not in names
    ]
    if violations or missing:
        zip_path.unlink()
        raise RuntimeError("语言包内容校验失败：违规 %d 个，缺失注册 %d 个；首个违规：%s" % (
            len(violations), len(missing),
            (violations or missing)[0],
        ))

    digest = _sha256(zip_path)
    project = build_project(roots, version=version, work_dir=work_dir, on_progress=on_progress)

    checksum_path = roots.dist / "SHA256SUMS.txt"
    lines = ["%s  %s\n" % (digest, zip_path.name)]
    if project:
        lines.append("%s  %s\n" % (project["sha256"], project["name"]))
    checksum_path.write_text("".join(lines), encoding="utf-8")

    file_count = len(names)

    return {
        "zip": str(zip_path),
        "sha256": digest,
        "checksum_file": str(checksum_path),
        "files": file_count,
        "size_mb": round(zip_path.stat().st_size / 1024.0 / 1024.0, 2),
        "project": project,
        "excluded": report,
        "registrations": registrations,
        "target_language": roots.language["id"],
        "staging": str(staging),
        "policy": {
            "allowed": allowed,
            "excluded": excluded,
            "copied": copied,
            "verified": True,
        },
    }


def deploy(roots, on_progress=None, project_root=None):
    """生成语言注册项并覆盖安装目录；项目级别名写入 <项目>/.smithbox/Assets/Aliases。

    ``Aliases`` 属于项目级覆盖，Smithbox 只从项目文件夹读取，因此不再写入安装目录；
    未配置 ``project_root`` 时跳过，并提示单独解压项目级翻译包。
    """
    registrations = register_languages(roots, roots.assets)
    alias_dir = roots.assets / "Aliases" / "ER"
    alias_files = sorted(alias_dir.glob("*.json")) if alias_dir.exists() else []
    copied = 0
    files = [path for path in sorted(roots.assets.rglob("*")) if path.is_file()]
    total = len(files)
    for source in files:
        relative = source.relative_to(roots.assets)
        if relative.parts and relative.parts[0] == "Aliases":
            continue
        target = roots.install_assets / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source), str(target))
        copied += 1
        if on_progress and copied % 100 == 0:
            on_progress("部署 %d/%d" % (copied, total), copied, total)

    project = None
    if project_root and alias_files:
        target_dir = Path(project_root) / ".smithbox" / "Assets" / "Aliases"
        target_dir.mkdir(parents=True, exist_ok=True)
        for path in alias_files:
            shutil.copy2(str(path), str(target_dir / path.name))
        project = {"target": str(target_dir), "files": len(alias_files)}

    return {"copied": copied, "total": total, "target": str(roots.install_assets),
            "project": project, "alias_files": len(alias_files),
            "registrations": registrations}
