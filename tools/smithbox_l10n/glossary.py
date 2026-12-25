"""本地术语索引库：翻译前优先检索，避免模型自创专名。

索引由四类来源合并而成，优先级从高到低：

  1. ``CURATED``：人工核对的官方译名与 Smithbox 技术术语；
  2. ``work/index/glossary.tsv``：日常补充的人工词条（每行 ``英文<TAB>中文``）；
  3. ``work/main/official_tm.json``：官方简体中文对照表；
  4. 翻译记忆与已落盘译文：本项目已经确认过的译法。

命中索引的原文直接复用，不再请求模型。看起来像人名、地名、Boss 或装备的
多词专名若索引未收录，严格模式下直接跳过，留给人工确认，而不是让模型造词。
"""

import re
from collections import Counter
from datetime import datetime

from . import jsonio, model, scan

INDEX_VERSION = 1

# 官方译名与项目已确认术语。只收录经过核对、不会再改的条目。
CURATED = {
    # 作品与世界观
    "Elden Ring": "艾尔登法环",
    "Shadow of the Erdtree": "黄金树之影",
    "Lands Between": "交界地",
    "Erdtree": "黄金树",
    "Scadutree": "幽影树",
    "Scadu Altus": "幽影亚坛",
    "Scaduview": "望影露台",
    "Nightreign": "黑夜君临",
    # 核心系统
    "Rune": "卢恩",
    "Great Rune": "大卢恩",
    "Rune Arc": "卢恩圆弧",
    "Remembrance": "追忆",
    "Site of Grace": "赐福",
    "Grace": "赐福",
    "Talisman": "护符",
    "Ashes of War": "战灰",
    "Ash of War": "战灰",
    "Spirit Ashes": "骨灰",
    "Flask": "圣杯瓶",
    "Crimson Flask": "红露滴圣杯瓶",
    "Cerulean Flask": "蓝露滴圣杯瓶",
    "Wondrous Physick": "灵药圣杯瓶",
    "Crystal Tear": "结晶露滴",
    "Golden Seed": "黄金种子",
    "Sacred Tear": "圣杯露滴",
    "Memory Stone": "记忆石",
    "Memory of Grace": "赐福记忆",
    "Perfume Bottle": "调香瓶",
    "Pouch": "随身包",
    "Torrent": "灵马",
    "Cracked Pot": "龟裂壶",
    "Ritual Pot": "仪式壶",
    "Stonesword Key": "石剑钥匙",
    # 战斗与状态
    "Stamina": "精力",
    "Poise": "韧性",
    "Poise Damage": "韧性伤害",
    "Critical": "致命一击",
    "Sorcery": "魔法",
    "Incantation": "祷告",
    "Scarlet Rot": "猩红腐败",
    "Blood Loss": "出血",
    "Frostbite": "冻伤",
    "Madness": "发狂",
    "Sleep": "催眠",
    "Death Blight": "骤死",
    # 装备类别
    "Greatsword": "大剑",
    "Great Katana": "大刀",
    "Twinblade": "双头剑",
    "Greataxe": "巨斧",
    "Hammer": "石槌",
    "Heavy Spear": "厚重矛",
    "Scythe": "大镰刀",
    "Lantern": "携带照明灯",
    "Caestus": "搏击手套",
    "Heavy Caestus": "厚重搏击手套",
    # DLC 专名（第五轮抽查核对）
    "Rykard": "拉卡德",
    "Promised Consort Radahn": "“约定之王”拉塔恩",
    "Death Knight": "死骑士",
    "Scaly Misbegotten": "片鳞混种",
    "Recusant Finger": "叛律指头",
    "Lamenter's Gaol": "喟叹监牢",
    "Lamenter's Mask": "喟叹者面具",
    "Priestess Heart": "女巫心脏",
    "Cerulean Hidden Tear": "蓝秘密露滴",
    "Golden Hippopotamus": "黄金河马",
    "Black-Key Bolt": "黑键木桩",
    "Fingerstone Hill": "指岩山丘",
    "Jagged Peak": "尖刺山",
    "Cerulean Coast": "青蓝海岸",
    "Charo's Hidden Grave": "卡罗隐藏墓地",
    "Eleonora's Poleblade": "艾琉诺拉的双头刀",
    # Smithbox 技术术语
    "Retail": "原版",
    "Vanilla": "原版",
    "Padding": "填充",
    "Unused": "未使用",
    "Unknown": "未知",
    "viewport": "视口",
    "project": "项目",
    "collision": "碰撞",
    "Lever": "拉杆",
    "Examine": "调查",
    "Hurtbox": "受击判定框",
    "Throw Escape": "挣脱投技",
    "Defense Rating": "防御率",
    "Quick Export": "快速导出",
    "Texture Viewer": "纹理查看器",
    "Gparam Editor": "GPARAM 编辑器",
}

