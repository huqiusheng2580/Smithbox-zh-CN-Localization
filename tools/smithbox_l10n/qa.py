"""随机抽查与人工校验：抽样、自动审计、XLSX 导出与回填。

流程与人工习惯一致：

  1. 从九类资源与四类别名里按轮次随机抽样，各轮之间不重复；
  2. 同时跑一遍全量启发式审计，标记占位符、换行、错词、疑似自创英文等问题；
  3. 导出 XLSX：在「人工结论」里选“待复核 / 通过 / 需修改”，把修正写进「建议译文」；
  4. 回到工具点回填，只写入非空且与原译文不同的「建议译文」，写入前自动备份。
"""

import collections
import random
import re
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import aliases, jsonio, llm, model, scan
from . import apply as apply_mod

VERDICTS = ("待复核", "通过", "需修改")

RULE_LABELS = collections.OrderedDict((
    ("placeholder", "占位符不一致"),
    ("newline", "换行不一致"),
    ("injected_retail", "注入「原版」"),
    ("known_bad_term", "已知错词"),
    ("repeated_text", "重复文字"),
    ("invented_latin", "疑似自创英文"),
    ("too_short", "译文过短"),
    ("mixed_latin", "中英混杂"),
    ("too_long", "译文过长"),
    ("outer_space", "首尾空格"),
))
SEVERITY = {name: index for index, name in enumerate(RULE_LABELS)}

SAMPLE_HEADER = ("轮次", "分类", "文件", "槽位键", "英文", "当前译文",
                 "自动标记", "人工结论", "建议译文", "备注")
AUDIT_HEADER = ("规则", "分类", "文件", "槽位键", "英文", "当前译文",
                "人工结论", "建议译文", "备注")
COLUMN_WIDTHS = (8, 16, 30, 38, 58, 58, 24, 11, 58, 22)
HEADER_FILL = PatternFill("solid", fgColor="2F5597")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")

LATIN = re.compile(r"[A-Za-z]{3,}")
# 只取紧贴汉字的英文串，避免把「使用 Ctrl」这类正常写法误判为中英混杂。
MIXED = re.compile(r"(?<=[\u3400-\u9fff])[A-Za-z]{2,}|[A-Za-z]{2,}(?=[\u3400-\u9fff])")
# 同一汉字连续三次以上（如「潮潮潮」）一般为模型复读；两字词相邻重复多为正常搭配，不在此列。
REPEAT = re.compile(r"([\u4e00-\u9fff])\1{2,}")

TECH = frozenset("""
id ids sfx bgm se ui ux npc pvp pve hp mp fp sp gpu cpu api dlc ng lod ssr ssao pcf hks hkt
flver msb esd fmg emevd tae gparam param paramdef smithbox opengl vulkan directx windows linux
lua json xml dds png jpg bmp tga fbx hkx mtd matbin btl nva rgb hsv hdr fx aa af msaa taa
mod mods aos aow dlss fsr rtgi gi tonemap culling mesh shader sprite atlas vfx anibnd behbnd
havok typeindex instanceid nightreign ac6 time act acts ctrl shift alt enter esc tab bool int float
""".split())


def qa_dir(roots):
    return roots.reports / "qa"


def category_label(category):
    if category.startswith("alias:"):
        return "别名 " + category.split(":", 1)[1]
    return model.CATEGORY_META.get(category, {}).get("label", category)


# ---------------------------------------------------------------- 抽样
def _pool(roots, categories, alias_files, reservoir):
    """按组收集蓄水池样本，内存占用与资源规模无关。"""
    groups = collections.OrderedDict()

    def fill(key, label, total, iterator):
        rng = random.Random(20261225 + len(groups))
        chosen = []
        seen = 0
        for item in iterator:
            seen += 1
            if len(chosen) < reservoir:
                chosen.append(item)
            else:
                slot = rng.randrange(seen)
                if slot < reservoir:
                    chosen[slot] = item
        groups[key] = {"label": label, "total": total if total is not None else seen,
                       "items": chosen, "seen": seen}

    for category in categories:
        def units_of(category=category):
            for name, zh_path, en_path, units, _ in scan.iter_units(roots, category):
                for unit in units:
                    if model.unit_status(unit) != "done":
                        continue
                    yield {"group": "category:" + category, "category": category,
                           "file": name, "key": unit["key"],
                           "en": unit["en"] or "", "zh": unit["zh"] or "", "used": False}

        fill("category:" + category, model.CATEGORY_META[category]["label"], None, units_of())
    for name in alias_files:
        def alias_units(name=name):
            for unit in aliases.collect(roots, name)[2]:
                if aliases.unit_status(unit) != "done":
                    continue
                yield {"group": "alias:" + name, "category": "alias:" + name,
                       "file": name, "key": unit["key"],
                       "en": unit["en"] or "", "zh": unit["zh"] or "", "used": False}

        fill("alias:" + name, "别名 " + name, None, alias_units())
    return groups


