"""命令行入口：不打开界面也能完成全部操作。

用法：
  python tools/l10n_cli.py status
  python tools/l10n_cli.py baseline
  python tools/l10n_cli.py check
  python tools/l10n_cli.py export --category ui --todo
  python tools/l10n_cli.py translate --category ui --limit 100
  python tools/l10n_cli.py apply --category ui --xlsx reports/exports/xxx.xlsx
  python tools/l10n_cli.py package --version 1.0.0
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from smithbox_l10n import apply as apply_mod
from smithbox_l10n import baseline, config, extract, model, package, scan, translate


def build_roots(args):
    cfg = config.load_config()
    if getattr(args, "install", None):
        cfg["install_root"] = args.install
    if getattr(args, "target_language", None):
        cfg["target_language"] = args.target_language
    roots = config.Roots(cfg)
    problems = roots.problems()
    if problems:
        for problem in problems:
            print("警告：" + problem, file=sys.stderr)
    return roots, cfg


def categories_from(args):
    if getattr(args, "category", "all") in (None, "all"):
        return list(model.CATEGORY_ORDER)
    return [args.category]


def cmd_status(args):
    roots, _ = build_roots(args)
    stats = scan.summarize_all(roots)
    header = "%-14s %8s %8s %8s %8s %8s %s" % ("分类", "可译", "已翻译", "待翻译", "mod多余", "不译", "覆盖率")
    print(header)
    print("-" * 72)
    total = done = 0
    for category in model.CATEGORY_ORDER:
        item = stats[category]
        total += item["total"]
        done += item["done"]
        print("%-14s %8d %8d %8d %8d %8d %6.2f%%" % (
            model.CATEGORY_META[category]["label"], item["total"], item["done"],
            item["missing"], item["extra"], item["skip"], item["coverage"]))
    print("-" * 72)
    print("%-14s %8d %8d %8d" % ("合计", total, done, total - done),
          "%6.2f%%" % (100.0 * done / total if total else 0))
    memory = translate.memory_summary(roots)
    print("翻译记忆：%d 条（更新于 %s）" % (memory["total"], memory["updated"] or "未建立"))
    return 0


def cmd_baseline(args):
    roots, _ = build_roots(args)
    snapshot = baseline.build(roots, on_progress=lambda text: print("· " + text))
    path = baseline.save(roots, snapshot)
    units = sum(len(f) for item in snapshot["categories"].values() for f in item["files"].values())
    print("基线已保存：%s（英文条目 %d）" % (path, units))
    return 0


def cmd_check(args):
    roots, _ = build_roots(args)
    old = baseline.load(roots)
    if not old:
        print("尚未建立基线，请先运行 baseline。", file=sys.stderr)
        return 2
    snapshot = baseline.build(roots, on_progress=lambda text: print("· " + text))
    report = baseline.diff(old, snapshot)
    target = baseline.save_report(roots, report)
    summary = report["summary"]
    print("新增 %d / 改动 %d / 删除 %d；新增文件 %d，删除文件 %d" % (
        summary["new"], summary["changed"], summary["removed"],
        summary["new_files"], summary["removed_files"]))
    for category in model.CATEGORY_ORDER:
        entry = report["categories"][category]
        counts = entry["counts"]
        if not any(counts.values()) and not entry["new_files"] and not entry["removed_files"]:
            continue
        print("  %s：新增 %d，改动 %d，删除 %d" % (
            model.CATEGORY_META[category]["label"], counts["new"], counts["changed"], counts["removed"]))
        for item in entry["new_files"][:5]:
            print("    新文件 %s（%d）" % (item["name"], item["units"]))
        for name, detail in list(entry["files"].items())[:5]:
            print("    %s：新 %d 改 %d 删 %d" % (name, detail["new"], detail["changed"], detail["removed"]))
    print("明细：%s" % target)
    if args.save_baseline:
        baseline.save(roots, snapshot)
        print("基线已更新为当前版本。")
    return 0


def cmd_export(args):
    roots, _ = build_roots(args)
    categories = categories_from(args)
    result = extract.export(roots, categories, only_missing=args.todo,
                            on_progress=lambda text: print("· " + text))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_translate(args):
    roots, cfg = build_roots(args)
    categories = categories_from(args)

    def progress(text, current=0, total=0):
        if total:
            print("[%d/%d] %s" % (current, total, text))
        else:
            print("· " + text)

    results = translate.run(roots, categories, cfg, limit=args.limit, on_progress=progress)
    for item in results:
        print("%s：计划 %d，翻译 %d，复用 %d，跳过 %d" % (
            item["label"], item["planned"], item["translated"], item["reused"], item["skipped_total"]))
        if item["applied"]:
            print("   回填 %d 个位置，涉及 %d 个文件" % (item["applied"]["written"], item["applied"]["files"]))
    return 0


def cmd_apply(args):
    roots, _ = build_roots(args)
    records, issues = apply_mod.read_workbook(args.xlsx, roots.language["label"])
    for issue in issues[:10]:
        print("跳过：" + issue, file=sys.stderr)
    summary = apply_mod.apply_records(roots, args.category, records,
                                      on_progress=lambda text, c=0, t=0: print("· " + text))
    print("写入 %d 条，涉及 %d 个文件，失败 %d 条" % (
        summary["written"], summary["files"], len(summary["failed"])))
    return 0


def cmd_package(args):
    roots, _ = build_roots(args)
    result = package.build(roots, version=args.version,
                           on_progress=lambda text: print("· " + text))
    print("语言包：%s" % result["zip"])
    print("文件数：%d，体积：%.2f MB" % (result["files"], result["size_mb"]))
    print("SHA256：%s" % result["sha256"])
    print("剔除 mod 多余项：%d（涉及 %d 个文件）" % (
        result["excluded"]["total_removed"], result["excluded"]["files_touched"]))
    print("目标语言：%s；已生成 %d 个语言注册/显示项" % (
        result["target_language"], len(result["registrations"])))
    return 0


def cmd_deploy(args):
    roots, _ = build_roots(args)
    result = package.deploy(roots, on_progress=lambda text, c=0, t=0: print("· " + text))
    print("已复制 %d 个文件到 %s" % (result["copied"], result["target"]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Smithbox 本地化工具")
    parser.add_argument("--install", help="覆盖 Smithbox 安装目录")
    parser.add_argument("--target-language", choices=list(config.LANGUAGES),
                        help="覆盖翻译目标语言（默认读取 .l10n.json）")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("status", help="查看四类资源覆盖率").set_defaults(func=cmd_status)

    subparsers.add_parser("baseline", help="记录当前英文侧基线").set_defaults(func=cmd_baseline)

    check = subparsers.add_parser("check", help="对比基线，找出新版本变化")
    check.add_argument("--save-baseline", action="store_true", help="确认无误后更新基线")
    check.set_defaults(func=cmd_check)

    export = subparsers.add_parser("export", help="导出中英对照表")
    export.add_argument("--category", default="all", choices=["all"] + list(model.CATEGORY_ORDER))
    export.add_argument("--todo", action="store_true", help="只导出待翻译条目")
    export.set_defaults(func=cmd_export)

    translate_cmd = subparsers.add_parser("translate", help="调用本地模型翻译")
    translate_cmd.add_argument("--category", default="all", choices=["all"] + list(model.CATEGORY_ORDER))
    translate_cmd.add_argument("--limit", type=int, default=None, help="每个分类最多处理多少条唯一原文")
    translate_cmd.set_defaults(func=cmd_translate)

    apply_cmd = subparsers.add_parser("apply", help="把编辑过的对照表写回资源")
    apply_cmd.add_argument("--category", required=True, choices=list(model.CATEGORY_ORDER))
    apply_cmd.add_argument("--xlsx", required=True)
    apply_cmd.set_defaults(func=cmd_apply)

    package_cmd = subparsers.add_parser("package", help="打包语言包")
    package_cmd.add_argument("--version", default=None)
    package_cmd.set_defaults(func=cmd_package)

    subparsers.add_parser("deploy", help="把工作副本覆盖到安装目录").set_defaults(func=cmd_deploy)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
