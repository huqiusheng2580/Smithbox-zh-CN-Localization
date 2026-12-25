"""项目级源别名工作流。

别名文件（``Assets/Aliases/ER/*.json``）没有官方多语言节点，只能通过覆盖
项目工作区里的英文 ``Name``/``Description`` 来汉化。因此：

  * 所有结果只写入本仓库的 ``Assets/Aliases/ER``，属于 ``PROJECT_ONLY / NO_RELEASE``；
  * 打包白名单不会复制 ``Aliases``，部署到安装目录时才会用于本机覆盖；
  * ``ID``、``Tags``、模型路径和技术标识符不翻译；
  * Dummy、placeholder、test 一类占位名称直接进入不译清单。
"""

import copy
import re
from collections import OrderedDict
from datetime import datetime

from openpyxl import Workbook, load_workbook

from . import jsonio, llm, model
from . import translate as translate_mod

FILES = ("Characters", "MapNames", "EventFlags", "Parts")
FIELDS = ("Name", "Description")
NO_TRANSLATE = re.compile(r"\b(dummy|placeholder|test|blank)\b", re.IGNORECASE)
FILE_NO_TRANSLATE = {
    "Parts": re.compile(r"\b(?:unused|blank)\b", re.IGNORECASE),
}

TEXT_FIXES = (
    ("玛莱妮亚", "玛莲妮亚"),
    ("马莲妮亚", "玛莲妮亚"),
    ("玛莲尼娅", "玛莲妮亚"),
    ("手指少女", "指头女巫"),
    ("蓝色银色邮件装甲", "蓝银铠甲"),
    ("拉雅卢卡里安", "雷亚卢卡利亚"),
    ("诺克斯蒙克", "诺克斯修士"),
    ("官方服装", "官员服装"),
    ("（雌性）", "（女性）"),
    ("监狱洞穴", "监牢洞窟"),
    ("第三教会", "第三教堂"),
    ("盖尔堡", "盖尔要塞"),
    ("利姆格拉夫", "宁姆格福"),
    ("灵格雷夫", "宁姆格福"),
    ("林格雷夫", "宁姆格福"),
    ("灵墓", "宁姆格福"),
    ("凯利德", "盖利德"),
    ("西奥弗拉", "希芙拉"),
    ("西索弗拉", "希芙拉"),
    ("艾因塞尔河", "安瑟尔河"),
    ("腐朽之湖", "腐败湖"),
    ("航点", "路点"),
    ("拉达恩", "拉塔恩"),
    ("拉丹", "拉塔恩"),
    ("埃德树", "黄金树"),
    ("玛丽卡", "玛莉卡"),
    ("法鲁姆阿祖拉", "法姆·亚兹拉"),
    ("亚露卡里亚", "雷亚卢卡利亚"),
    ("拉雅卢卡里亚", "雷亚卢卡利亚"),
    ("暗影要塞", "幽影城"),
    ("风暴之盾城堡", "史东薇尔城"),
    ("预感教堂", "候王礼拜堂"),
    ("莱恩德尔", "罗德尔"),
    ("圆桌会议", "圆桌厅堂"),
    ("深根深渊", "深根底层"),
    ("召唤水村", "唤水村"),
    ("流星冲击村", "唤水村"),
    ("迷雾森林", "雾林"),
    ("迷雾林", "雾林"),
    ("哈特堡", "海德要塞"),
    ("路点废墟", "路点遗迹"),
    ("路标遗址", "路点遗迹"),
    ("湖泊的莉乌尼亚", "湖之利耶尼亚"),
    ("莉乌尼亚", "利耶尼亚"),
    ("阿尔图高原", "亚坛高原"),
    ("艾尔德树", "黄金树"),
    ("树哨兵", "大树守卫"),
    ("洞穴", "洞窟"),
    ("教会", "教堂"),
    ("外世界", "主世界"),
    ("现实世界", "主世界"),
    ("上层世界", "主世界"),
)

