"""本地模型翻译：翻译记忆、断点续跑、批量回填。

翻译记忆按目标语言、分类保存「英文原文 -> 译文」，
新会话打开工具时会自动载入当前目标语言的记忆，已经译过的句子不会重复请求模型，
因此中断后重开也能从上次的进度继续，不同语言之间不会误用译文。
"""

import json
from collections import OrderedDict
from datetime import datetime

from . import apply as apply_mod
from . import jsonio, llm, model, scan

USAGE_KEYS = ("prompt_tokens", "completion_tokens")


def tm_path(roots):
    if roots.language["id"] == "SimplifiedChinese":
        return roots.work / "state" / "tm.json"
    return roots.work / "state" / "languages" / roots.language["code"] / "tm.json"


def load_tm(roots):
    data = jsonio.read_json(tm_path(roots), None) or {}
    if not isinstance(data.get("categories"), dict):
        data["categories"] = {}
    return data


def save_tm(roots, data):
    data["updated"] = datetime.now().isoformat(timespec="seconds")
    jsonio.write_json(tm_path(roots), data)


def official_map(roots):
    filename = "official_tm.json"
    if roots.language["id"] != "SimplifiedChinese":
        filename = "official_tm.%s.json" % roots.language["code"]
    data = jsonio.read_json(roots.project / "work" / "main" / filename, {}) or {}
    return {str(key): str(value) for key, value in data.items() if value}


def usable(source, target, category):
    if not target:
        return False
    try:
        llm.validate_text(source, target)
        llm.normalize_enum_prefix(source, target, category)
    except ValueError:
        return False
    return True


def memory_summary(roots):
    data = load_tm(roots)
    result = {"updated": data.get("updated"), "categories": {}, "language": roots.language["id"]}
    for category in model.CATEGORY_ORDER:
        result["categories"][category] = len(data["categories"].get(category) or {})
    result["total"] = sum(result["categories"].values())
    return result


def build_plan(roots, category, memory, official, on_progress=None):
    """返回 (可复用译文映射, 待译原文 OrderedDict[原文] = 出现次数)。"""
    mapping = OrderedDict()
    todo = OrderedDict()
    local = memory.get(category) or {}
    for name, zh_path, en_path, units, zh_absent in scan.iter_units(roots, category):
        if on_progress:
            on_progress("检查 %s" % name)
        for unit in units:
            if not model.needs_translation(unit):
                continue
            source = (unit["en"] or "").strip()
            if not source:
                continue
            cached = local.get(source) or mapping.get(source)
            if cached and usable(source, cached, category):
                mapping[source] = cached
                continue
            fallback = official.get(source)
            if fallback and usable(source, fallback, category):
                mapping[source] = fallback
                continue
            todo[source] = todo.get(source, 0) + 1
    return mapping, todo


def _append(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_category(roots, category, config, limit=None, on_progress=None, should_stop=None,
                 auto_apply=True):
    label = model.CATEGORY_META[category]["label"]
    memory = load_tm(roots)
    official = official_map(roots)

    if on_progress:
        on_progress("建立翻译计划（读取翻译记忆）", 0, 0)
    mapping, todo = build_plan(roots, category, memory["categories"], official,
                               on_progress=lambda text: on_progress(text, 0, 0) if on_progress else None)

    items = list(todo.items())
    if limit:
        items = items[:limit]

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = roots.work / "translate" / ("%s-%s-%s" % (stamp, category, roots.language["code"]))
    run_dir.mkdir(parents=True, exist_ok=True)
    jsonio.write_json(run_dir / "plan.json", {
        "category": category,
        "target_language": roots.language["id"],
        "generated": stamp,
        "pending_sources": len(todo),
        "reused_sources": len(mapping),
        "planned": len(items),
    })

    client = llm.Client(
        config["base_url"], config["model"], timeout=int(config["timeout"]),
        max_output_tokens=int(config["max_output_tokens"]), chunk_chars=int(config["chunk_chars"]),
        language=roots.language,
    )
    usage = {key: 0 for key in USAGE_KEYS}
    skipped = []
    translated = 0
    reviewed = 0
    stopped = False
    failures = 0
    total = len(items)

    for index, (source, occurrences) in enumerate(items, 1):
        if should_stop and should_stop():
            stopped = True
            break
        if on_progress:
            on_progress("翻译 %d/%d" % (index, total), index, total)
        try:
            target, piece_usage, review = client.translate(source, category)
        except llm.FatalError:
            raise
        except Exception as exc:  # 单条失败不应中断整批
            skipped.append({"source": source, "reason": str(exc)})
            _append(run_dir / "skipped.jsonl", {"source": source, "reason": str(exc)})
            failures += 1
            if failures >= int(config["max_consecutive_failures"]):
                if on_progress:
                    on_progress("连续失败 %d 条，已暂停" % failures, index, total)
                break
            continue
        failures = 0
        translated += 1
        reviewed += 1 if review else 0
        for key in USAGE_KEYS:
            usage[key] += piece_usage.get(key, 0)
        mapping[source] = target
        memory["categories"].setdefault(category, {})[source] = target
        _append(run_dir / "translations.jsonl", {
            "category": category,
            "source": source,
            "target": target,
            "occurrences": occurrences,
            "review": review,
            "usage": piece_usage,
        })
        if translated % int(config.get("shard_size", 50)) == 0:
            save_tm(roots, memory)

    save_tm(roots, memory)

    applied = None
    if auto_apply and mapping:
        if on_progress:
            on_progress("回填 %s" % label, total, total)

        def apply_progress(text, current, count):
            if on_progress:
                on_progress(text, total, total)

        applied = apply_mod.apply_source_map(
            roots, category, mapping, only_missing=True, on_progress=apply_progress
        )

    return {
        "category": category,
        "label": label,
        "planned": total,
        "translated": translated,
        "skipped": skipped[:50],
        "skipped_total": len(skipped),
        "review_flag": reviewed,
        "reused": len(mapping) - translated,
        "stopped": stopped,
        "usage": usage,
        "applied": applied,
        "run_dir": str(run_dir),
    }


def run(roots, categories, config, limit=None, on_progress=None, should_stop=None, auto_apply=True):
    results = []
    for category in categories:
        results.append(run_category(
            roots, category, config, limit=limit, on_progress=on_progress,
            should_stop=should_stop, auto_apply=auto_apply,
        ))
    return results