def sample(roots, rounds=5, per_group=4, seed=None, categories=None, alias_files=None,
           reservoir=1200):
    """返回 (样本行, 分组统计)；轮次之间不重复。"""
    categories = list(categories or model.CATEGORY_ORDER)
    alias_files = list(alias_files if alias_files is not None else aliases.FILES)
    groups = _pool(roots, categories, alias_files, reservoir)
    rng = random.Random(seed if seed else 20261225)
    rows = []
    for round_index in range(1, int(rounds) + 1):
        for group in groups.values():
            available = [item for item in group["items"] if not item["used"]]
            for item in rng.sample(available, min(int(per_group), len(available))):
                item["used"] = True
                row = {key: value for key, value in item.items() if key != "used"}
                row["round"] = round_index
                rows.append(row)
    counted = collections.Counter(row["group"] for row in rows)
    stats = [{"key": key, "label": group["label"], "total": group["seen"],
              "sampled": counted.get(key, 0), "reservoir": len(group["items"])}
             for key, group in groups.items() if group["seen"]]
    return rows, stats


# ---------------------------------------------------------------- 审计
def flags_of(source, target):
    """返回该条目的问题代码列表；只做提示，不直接改写。"""
    issues = []
    src = (source or "").strip()
    tgt = (target or "").strip()
    if not src or not tgt:
        return issues
    # 原文本身带前后空格时（如 " ({0} mask groups shown)"），译文的空格是对齐所需，不算问题。
    if (target or "") != (target or "").strip() and (source or "") == (source or "").strip():
        issues.append("outer_space")
    if llm.tokens(src) != llm.tokens(tgt):
        issues.append("placeholder")
    if src.count("\n") != tgt.count("\n") or src.count("\r") != tgt.count("\r"):
        issues.append("newline")
    if ("原版：" in tgt or "原版:" in tgt) and not re.search(r"\b(?:Retail|Vanilla)\b", src, re.I):
        issues.append("injected_retail")
    for wrong, right in llm.TERM_FIXES:
        # 错误词本身是正确词的一部分时（如「湿效果」与「潮湿效果」）无法区分，跳过以免误报。
        if len(wrong) >= 2 and wrong not in right and wrong in tgt:
            issues.append("known_bad_term")
            break
    if REPEAT.search(tgt):
        issues.append("repeated_text")
    src_latin = {word.lower() for word in LATIN.findall(src)}
    for word in LATIN.findall(tgt):
        low = word.lower()
        if low in src_latin or low.rstrip("s") in src_latin or low in TECH:
            continue
        if len(low) >= 5 and not low.startswith(("param", "sfx")):
            issues.append("invented_latin")
            break
    for word in MIXED.findall(tgt):
        low = word.lower()
        if low in src_latin or low.rstrip("s") in src_latin or low in TECH:
            continue
        issues.append("mixed_latin")
        break
    if len(src) >= 80 and len(tgt) < len(src) * 0.25:
        issues.append("too_short")
    if len(src) >= 40 and len(tgt) > len(src) * 2.0:
        issues.append("too_long")
    return issues