# 命中这些词说明仍在用日常英语语序，通常是未走本地化风格的直译。
FUNCTION_WORDS = frozenset("""
of the and in on at to for with from by a an or is are as its their this that
""".split())

BRACKET_NAME = re.compile(r"^\[[^\]]+\]$")
WORD = re.compile(r"[A-Za-z][A-Za-z'’\-\.]*")
WORD_SPLIT = re.compile(r"[^a-z0-9']+")
TRAILING = re.compile(r"[\s\-–—.…·:：]+$")

TSV_NAME = "glossary.tsv"
TERM_FIELD = "terms"


def index_dir(roots):
    return roots.work / "index"


def index_path(roots):
    return index_dir(roots) / "term_index.json"


def tsv_path(roots):
    return index_dir(roots) / TSV_NAME


def norm(text):
    text = (text or "").replace("\u00a0", " ").strip()
    return re.sub(r"\s+", " ", text).casefold()


def variants(text):
    """生成索引候选键，覆盖结尾符号与方括号包裹的写法差异。"""
    raw = (text or "").strip()
    if not raw:
        return []
    keys = [norm(raw)]
    stripped = TRAILING.sub("", raw)
    if stripped and stripped != raw:
        keys.append(norm(stripped))
    match = BRACKET_NAME.match(raw)
    if match:
        inner = raw[1:-1].strip()
        if inner:
            keys.append(norm(inner))
    return list(dict.fromkeys(keys))


def is_proper_noun(text):
    """判断是否像人名、地名、Boss 或装备这类多词专名。"""
    raw = (text or "").strip()
    if not raw or len(raw) > 90:
        return False
    if BRACKET_NAME.match(raw):
        return True
    if model.IDENTIFIER.match(raw):
        return False
    words = WORD.findall(raw)
    if len(words) < 2:
        return False
    if any(word.lower() in FUNCTION_WORDS for word in words):
        return False
    if any(any(char.isdigit() for char in word) for word in words):
        return False
    return all(word[:1].isupper() for word in words)


def _read_tsv(roots):
    path = tsv_path(roots)
    if not path.exists():
        return []
    pairs = []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "\t" not in line:
            continue
        source, target = line.split("\t", 1)
        if source.strip() and target.strip():
            pairs.append((source.strip(), target.strip()))
    return pairs


def _write_index(terms):
    payload = {
        "version": INDEX_VERSION,
        "generated": datetime.now().isoformat(timespec="seconds"),
        "total": len(terms),
        "counts": dict(Counter(item["origin"] for item in terms.values())),
        TERM_FIELD: {key: item["target"] for key, item in terms.items()},
    }
    return payload


def build(roots, persist=True, on_progress=None):
    """汇总全部来源并生成索引；返回可直接查询的索引数据。"""
    from . import aliases, translate as translate_mod

    terms = {}

    def add(source, target, origin):
        source = (source or "").strip()
        target = (target or "").strip()
        if not source or not target or source == target:
            return
        if not model.LATIN.search(source):
            return
        for key in variants(source):
            terms.setdefault(key, {"target": target, "origin": origin})

    for source, target in CURATED.items():
        add(source, target, "curated")
    for source, target in _read_tsv(roots):
        add(source, target, "glossary")
    if on_progress:
        on_progress("读取官方对照表")
    for source, target in translate_mod.official_map(roots).items():
        add(source, target, "official")
    if on_progress:
        on_progress("读取翻译记忆")
    memory = translate_mod.load_tm(roots)
    for entries in (memory.get("categories") or {}).values():
        for source, target in (entries or {}).items():
            add(source, target, "memory")
    if on_progress:
        on_progress("读取已落盘译文")
    for category in model.CATEGORY_ORDER:
        for name, zh_path, en_path, units, _ in scan.iter_units(roots, category):
            for unit in units:
                if model.unit_status(unit) == "done":
                    add(unit["en"], unit["zh"], "assets")
    for name in aliases.FILES:
        for unit in aliases.collect(roots, name)[2]:
            if aliases.unit_status(unit) == "done":
                add(unit["en"], unit["zh"], "assets")

    payload = _write_index(terms)
    if persist:
        index_dir(roots).mkdir(parents=True, exist_ok=True)
        jsonio.write_json(index_path(roots), payload)
    payload["path"] = str(index_path(roots))
    return payload


