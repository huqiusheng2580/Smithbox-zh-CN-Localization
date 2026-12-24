"""按分类导出中英对照的 XLSX / JSON。"""

from datetime import datetime

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import jsonio, model, scan

STATUS_LABELS = {
    "done": "已翻译",
    "missing": "待翻译",
    "extra": "mod 多余",
    "orphan": "无英文参照",
    "skip": "不译项",
}

HEADER = ("分类", "文件", "键", "英文", "译文", "状态")
COLUMN_WIDTHS = (12, 34, 46, 70, 70, 12)
HEADER_FILL = PatternFill("solid", fgColor="2F5597")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")


def collect_rows(roots, category, only_missing=False, on_progress=None):
    rows = []
    for name, zh_path, en_path, units, zh_absent in scan.iter_units(roots, category):
        if on_progress:
            on_progress(name)
        for unit in units:
            status = model.unit_status(unit)
            if status == "empty":
                continue
            if only_missing and status != "missing":
                continue
            if status == "orphan" and only_missing:
                continue
            rows.append({
                "category": category,
                "file": name,
                "key": unit["key"],
                "en": unit["en"],
                "zh": unit["zh"],
                "status": status,
            })
    return rows


def _count(rows):
    stats = {"total": len(rows), "done": 0, "missing": 0, "extra": 0, "orphan": 0, "skip": 0}
    for row in rows:
        if row["status"] in stats:
            stats[row["status"]] += 1
    return stats


def _summary_values(counts):
    translatable = counts["total"] - counts["extra"] - counts["orphan"] - counts["skip"]
    coverage = round(100.0 * counts["done"] / translatable, 2) if translatable else 0.0
    return [
        counts["total"], counts["done"], counts["missing"],
        counts["extra"], counts["orphan"], counts["skip"], coverage,
    ]


def _write_sheet(workbook, title, rows):
    sheet = workbook.create_sheet(title=title[:31])
    for width, index in zip(COLUMN_WIDTHS, range(1, len(COLUMN_WIDTHS) + 1)):
        sheet.column_dimensions[get_column_letter(index)].width = width
    header = []
    for text in HEADER:
        cell = WriteOnlyCell(sheet, value=text)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
        header.append(cell)
    sheet.append(header)
    sheet.freeze_panes = "A2"
    for row in rows:
        data = [
            model.CATEGORY_META[row["category"]]["label"],
            row["file"],
            row["key"],
            row["en"],
            row["zh"],
            STATUS_LABELS.get(row["status"], row["status"]),
        ]
        cells = []
        for index, value in enumerate(data):
            cell = WriteOnlyCell(sheet, value=value)
            if index in (3, 4):
                cell.alignment = WRAP
            cells.append(cell)
        sheet.append(cells)
    if rows:
        sheet.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(HEADER)), len(rows) + 1)


def export(roots, categories, only_missing=False, stamp=None, on_progress=None):
    """导出选定分类，返回产物路径与统计。"""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    roots.exports.mkdir(parents=True, exist_ok=True)
    suffix = "待译" if only_missing else "全量"

    all_rows = {}
    for category in categories:
        label = model.CATEGORY_META[category]["label"]
        if on_progress:
            on_progress("导出 %s" % label)
        all_rows[category] = collect_rows(roots, category, only_missing=only_missing)

    workbook = Workbook(write_only=True)
    totals = {"total": 0, "done": 0, "missing": 0, "extra": 0, "orphan": 0, "skip": 0}
    for category, rows in all_rows.items():
        _write_sheet(workbook, model.CATEGORY_META[category]["label"], rows)
        counts = _count(rows)
        for field in totals:
            totals[field] += counts[field]

    summary_sheet = workbook.create_sheet(title="统计")
    summary_sheet.append(["分类", "行数", "已翻译", "待翻译", "mod 多余", "无英文参照", "不译项", "覆盖率"])
    for category, rows in all_rows.items():
        summary_sheet.append([model.CATEGORY_META[category]["label"]] + _summary_values(_count(rows)))
    summary_sheet.append(["合计"] + _summary_values(totals))

    xlsx_path = roots.exports / ("Smithbox_%s_%s_%s.xlsx" % (roots.language["code"], suffix, stamp))
    workbook.save(str(xlsx_path))

    json_paths = []
    for category, rows in all_rows.items():
        target = roots.exports / ("%s_%s_%s_%s.json" % (category, roots.language["code"], "todo" if only_missing else "all", stamp))
        jsonio.write_json(target, {
            "category": category,
            "target_language": roots.language["id"],
            "label": model.CATEGORY_META[category]["label"],
            "generated": stamp,
            "only_missing": only_missing,
            "counts": _count(rows),
            "items": rows,
        })
        json_paths.append(str(target))

    return {
        "xlsx": str(xlsx_path),
        "json": json_paths,
        "counts": totals,
        "categories": {c: _count(r) for c, r in all_rows.items()},
    }
