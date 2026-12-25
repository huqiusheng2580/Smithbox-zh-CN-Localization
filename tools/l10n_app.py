"""pywebview 桌面工具入口。

  python tools/l10n_app.py

界面文件位于 tools/web/，通过 js_api 暴露下列能力：
  状态概览 / 版本校验 / 导出对照表 / 模型翻译 / 打包发布 / 设置
"""

import json
import sys
import traceback
from pathlib import Path

import webview

sys.path.insert(0, str(Path(__file__).resolve().parent))

from smithbox_l10n import aliases
from smithbox_l10n import apply as apply_mod
from smithbox_l10n import baseline, config, extract, glossary, model, package, qa, scan, translate
from smithbox_l10n.tasks import TaskBus

WEB_DIR = Path(__file__).resolve().parent / "web"


class Api(object):
    def __init__(self):
        self._bus = TaskBus(notifier=self._notify)
        self._window = None
        self._last_task = ""

    # ------------------------------------------------------------ 基础设施
    def _notify(self, snapshot):
        if self._window is None:
            return
        payload = json.dumps({"type": "task", "data": snapshot}, ensure_ascii=False)
        try:
            self._window.evaluate_js("window.__l10n && window.__l10n(%s)" % payload)
        except Exception:
            pass

    def _roots(self):
        cfg = config.load_config()
        return config.Roots(cfg), cfg

    def _start(self, title, func):
        if self._bus.running:
            return {"ok": False, "error": "已有任务在运行：%s" % self._bus.snapshot().get("title")}
        self._bus.start(title, func)
        return {"ok": True, "title": title}

    # ------------------------------------------------------------ 页面数据
    def bootstrap(self):
        roots, cfg = self._roots()
        data = baseline.load(roots) or {}
        memory = translate.memory_summary(roots)
        return {
            "ok": True,
            "config": {key: cfg[key] for key in config.DEFAULTS},
            "problems": roots.problems(),
            "project": str(roots.project),
            "assets": str(roots.assets),
            "install": str(roots.install),
            "categories": [
                {"id": key, "label": meta["label"], "desc": meta["desc"]}
                for key, meta in model.CATEGORY_META.items()
            ],
            "target_languages": [
                {"id": language_id, "label": item["label"], "name": item["name"],
                 "native_name": item["native_name"], "code": item["code"]}
                for language_id, item in config.LANGUAGES.items()
            ],
            "target": roots.language,
            "baseline": {
                "exists": bool(data),
                "generated": data.get("generated"),
                "install": data.get("install"),
                "entries": sum(len(files) for item in (data.get("categories") or {}).values()
                               for files in (item.get("files") or {}).values()),
            },
            "memory": memory,
            "alias_files": list(aliases.FILES),
            "index": glossary.stats(roots),
            "task": self._bus.snapshot(),
        }

    def status(self):
        try:
            roots, _ = self._roots()
            problems = roots.problems()
            if problems:
                return {"ok": False, "error": "；".join(problems)}
            stats = scan.summarize_all(roots)
            memory = translate.memory_summary(roots)
            data = baseline.load(roots) or {}
            return {
                "ok": True,
                "stats": stats,
                "memory": memory,
                "baseline": {"exists": bool(data), "generated": data.get("generated")},
                "labels": {key: meta["label"] for key, meta in model.CATEGORY_META.items()},
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc), "trace": traceback.format_exc(limit=4)}

    def category_files(self, category):
        try:
            roots, _ = self._roots()
            stats = scan.summarize(roots, category)
            return {"ok": True, "stats": stats}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------ 设置
    def save_config(self, patch):
        try:
            data = config.save_config(patch or {})
            roots = config.Roots(data)
            return {"ok": True, "problems": roots.problems(), "config": data}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_folder(self):
        try:
            result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            return {"ok": True, "path": result[0] if result else ""}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_file(self):
        try:
            result = self._window.create_file_dialog(
                webview.OPEN_DIALOG, file_types=("Excel 工作簿 (*.xlsx;*.xlsm)",)
            )
            return {"ok": True, "path": result[0] if result else ""}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_path(self, path):
        try:
            import os
            target = Path(path)
            if not target.exists():
                return {"ok": False, "error": "路径不存在"}
            if target.is_file():
                os.startfile(str(target.parent))
            else:
                os.startfile(str(target))
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------ 版本校验
    def build_baseline(self):
        roots, _ = self._roots()

        def job(ctx):
            ctx.progress("扫描当前英文资源", 0, 1)
            snapshot = baseline.build(roots, on_progress=lambda text: ctx.progress(text))
            path = baseline.save(roots, snapshot)
            units = sum(len(files) for item in snapshot["categories"].values()
                        for files in item["files"].values())
            return {"path": str(path), "entries": units, "generated": snapshot["generated"]}

        return self._start("建立英文基线", job)

    def check_changes(self):
        roots, _ = self._roots()

        def job(ctx):
            old = baseline.load(roots)
            if not old:
                raise RuntimeError("尚未建立基线，请先点「记录当前版本」")
            ctx.progress("读取最新英文资源")
            snapshot = baseline.build(roots, on_progress=lambda text: ctx.progress(text))
            ctx.progress("比对差异")
            report = baseline.diff(old, snapshot)
            target = baseline.save_report(roots, report)
            report["path"] = str(target)
            report["current"] = snapshot["generated"]
            baseline.save(roots, snapshot)
            return report

        return self._start("校验版本变化", job)

    # ------------------------------------------------------------ 导出 / 翻译
    def export(self, categories, only_missing):
        roots, _ = self._roots()
        cats = [c for c in categories if c in model.CATEGORY_ORDER] or list(model.CATEGORY_ORDER)

        def job(ctx):
            return extract.export(roots, cats, only_missing=bool(only_missing),
                                  on_progress=lambda text: ctx.progress(text))

        return self._start("导出对照表", job)

    def translate(self, categories, limit, index_strict=None):
        roots, cfg = self._roots()
        cats = [c for c in categories if c in model.CATEGORY_ORDER] or list(model.CATEGORY_ORDER)
        if index_strict is not None:
            cfg["index_strict"] = bool(index_strict)

        def job(ctx):
            return translate.run(
                roots, cats, cfg, limit=int(limit) if limit else None,
                on_progress=lambda text, current=0, total=0: ctx.progress(text, current, total),
                should_stop=ctx.should_stop,
            )

        return self._start("模型翻译", job)

    def import_xlsx(self, category, path):
        roots, _ = self._roots()

        def job(ctx):
            records, issues = apply_mod.read_workbook(path, roots.language["label"])
            if not records:
                raise RuntimeError("没有读到可写入的译文列，请检查工作簿")
            ctx.progress("写回 %d 条" % len(records), 0, 1)
            summary = apply_mod.apply_records(
                roots, category, records,
                on_progress=lambda text, current=0, total=0: ctx.progress(text, current, total),
            )
            summary["issues"] = issues[:20]
            return summary

        return self._start("回填对照表", job)

    # ------------------------------------------------------------ 打包
    def build_package(self, version):
        roots, cfg = self._roots()

        def job(ctx):
            return package.build(roots, version=version or cfg.get("package_version"),
                                 on_progress=lambda text: ctx.progress(text))

        return self._start("打包语言包", job)

    def deploy(self):
        roots, cfg = self._roots()
        project_root = (cfg.get("project_root") or "").strip()

        def job(ctx):
            return package.deploy(roots, on_progress=lambda text, current=0, total=0:
                                  ctx.progress(text, current, total),
                                  project_root=project_root)

        return self._start("部署到安装目录", job)

    # ------------------------------------------------------------ 抽查 / 索引
    def qa_export(self, categories, alias_files, rounds, per_group, seed):
        roots, _ = self._roots()
        cats = [c for c in categories if c in model.CATEGORY_ORDER] or list(model.CATEGORY_ORDER)
        names = [name for name in alias_files if name in aliases.FILES] if alias_files else []
        rounds = int(rounds) if rounds else 5
        per_group = int(per_group) if per_group else 4
        seed = int(seed) if seed else None

        def job(ctx):
            return qa.export(roots, rounds=rounds, per_group=per_group, seed=seed,
                             categories=cats, alias_files=names,
                             on_progress=lambda text: ctx.progress(text))

        return self._start("导出抽查工作簿", job)

    def qa_apply(self, path):
        roots, _ = self._roots()

        def job(ctx):
            ctx.progress("读取抽查工作簿", 0, 1)
            return qa.apply_workbook(roots, path)

        return self._start("回填抽查结果", job)

    def index_stats(self):
        try:
            roots, _ = self._roots()
            return {"ok": True, "index": glossary.stats(roots)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def index_build(self):
        roots, _ = self._roots()

        def job(ctx):
            ctx.progress("汇总索引来源", 0, 1)
            payload = glossary.build(roots, on_progress=lambda text: ctx.progress(text))
            return {"total": payload["total"], "counts": payload["counts"],
                    "generated": payload["generated"], "path": payload["path"]}

        return self._start("重建术语索引", job)

    def index_missing(self, limit):
        roots, _ = self._roots()

        def job(ctx):
            ctx.progress("扫描索引缺失的专名", 0, 1)
            rows = glossary.missing(roots, limit=int(limit) if limit else 300)
            return {"rows": rows, "total": len(rows),
                    "glossary": str(glossary.tsv_path(roots))}

        return self._start("查找未收录专名", job)

    def open_index_folder(self):
        try:
            import os
            target = glossary.index_dir(self._roots()[0])
            target.mkdir(parents=True, exist_ok=True)
            os.startfile(str(target))
            return {"ok": True, "path": str(target)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------ 任务控制
    def task_state(self):
        return {"ok": True, "task": self._bus.snapshot()}

    def stop_task(self):
        return {"ok": True, "stopped": self._bus.stop()}


def main():
    if not (WEB_DIR / "index.html").exists():
        raise SystemExit("找不到界面文件：%s" % WEB_DIR)
    api = Api()
    window = webview.create_window(
        "Smithbox 本地化工具",
        str(WEB_DIR / "index.html"),
        js_api=api,
        width=1240,
        height=840,
        min_size=(1040, 700),
        background_color="#0f1117",
    )
    api._window = window
    webview.start(debug=False)


if __name__ == "__main__":
    main()