def load(roots, refresh=False):
    """读取索引；缺失或版本不符时临时构建一份（不落盘）。"""
    if not refresh:
        data = jsonio.read_json(index_path(roots), None)
        if isinstance(data, dict) and data.get("version") == INDEX_VERSION \
                and isinstance(data.get(TERM_FIELD), dict):
            return data
    return build(roots, persist=False)


def lookup(terms, source):
    for key in variants(source):
        target = terms.get(key)
        if target:
            return target
    return None


def hints(terms, source, limit=8):
    """找出原文里出现的索引词条，作为提示词里的强制术语。"""
    return hints_from(hint_index(terms), source, limit)


def hint_index(terms):
    """按首个单词分桶，避免每次翻译都遍历整张索引。"""
    bucket = {}
    for key, target in (terms or {}).items():
        if len(key) < 4:
            continue
        head = WORD_SPLIT.split(key.lstrip("[("), 1)[0]
        if len(head) < 3:
            continue
        bucket.setdefault(head, []).append((key, target))
    return bucket


def hints_from(bucket, source, limit=8):
    text = " " + (source or "").casefold() + " "
    found = []
    seen = set()
    for word in set(WORD_SPLIT.split(text)):
        if len(word) < 3:
            continue
        for key, target in bucket.get(word, ()):
            if key in seen or key not in text:
                continue
            seen.add(key)
            found.append((key, target))
    found.sort(key=lambda item: len(item[0]), reverse=True)
    result = []
    for key, target in found:
        if any(key in longer for longer, _ in result):
            continue
        result.append((key, target))
    return result[:limit]


def stats(roots):
    data = jsonio.read_json(index_path(roots), None) or {}
    terms = data.get(TERM_FIELD) if isinstance(data.get(TERM_FIELD), dict) else {}
    return {
        "exists": bool(terms),
        "generated": data.get("generated"),
        "total": len(terms),
        "counts": data.get("counts") or {},
        "path": str(index_path(roots)),
        "glossary": len(_read_tsv(roots)),
    }


def missing(roots, categories=None, alias_files=None, limit=300, index=None):
    """列出索引未收录、等待人工确认的多词专名。"""
    from . import aliases

    data = index or load(roots)
    terms = data.get(TERM_FIELD) or {}
    rows = []
    for category in (categories or model.CATEGORY_ORDER):
        for name, zh_path, en_path, units, _ in scan.iter_units(roots, category):
            for unit in units:
                if not model.needs_translation(unit):
                    continue
                source = (unit["en"] or "").strip()
                if not is_proper_noun(source) or lookup(terms, source):
                    continue
                rows.append({"category": category, "file": name, "key": unit["key"],
                             "en": source, "zh": unit["zh"] or ""})
                if len(rows) >= limit:
                    return rows
    for name in (alias_files or aliases.FILES):
        for unit in aliases.collect(roots, name)[2]:
            if not aliases.needs_translation(unit):
                continue
            source = (unit["en"] or "").strip()
            if not is_proper_noun(source) or lookup(terms, source):
                continue
            rows.append({"category": "alias:" + name, "file": name, "key": unit["key"],
                         "en": source, "zh": unit["zh"] or ""})
            if len(rows) >= limit:
                return rows
    return rows


def append_terms(roots, pairs):
    """把人工确认的词条追加到 glossary.tsv，避免覆盖手工文件。"""
    path = tsv_path(roots)
    index_dir(roots).mkdir(parents=True, exist_ok=True)
    existing = {norm(source) for source, _ in _read_tsv(roots)}
    lines = []
    for source, target in pairs:
        source = (source or "").strip()
        target = (target or "").strip()
        if not source or not target or norm(source) in existing:
            continue
        existing.add(norm(source))
        lines.append("%s\t%s" % (source, target))
    if not lines:
        return 0
    if not path.exists():
        path.write_text("# 英文<TAB>中文，每行一条；命中后不再请求模型。\n", encoding="utf-8")
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return len(lines)