LOCATION_NAMES = {
    "Stormveil Castle": "史东薇尔城",
    "Chapel of Anticipation": "候王礼拜堂",
    "Leyndell, Royal Capital": "王城罗德尔",
    "Leyndell, Ashen Capital": "灰城罗德尔",
    "Roundtable Hold": "圆桌厅堂",
    "Ainsel River": "安瑟尔河",
    "Lake of Rot": "腐败湖",
    "Siofra River": "希芙拉河",
    "Nokron": "诺克隆恩",
    "Nokstella": "诺克史黛拉",
    "Deeproot Depths": "深根底层",
    "Mohgwyn Palace": "蒙格温王朝",
    "Crumbling Farum Azula": "崩毁的法姆·亚兹拉",
    "Academy of Raya Lucaria": "魔法学院雷亚卢卡利亚",
    "Miquella's Haligtree": "米凯拉的圣树",
    "Volcano Manor": "火山官邸",
    "Shadow Keep": "幽影城",
    "Belurat, Tower Settlement": "“塔之镇”贝瑞特",
    "Enir-Ilim": "艾尼尔·伊利姆",
    "Specimen Storehouse": "物种保藏库",
    "Midra's Manse": "米德拉的府邸",
    "Divine Tower of Limgrave": "宁姆格福神授塔",
    "Divine Tower of Liurnia": "利耶尼亚神授塔",
    "Divine Tower of West Altus": "西亚坛神授塔",
    "Divine Tower of Caelid": "盖利德神授塔",
    "Divine Tower of East Altus": "东亚坛神授塔",
    "Stone Platform": "石舞台",
    "Altus Plateau": "亚坛高原",
    "Mountaintops of the Giants": "巨人山顶",
    "Consecrated Snowfield": "化圣雪原",
    "Forbidden Lands": "禁域",
    "Weeping Peninsula": "啜泣半岛",
    "Limgrave": "宁姆格福",
    "Liurnia of the Lakes": "湖之利耶尼亚",
    "Caelid": "盖利德",
    "Mount Gelmir": "格密尔火山",
    "Scadu Altus": "幽影亚坛",
    "Gravesite Plain": "墓地平原",
    "Cerulean Coast": "青蓝海岸",
    "Charo's Hidden Grave": "卡罗隐藏墓地",
    "Abyssal Woods": "谷底森林",
    "Rauh Ruins": "劳弗古遗迹",
    "Jagged Peak": "尖刺山",
}


def normalize_text(text):
    for wrong, right in tuple(llm.TERM_FIXES) + TEXT_FIXES:
        text = text.replace(wrong, right)
    text = re.sub(r"诺克隆(?!恩)", "诺克隆恩", text)
    return text


def normalize_pair(source, target):
    """按英文原文修正 Erdtree / Haligtree / Scadu Altus 等易混专名。"""
    text = normalize_text(target)
    source = source or ""
    if source.strip() == "Torrent":
        return "托雷特"
    if "Scadutree" not in source:
        if "Scaduview" in source:
            text = text.replace("幽影树", "望影露台")
        if "Erdtree" in source:
            text = text.replace("幽影树", "黄金树")
        if "Haligtree" in source:
            text = text.replace("幽影树", "圣树")
    if "Scadu Altus" in source:
        text = text.replace("幽影树阿尔图斯", "幽影亚坛").replace("幽影树", "幽影亚坛")
    return text

STATUS_LABELS = {
    "done": "已翻译",
    "missing": "待翻译",
    "extra": "英文侧不存在",
    "skip": "不译项",
    "empty": "空值",
}
HEADER = ("文件", "键", "英文", "译文", "状态")
COLUMN_WIDTHS = (20, 30, 70, 70, 14)


def alias_dir(roots):
    return roots.assets / "Aliases" / "ER"


def source_dir(roots):
    return roots.install_assets / "Aliases" / "ER"


def file_names(names=None):
    if not names:
        return list(FILES)
    selected = [name for name in FILES if name in names]
    return selected or list(FILES)


def _items(path):
    if not path.exists():
        return None
    try:
        return jsonio.load(path)[0]
    except (ValueError, OSError):
        return None


def _slots(items):
    slots = OrderedDict()
    for item in items or []:
        ident = item.get("ID")
        if ident is None:
            continue
        for field in FIELDS:
            if field in item:
                slots["i:%s:%s" % (ident, field)] = {
                    "id": str(ident),
                    "field": field,
                    "text": item.get(field) or "",
                }
    return slots


def collect(roots, name):
    """返回 (英文条目, 中文条目, 槽位列表)。"""
    en_items = _items(source_dir(roots) / (name + ".json")) or []
    zh_items = _items(alias_dir(roots) / (name + ".json")) or []
    en_slots = _slots(en_items)
    zh_slots = _slots(zh_items)
    units = []
    for key, slot in en_slots.items():
        mine = zh_slots.get(key)
        units.append({
            "key": key,
            "id": slot["id"],
            "field": slot["field"],
            "en": slot["text"],
            "zh": mine["text"] if mine else "",
        })
    for key, slot in zh_slots.items():
        if key in en_slots:
            continue
        units.append({
            "key": key,
            "id": slot["id"],
            "field": slot["field"],
            "en": "",
            "zh": slot["text"],
            "extra": True,
        })
    pattern = FILE_NO_TRANSLATE.get(name)
    if pattern:
        for unit in units:
            if not unit.get("extra") and pattern.search(unit["en"] or ""):
                unit["skip"] = True
    return en_items, zh_items, units