def audit(roots, categories=None, alias_files=None, limit_per_rule=40):
    """全量启发式审计，返回规则计数与被标记的条目。"""
    categories = list(categories or model.CATEGORY_ORDER)
    alias_files = list(alias_files if alias_files is not None else aliases.FILES)
    rules = collections.Counter()
    rows = []
    scanned = 0

    def visit(category, file_name, key, source, target):
        nonlocal scanned
        scanned += 1
        issues = flags_of(source, target)
        if not issues:
            return
        for issue in issues:
            rules[issue] += 1
        rows.append({"category": category, "file": file_name, "key": key,
                     "en": source or "", "zh": target or "", "flags": issues})

    for category in categories:
        for name, zh_path, en_path, units, _ in scan.iter_units(roots, category):
            for unit in units:
                if model.unit_status(unit) == "done":
                    visit(category, name, unit["key"], unit["en"], unit["zh"])
    for name in alias_files:
        for unit in aliases.collect(roots, name)[2]:
            if aliases.unit_status(unit) == "done":
                visit("alias:" + name, name, unit["key"], unit["en"], unit["zh"])

    rows.sort(key=lambda row: min(SEVERITY.get(issue, 99) for issue in row["flags"]))
    per_rule = collections.Counter()
    capped = []
    for row in rows:
        primary = min(row["flags"], key=lambda issue: SEVERITY.get(issue, 99))
        per_rule[primary] += 1
        if per_rule[primary] <= limit_per_rule:
            capped.append(row)
    return {"rules": dict(rules), "rows": capped, "flagged": len(rows), "scanned": scanned}