def unit_status(unit):
    if unit.get("extra"):
        return "extra"
    if unit.get("skip"):
        return "skip"
    source = (unit["en"] or "").strip()
    target = (unit["zh"] or "").strip()
    if not source:
        return "empty"
    if target and target != source:
        return "done"
    if NO_TRANSLATE.search(source):
        return "skip"
    if model.IDENTIFIER.match(source):
        return "skip"
    if not model.LATIN.search(source) and not model.CJK.search(source):
        return "skip"
    return "missing"


def needs_translation(unit):
    return unit_status(unit) == "missing"


def summarize(roots, names=None):
    report = {"files": {}, "total": 0, "done": 0, "missing": 0, "extra": 0, "skip": 0}
    for name in file_names(names):
        stats = {"total": 0, "done": 0, "missing": 0, "extra": 0, "skip": 0}
        for unit in collect(roots, name)[2]:
            status = unit_status(unit)
            if status == "empty":
                continue
            stats[status] += 1
            if status != "extra":
                stats["total"] += 1
        stats["coverage"] = round(100.0 * stats["done"] / stats["total"], 2) if stats["total"] else 0.0
        report["files"][name] = stats
        for field in ("total", "done", "missing", "extra", "skip"):
            report[field] += stats[field]
    report["coverage"] = round(100.0 * report["done"] / report["total"], 2) if report["total"] else 0.0
    return report


# ---------------------------------------------------------------- 导出
def _write_sheet(workbook, title, rows):
    sheet = workbook.create_sheet(title=title[:31])
    for index, width in enumerate(COLUMN_WIDTHS, 1):
        sheet.column_dimensions[chr(64 + index)].width = width
    sheet.append(list(HEADER))
    sheet.freeze_panes = "A2"
    for row in rows:
        sheet.append([row["file"], row["key"], row["en"], row["zh"],
                      STATUS_LABELS.get(row["status"], row["status"])])
    if rows:
        sheet.auto_filter.ref = "A1:E%d" % (len(rows) + 1)


def export(roots, names=None, only_missing=False, stamp=None):
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    roots.exports.mkdir(parents=True, exist_ok=True)
    workbook = Workbook(write_only=True)
    counts = {}
    for name in file_names(names):
        rows = []
        for unit in collect(roots, name)[2]:
            status = unit_status(unit)
            if status == "empty" or (only_missing and status != "missing"):
                continue
            rows.append({"file": name, "key": unit["key"], "en": unit["en"],
                         "zh": unit["zh"], "status": status})
        _write_sheet(workbook, name, rows)
        counts[name] = {"total": len(rows)}
    suffix = "待译" if only_missing else "全量"
    path = roots.exports / ("Aliases_ER_%s_%s.xlsx" % (suffix, stamp))
    workbook.save(str(path))
    return {"xlsx": str(path), "counts": counts}


# ---------------------------------------------------------------- 写入
def _merge_items(en_items, zh_items):
    """以英文结构为骨架，保留已有译文与 Tags，丢弃英文侧不存在的 mod 条目。"""
    merged = copy.deepcopy(en_items)
    existing = {str(item.get("ID")): item for item in zh_items or []}
    for item in merged:
        old = existing.get(str(item.get("ID")))
        if not old:
            continue
        for field in FIELDS:
            if field in item and (old.get(field) or "").strip():
                item[field] = old[field]
        if old.get("Tags"):
            item["Tags"] = old["Tags"]
    return merged


def apply_records(roots, name, records, stamp=None):
    """把 {key, target} 写回项目别名；写入前备份。"""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    en_items = _items(source_dir(roots) / (name + ".json")) or []
    zh_items = _items(alias_dir(roots) / (name + ".json"))
    merged = _merge_items(en_items, zh_items)
    by_id = {str(item.get("ID")): item for item in merged}
    written = 0
    failed = []
    for record in records:
        target = (record.get("target") or "").strip()
        if not target:
            continue
        parts = record["key"].split(":", 2)
        if len(parts) != 3:
            failed.append({"key": record["key"], "reason": "槽位键格式错误"})
            continue
        _, ident, field = parts
        item = by_id.get(ident)
        if item is None or field not in item:
            failed.append({"key": record["key"], "reason": "结构定位失败"})
            continue
        item[field] = normalize_text(target)
        written += 1
    if not written:
        return {"files": 0, "written": 0, "failed": failed, "path": None}
    path = alias_dir(roots) / (name + ".json")
    meta = {"eol": "\r\n", "trailing": False, "bom": False}
    if not path.exists():
        try:
            meta = jsonio.load(source_dir(roots) / (name + ".json"))[1]
        except (ValueError, OSError):
            pass
    jsonio.save(path, merged, meta, backup_dir=roots.backup_root / stamp / "aliases")
    return {"files": 1, "written": written, "failed": failed, "path": str(path)}


def apply_source_map(roots, name, mapping, only_missing=True, stamp=None):
    records = []
    for unit in collect(roots, name)[2]:
        source = (unit["en"] or "").strip()
        if not source:
            continue
        if only_missing and not needs_translation(unit):
            continue
        target = mapping.get(source)
        if target:
            records.append({"key": unit["key"], "target": normalize_pair(source, target)})
    return apply_records(roots, name, records, stamp=stamp)


def apply_workbook(roots, path, stamp=None, on_progress=None):
    workbook = load_workbook(path, read_only=True, data_only=True)
    results = []
    for sheet_name in workbook.sheetnames:
        name = sheet_name if sheet_name in FILES else None
        if name is None:
            continue
        rows = workbook[sheet_name].iter_rows(values_only=True)
        try:
            header = [str(cell or "").strip() for cell in next(rows)]
        except StopIteration:
            continue
        if "键" not in header or "译文" not in header:
            continue
        key_index = header.index("键")
        target_index = header.index("译文")
        records = []
        for row in rows:
            target = row[target_index] if target_index < len(row) else None
            key = row[key_index] if key_index < len(row) else None
            if key and target:
                records.append({"key": str(key), "target": str(target).strip()})
        if on_progress:
            on_progress("写入别名 %s（%d 条）" % (name, len(records)))
        results.append(apply_records(roots, name, records, stamp=stamp))
    workbook.close()
    return results


# ---------------------------------------------------------------- 翻译
def _plan(roots, name, memory, official, on_progress=None):
    mapping = OrderedDict()
    todo = OrderedDict()
    local = memory.get("alias:" + name) or {}
    for unit in collect(roots, name)[2]:
        if not needs_translation(unit):
            continue
        source = (unit["en"] or "").strip()
        if not source:
            continue
        cached = local.get(source) or mapping.get(source)
        if cached and translate_mod.usable(source, cached, "alias"):
            mapping[source] = cached
            continue
        fallback = official.get(source)
        if fallback and translate_mod.usable(source, fallback, "alias"):
            mapping[source] = fallback
            continue
        todo[source] = todo.get(source, 0) + 1
    return mapping, todo


def translate(roots, names, cfg, limit=None, on_progress=None, should_stop=None):
    client = llm.Client(
        cfg["base_url"], cfg["model"], timeout=int(cfg["timeout"]),
        max_output_tokens=int(cfg["max_output_tokens"]), chunk_chars=int(cfg["chunk_chars"]),
        language=roots.language,
    )
    memory = translate_mod.load_tm(roots)
    official = translate_mod.official_map(roots)
    results = []

    for name in file_names(names):
        category = "alias:" + name
        mapping, todo = _plan(roots, name, memory["categories"], official)
        items = list(todo.items())
        if limit:
            items = items[:limit]
        if on_progress:
            on_progress("%s：待译 %d 条唯一文本（复用 %d 条）" % (name, len(items), len(mapping)))
        translated = 0
        skipped = []
        for index, (source, occurrences) in enumerate(items, 1):
            if should_stop and should_stop():
                break
            if on_progress:
                on_progress("翻译 %s %d/%d" % (name, index, len(items)), index, len(items))
            try:
                target, _, _ = client.translate(source, category)
            except llm.FatalError:
                raise
            except Exception as exc:
                skipped.append({"source": source, "reason": str(exc)})
                continue
            mapping[source] = target
            memory["categories"].setdefault(category, {})[source] = target
            translated += 1
            if translated % int(cfg.get("shard_size", 50)) == 0:
                translate_mod.save_tm(roots, memory)
        translate_mod.save_tm(roots, memory)
        applied = apply_source_map(roots, name, mapping, only_missing=True) if mapping else None
        results.append({
            "file": name,
            "planned": len(items),
            "translated": translated,
            "reused": len(mapping) - translated,
            "skipped": skipped[:20],
            "skipped_total": len(skipped),
            "applied": applied,
        })
    return results