# ---------------------------------------------------------------- 导出
def _write_header(sheet, titles):
    for index, width in enumerate(COLUMN_WIDTHS[:len(titles)], 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for position, text in enumerate(titles, 1):
        cell = sheet.cell(row=1, column=position, value=text)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    sheet.freeze_panes = "A2"


def export(roots, rounds=5, per_group=4, seed=None, categories=None, alias_files=None,
           audit_limit=200, on_progress=None):
    """抽样 + 审计并写出工作簿，返回产物路径与统计。"""
    if on_progress:
        on_progress("抽取随机样本")
    samples, pool = sample(roots, rounds=rounds, per_group=per_group, seed=seed,
                           categories=categories, alias_files=alias_files)
    if on_progress:
        on_progress("执行全量审计")
    audit_result = audit(roots, categories=categories, alias_files=alias_files)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    qa_dir(roots).mkdir(parents=True, exist_ok=True)
    path = qa_dir(roots) / ("QA_抽查_%s_%s.xlsx" % (roots.language["code"], stamp))

    workbook = Workbook()
    workbook.remove(workbook.active)

    sheet = workbook.create_sheet(title="抽查样本")
    _write_header(sheet, SAMPLE_HEADER)
    for row in samples:
        issues = flags_of(row["en"], row["zh"])
        sheet.append([
            "第 %d 轮" % row["round"], category_label(row["category"]), row["file"],
            row["key"], row["en"], row["zh"],
            "、".join(RULE_LABELS.get(issue, issue) for issue in issues),
            "待复核", "", "",
        ])
    _finish_sheet(sheet, len(samples), len(SAMPLE_HEADER), 8)

    sheet = workbook.create_sheet(title="自动审计")
    _write_header(sheet, AUDIT_HEADER)
    for row in audit_result["rows"][:int(audit_limit)]:
        sheet.append([
            "、".join(RULE_LABELS.get(issue, issue) for issue in row["flags"]),
            category_label(row["category"]), row["file"], row["key"],
            row["en"], row["zh"], "待复核", "", "",
        ])
    _finish_sheet(sheet, min(len(audit_result["rows"]), int(audit_limit)), len(AUDIT_HEADER), 7)

    notes = workbook.create_sheet(title="说明")
    notes.column_dimensions["A"].width = 22
    notes.column_dimensions["B"].width = 92
    for key, value in (
        ("生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("随机种子", str(seed if seed else 20261225)),
        ("轮次", "第 1–%d 轮，轮次之间不重复" % int(rounds)),
        ("每组样本", "%d 条（每组蓄水池上限 1,200 条）" % int(per_group)),
        ("抽样总数", "%d 条" % len(samples)),
        ("审计扫描", "%d 条，命中 %d 条" % (audit_result["scanned"], audit_result["flagged"])),
        ("规则统计", "、".join("%s %d" % (RULE_LABELS.get(key, key), value)
                              for key, value in audit_result["rules"].items()) or "无"),
        ("使用方法", "在「人工结论」列选择 待复核/通过/需修改；需要修改时把正确译文写进「建议译文」，"
                    "再回到工具的「抽查与索引」页点回填，只写入非空且与原译文不同的建议译文。"),
        ("自动标记", "仅作提示：占位符、换行不一致与注入「原版」必须处理；疑似自创英文、中英混杂、"
                    "译文过长通常说明没有走本地化风格。"),
        ("分组统计", "；".join("%s %d/%d" % (item["label"], item["sampled"], item["total"])
                             for item in pool) or "无"),
    ):
        notes.append([key, value])
    for row in notes.iter_rows(min_col=2, max_col=2):
        for cell in row:
            cell.alignment = WRAP

    workbook.save(str(path))
    summary = {
        "xlsx": str(path),
        "samples": len(samples),
        "rounds": int(rounds),
        "per_group": int(per_group),
        "flagged": audit_result["flagged"],
        "scanned": audit_result["scanned"],
        "rules": {RULE_LABELS.get(key, key): value for key, value in audit_result["rules"].items()},
        "pool": pool,
    }
    jsonio.write_json(qa_dir(roots) / ("QA_抽查_%s_%s.json" % (roots.language["code"], stamp)), summary)
    return summary


def _finish_sheet(sheet, rows, columns, verdict_column):
    for index in (5, 6, 9):
        for row_index in range(2, sheet.max_row + 1):
            sheet.cell(row=row_index, column=index).alignment = WRAP
    if rows:
        sheet.auto_filter.ref = "A1:%s%d" % (get_column_letter(columns), rows + 1)
    if sheet.max_row < 2:
        return
    validation = DataValidation(type="list", formula1='"%s"' % ",".join(VERDICTS), allow_blank=True)
    sheet.add_data_validation(validation)
    column = get_column_letter(verdict_column)
    validation.add("%s2:%s%d" % (column, column, sheet.max_row))


# ---------------------------------------------------------------- 回填
def _read_sheet(sheet):
    rows = sheet.iter_rows(values_only=True)
    try:
        header = [str(cell or "").strip() for cell in next(rows)]
    except StopIteration:
        return []
    if not all(name in header for name in ("分类", "文件", "槽位键", "建议译文")):
        return []
    index = {name: header.index(name) for name in header if name}
    records = []
    for row in rows:
        def value(name):
            position = index.get(name)
            if position is None or position >= len(row) or row[position] is None:
                return ""
            return str(row[position]).strip()

        target = value("建议译文")
        if not target or target == value("当前译文"):
            continue
        records.append({
            "category": value("分类"),
            "file": value("文件"),
            "key": value("槽位键"),
            "source": value("英文"),
            "target": target,
            "verdict": value("人工结论"),
        })
    return records


def apply_workbook(roots, path, stamp=None):
    """把工作簿里的「建议译文」写回资源，并更新翻译记忆。"""
    from . import translate as translate_mod

    workbook = load_workbook(path, read_only=True, data_only=True)
    records = []
    for sheet_name in workbook.sheetnames:
        records.extend(_read_sheet(workbook[sheet_name]))
    workbook.close()
    if not records:
        return {"written": 0, "files": 0, "failed": [], "records": 0, "categories": {}}

    label_to_category = {meta["label"]: key for key, meta in model.CATEGORY_META.items()}
    grouped = collections.OrderedDict()
    for record in records:
        category = record["category"]
        if category.startswith("别名 "):
            category = "alias:" + category[3:].strip()
        category = label_to_category.get(category, category)
        grouped.setdefault(category, []).append(record)

    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    memory = translate_mod.load_tm(roots)
    result = {"written": 0, "files": 0, "failed": [], "records": len(records), "categories": {}}
    for category, items in grouped.items():
        payload = [{"file": item["file"], "key": item["key"], "target": item["target"]}
                   for item in items]
        if category.startswith("alias:"):
            name = category.split(":", 1)[1]
            summary = aliases.apply_records(roots, name, payload, stamp=stamp + "-qa")
        elif category in model.CATEGORY_ORDER:
            summary = apply_mod.apply_records(roots, category, payload, stamp=stamp + "-qa")
        else:
            result["failed"].extend({"key": item["key"], "reason": "未知分类 %s" % category}
                                    for item in items)
            continue
        result["written"] += summary["written"]
        result["files"] += summary.get("files", 0)
        result["failed"].extend(summary.get("failed", []))
        result["categories"][category] = summary["written"]
        entries = memory.setdefault("categories", {}).setdefault(category, {})
        for item in items:
            if item["source"]:
                entries[item["source"]] = item["target"]
    translate_mod.save_tm(roots, memory)
    return result
