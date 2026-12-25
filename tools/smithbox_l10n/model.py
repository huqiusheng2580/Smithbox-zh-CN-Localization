"""多语言资源的结构模型：抽槽位、配对中英、补结构、过滤 mod 多余项。

各类资源的落盘形态不同，但都归结为「槽位」：
  ui               Key -> Entries[i].Text
  annotation       字段名 -> Name / Description（含参数级 Description）
  enum             选项 Key + 字段 -> Language=Chinese 的 Text（中英同文件）
  rownames         行 ID + 槽位序号 -> Entries[i].Entries[j]
  param_category   分类 Key -> DisplayNames 里目标语言的 Name（中英同文件）
  gparam_annotation 字段 ID -> Name / Description（含注解级 Name、Description）
  gparam_enum      同 enum，文件位于 GPARAM/ER/Gparam Enums
  tae_annotation   事件 ID + 字段名 -> Name / Description
  tae_enum         同 enum，文件位于 TAE/ER/Enums

槽位键（key）只依赖资源本身，不依赖数组下标，因此版本升级导致顺序变化时仍能配对。

同时也声明打包资源策略：只有官方原生多语言的资源才允许进入通用语言包，
项目级覆盖与替换式本地化资源即使已经翻译，也只能留在本机，不得混入 Release。
"""

import copy
import hashlib
import re
from collections import OrderedDict

CJK = re.compile(r"[\u3400-\u9fff]")
LATIN = re.compile(r"[A-Za-z]")
IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+$")

CATEGORY_META = OrderedDict((
    ("ui", {
        "label": "界面 UI",
        "desc": "Smithbox 界面文本，Localization/<目标语言>/*.json",
        "bilingual": False,
    }),
    ("annotation", {
        "label": "PARAM 注解",
        "desc": "参数与字段的注解，Param Annotations/<目标语言>/*.json",
        "bilingual": False,
    }),
    ("enum", {
        "label": "PARAM 枚举",
        "desc": "枚举名与选项名，Param Enums/*.json（中英同文件）",
        "bilingual": True,
    }),
    ("rownames", {
        "label": "PARAM 行名称",
        "desc": "参数行名称，Param Row Names/<目标语言>/*.json",
        "bilingual": False,
    }),
    ("param_category", {
        "label": "PARAM 分类",
        "desc": "参数分类显示名，Param Categories/*.json（中英同文件）",
        "bilingual": True,
    }),
    ("gparam_annotation", {
        "label": "GPARAM 注解",
        "desc": "GPARAM 注解，Gparam Annotations/<目标语言>/*.json",
        "bilingual": False,
    }),
    ("gparam_enum", {
        "label": "GPARAM 枚举",
        "desc": "GPARAM 枚举名与选项，Gparam Enums/*.json（中英同文件）",
        "bilingual": True,
    }),
    ("tae_annotation", {
        "label": "TAE 注解",
        "desc": "TAE 事件字段注解，TAE/ER/Annotations/<目标语言>/*.json",
        "bilingual": False,
    }),
    ("tae_enum", {
        "label": "TAE 枚举",
        "desc": "TAE 枚举名与选项，TAE/ER/Enums/*.json（中英同文件）",
        "bilingual": True,
    }),
))
CATEGORY_ORDER = list(CATEGORY_META)
ENUM_CATEGORIES = ("enum", "gparam_enum", "tae_enum")

# 明确不翻译的技术文本：调试菜单、开关状态、单字母等级、格式名与全大写缩写。
EXPLICIT_SKIP = {
    "ui": re.compile(
        r"^(?:[A-Z][A-Z0-9]{0,13}(?: [A-Z0-9]+)*|[+-][XYZ]|[XYZ]|x\{0\}|"
        r"\(NPC\)|while|else|switch|struct C)$"
    ),
    "enum": re.compile(r"^(?:NPC|L[123]|R[123])$"),
    "tae_enum": re.compile(r"^\d+\s*:\s*(?:SetBool32_.+|0x[0-9A-Fa-f]+|RefId\d+)$"),
    "rownames": re.compile(r"^(?:OFF|ON|NPC|[SABCDE]|Debug(?:Menu|Cam)[：:].*)$"),
    "annotation": re.compile(r"^NPC \[\d+\]$"),
}

# 精确匹配的不译文本：技术标识、快捷键、占位格式、产品名与链接。
EXPLICIT_SKIP_TEXTS = {
    "ui": frozenset((
        "ESD {0}",
        "{0} > {1} > ID {2}",
        "Safe3",
        "Ctrl+",
        "Shift+",
        "Alt+",
        "SpEffect {0}, {1}",
        "0x80",
        "%null%",
        "<NAME>",
        "<FIELD>",
        "assemDataID: {0}",
        "{0} ID={1} ({2})",
        "{0} ID",
        "OpenGL",
        "Smithbox",
        "vawser",
        "{0} x{1}",
        "SpeedTree",
        "LUT {0}",
        "https://soulsmodding.com/doku.php?id=smithbox",
        "https://github.com/vawser/Smithbox",
    )),
    "annotation": frozenset((
        "QWC ID",
        "GPARAM ID",
    )),
}

RESOURCE_POLICY = OrderedDict((
    ("OFFICIAL_MULTILANG", {
        "label": "官方原生多语言",
        "release": True,
        "paths": (
            "Localization/Languages.json",
            "Localization/English/System-Languages.json",
            "Localization/{folder}",
            "PARAM/Annotation Languages.json",
            "PARAM/ER/Row Import Languages.json",
            "PARAM/ER/Param Annotations/{folder}",
            "PARAM/ER/Param Enums",
            "PARAM/ER/Param Row Names/{folder}",
            "PARAM/ER/Param Categories",
            "GPARAM/Annotation Languages.json",
            "GPARAM/ER/Gparam Annotations/{folder}",
            "GPARAM/ER/Gparam Enums",
            "TAE/ER/Annotations/{folder}",
            "TAE/ER/Enums",
        ),
    }),
    ("PROJECT_ONLY", {
        "label": "项目级覆盖",
        "release": False,
        # Smithbox 读取项目级别名：<项目>/.smithbox/Assets/Aliases/*.json（不带游戏子目录）。
        "paths": (
            ".smithbox/Assets/Aliases",
        ),
    }),
    ("BASE_REPLACEMENT_ONLY", {
        "label": "替换式本地化",
        "release": False,
        "paths": (
            "Help",
            "FMG",
            "EMEVD",
            "ESD",
            "HAVOK",
            "MSB",
            "PARAM/ER/Graph Annotations",
        ),
    }),
))


def release_paths(language):
    """返回可进入通用 Release 的相对路径。

    ``{folder}`` 会替换成目标语言的资源目录名；英文的公共注册文件单独保留。
    """
    folder = language["folder"]
    result = []
    for policy in RESOURCE_POLICY.values():
        if not policy["release"]:
            continue
        result.extend(pattern.format(folder=folder) for pattern in policy["paths"])
    return result


def excluded_paths():
    """返回禁止进入通用 Release 的相对路径（项目级与替换式资源）。"""
    result = []
    for policy in RESOURCE_POLICY.values():
        if policy["release"]:
            continue
        result.extend(policy["paths"])
    return result


def project_paths(language=None):
    """返回项目级资源（PROJECT_ONLY）的相对路径，用于单独打成项目级包。

    这类资源没有官方多语言节点，只能覆盖本机工作区，因此与通用语言包分开发布。
    """
    folder = (language or {}).get("folder", "")
    result = []
    for name, policy in RESOURCE_POLICY.items():
        if name != "PROJECT_ONLY":
            continue
        result.extend(pattern.format(folder=folder) for pattern in policy["paths"])
    return result


def en_hash(text):
    return hashlib.md5((text or "").encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- 槽位抽取
def _ui_slots(doc):
    slots = OrderedDict()
    for index, entry in enumerate(doc.get("Entries") or []):
        key = entry.get("Key")
        if not key:
            continue
        slots[key] = {"ptr": ["Entries", index, "Text"], "text": entry.get("Text") or ""}
    return slots


def _named_slots(doc, id_key, top_props, sep=":"):
    slots = OrderedDict()
    for prop in top_props:
        if prop in doc:
            slots["@" + prop.lower()] = {"ptr": [prop], "text": doc.get(prop) or ""}
    for index, field in enumerate(doc.get("Fields") or []):
        name = field.get(id_key)
        if not name:
            continue
        for prop in ("Name", "Description"):
            if prop in field:
                slots["f%s%s%s%s" % (sep, name, sep, prop)] = {
                    "ptr": ["Fields", index, prop],
                    "text": field.get(prop) or "",
                }
    return slots


def _ann_slots(doc):
    # PARAM 注解的顶层 Name 是参数标识符，不翻译，只处理参数级 Description。
    return _named_slots(doc, "Field", ("Description",))


def _gpa_slots(doc):
    # GPARAM 注解的顶层 Name 是显示名，需要翻译；字段 ID 可能包含冒号，用竖线分隔。
    return _named_slots(doc, "ID", ("Name", "Description"), sep="|")


def _pc_slots(doc, language):
    slots = OrderedDict()
    for index, block in enumerate(doc.get("DisplayNames") or []):
        if block.get("Language") == language:
            slots["@name"] = {"ptr": ["DisplayNames", index, "Name"], "text": block.get("Name") or ""}
            break
    return slots


def _tae_slots(doc):
    slots = OrderedDict()
    for event_index, event in enumerate(doc.get("Events") or []):
        event_id = event.get("ID")
        if event_id is None:
            continue
        for field_index, field in enumerate(event.get("Fields") or []):
            name = field.get("Field")
            if not name:
                continue
            for prop in ("Name", "Description"):
                if prop in field:
                    slots["e:%s:%s:%s" % (event_id, name, prop)] = {
                        "ptr": ["Events", event_index, "Fields", field_index, prop],
                        "text": field.get(prop) or "",
                    }
    return slots


def _enum_slots(doc, language):
    slots = OrderedDict()
    for index, block in enumerate(doc.get("Names") or []):
        if block.get("Language") == language:
            slots["@name"] = {"ptr": ["Names", index, "Text"], "text": block.get("Text") or ""}
            break
    for index, option in enumerate(doc.get("Options") or []):
        option_key = option.get("Key")
        for field, tag in (("Names", "n"), ("Descriptions", "d")):
            for position, block in enumerate(option.get(field) or []):
                if block.get("Language") == language:
                    slots["o:%s:%s" % (option_key, tag)] = {
                        "ptr": ["Options", index, field, position, "Text"],
                        "text": block.get("Text") or "",
                    }
                    break
    return slots


def _rn_slots(doc):
    slots = OrderedDict()
    for index, row in enumerate(doc.get("Entries") or []):
        row_id = row.get("ID")
        for position, text in enumerate(row.get("Entries") or []):
            slots["r:%s:%d" % (row_id, position)] = {
                "ptr": ["Entries", index, "Entries", position],
                "text": text or "",
            }
    return slots


def target_slots(category, doc, target_language="Chinese"):
    if category in ENUM_CATEGORIES:
        return _enum_slots(doc, target_language)
    if category == "annotation":
        return _ann_slots(doc)
    if category == "gparam_annotation":
        return _gpa_slots(doc)
    if category == "param_category":
        return _pc_slots(doc, target_language)
    if category == "tae_annotation":
        return _tae_slots(doc)
    if category == "rownames":
        return _rn_slots(doc)
    return _ui_slots(doc)


def en_slots(category, doc):
    if category in ENUM_CATEGORIES:
        return _enum_slots(doc, "English")
    if category == "annotation":
        return _ann_slots(doc)
    if category == "gparam_annotation":
        return _gpa_slots(doc)
    if category == "param_category":
        return _pc_slots(doc, "English")
    if category == "tae_annotation":
        return _tae_slots(doc)
    if category == "rownames":
        return _rn_slots(doc)
    return _ui_slots(doc)


def collect(category, zh_doc, en_doc, target_language="Chinese"):
    """把一份中英文件配对成槽位列表。

    en_doc 为 None 表示英文侧没有对应文件（例如仅中文存在的界面文件），
    这类槽位标记为 orphan：不参与覆盖率统计，打包时也不会被剔除。
    """
    has_en = en_doc is not None
    en = en_slots(category, en_doc) if has_en else OrderedDict()
    zh = target_slots(category, zh_doc, target_language) if zh_doc is not None else OrderedDict()
    units = []
    for key, slot in en.items():
        mine = zh.get(key)
        units.append({
            "key": key,
            "en": slot["text"],
            "zh": mine["text"] if mine else "",
            "ptr": mine["ptr"] if mine else None,
        })
    for key, slot in zh.items():
        if key in en:
            continue
        unit = {"key": key, "en": "", "zh": slot["text"], "ptr": slot["ptr"]}
        if has_en:
            unit["extra"] = True
        else:
            unit["orphan"] = True
        units.append(unit)
    pattern = EXPLICIT_SKIP.get(category)
    texts = EXPLICIT_SKIP_TEXTS.get(category, ())
    if pattern or texts:
        for unit in units:
            if unit.get("extra") or unit.get("orphan"):
                continue
            source = (unit["en"] or "").strip()
            if (pattern and pattern.match(source)) or source in texts:
                unit["skip"] = True
    return units


def unit_status(unit):
    if unit.get("extra"):
        return "extra"
    if unit.get("orphan"):
        return "orphan"
    if unit.get("skip"):
        return "skip"
    source = (unit["en"] or "").strip()
    target = (unit["zh"] or "").strip()
    if not source:
        return "empty"
    if target and target != source:
        return "done"
    if not LATIN.search(source) and not CJK.search(source):
        return "skip"
    if IDENTIFIER.match(source):
        return "skip"
    return "missing"


def needs_translation(unit):
    return unit_status(unit) == "missing"


# ---------------------------------------------------------------- 写入
def _find_index(items, key_name, value):
    for index, item in enumerate(items or []):
        if item.get(key_name) == value:
            return index
    return -1


def set_text(category, doc, key, text, target_language="Chinese"):
    """按槽位键写入中文；结构不存在时返回 False。"""
    if category == "ui":
        index = _find_index(doc.get("Entries"), "Key", key)
        if index < 0:
            return False
        doc["Entries"][index]["Text"] = text
        return True

    if category == "annotation":
        if key == "@description":
            doc["Description"] = text
            return True
        parts = key.split(":", 2)
        if len(parts) != 3:
            return False
        _, name, prop = parts
        index = _find_index(doc.get("Fields"), "Field", name)
        if index < 0:
            return False
        doc["Fields"][index][prop] = text
        return True

    if category == "gparam_annotation":
        if key in ("@name", "@description"):
            doc["Name" if key == "@name" else "Description"] = text
            return True
        parts = key.split("|", 2)
        if len(parts) != 3:
            return False
        _, name, prop = parts
        index = _find_index(doc.get("Fields"), "ID", name)
        if index < 0:
            return False
        doc["Fields"][index][prop] = text
        return True

    if category == "param_category":
        if key != "@name":
            return False
        for block in doc.get("DisplayNames") or []:
            if block.get("Language") == target_language:
                block["Name"] = text
                return True
        return False

    if category == "tae_annotation":
        parts = key.split(":", 3)
        if len(parts) != 4:
            return False
        _, event_id, name, prop = parts
        event_id = int(event_id) if event_id.lstrip("-").isdigit() else event_id
        event_index = _find_index(doc.get("Events"), "ID", event_id)
        if event_index < 0:
            return False
        fields = doc["Events"][event_index].get("Fields") or []
        field_index = _find_index(fields, "Field", name)
        if field_index < 0:
            return False
        fields[field_index][prop] = text
        return True

    if category in ENUM_CATEGORIES:
        if key == "@name":
            for block in doc.get("Names") or []:
                if block.get("Language") == target_language:
                    block["Text"] = text
                    return True
            return False
        parts = key.split(":")
        if len(parts) != 3:
            return False
        _, option_key, tag = parts
        field = "Names" if tag == "n" else "Descriptions"
        index = _find_index(doc.get("Options"), "Key", option_key)
        if index < 0:
            return False
        for block in doc["Options"][index].get(field) or []:
            if block.get("Language") == target_language:
                block["Text"] = text
                return True
        return False

    if category == "rownames":
        parts = key.split(":")
        if len(parts) != 3:
            return False
        _, row_id, position = parts
        row_id = int(row_id) if row_id.lstrip("-").isdigit() else row_id
        position = int(position)
        index = _find_index(doc.get("Entries"), "ID", row_id)
        if index < 0:
            return False
        slots = doc["Entries"][index].get("Entries")
        if not isinstance(slots, list) or position >= len(slots):
            return False
        slots[position] = text
        return True

    return False


def normalize(category, zh_doc, en_doc, target_language="Chinese"):
    """把英文侧存在、中文侧缺失的结构补齐，返回新增槽位数量。

    只增不删；新结构直接带上英文原文，避免界面出现空白。
    """
    if en_doc is None or zh_doc is None:
        return 0
    added = 0

    if category == "ui":
        entries = zh_doc.setdefault("Entries", [])
        existing = {entry.get("Key") for entry in entries}
        for entry in en_doc.get("Entries") or []:
            key = entry.get("Key")
            if key and key not in existing:
                entries.append({"Key": key, "Text": entry.get("Text") or ""})
                existing.add(key)
                added += 1
        return added

    if category == "annotation":
        if "Description" in en_doc and "Description" not in zh_doc:
            zh_doc["Description"] = en_doc.get("Description") or ""
            added += 1
        fields = zh_doc.setdefault("Fields", [])
        existing = {field.get("Field") for field in fields}
        for field in en_doc.get("Fields") or []:
            name = field.get("Field")
            if name and name not in existing:
                fields.append(copy.deepcopy(field))
                existing.add(name)
                added += 1
            elif name:
                index = _find_index(fields, "Field", name)
                for prop in ("Name", "Description"):
                    if prop in field and prop not in fields[index]:
                        fields[index][prop] = field.get(prop) or ""
                        added += 1
        return added

    if category == "gparam_annotation":
        for prop in ("Name", "Description"):
            if prop in en_doc and prop not in zh_doc:
                zh_doc[prop] = en_doc.get(prop) or ""
                added += 1
        fields = zh_doc.setdefault("Fields", [])
        existing = {field.get("ID") for field in fields}
        for field in en_doc.get("Fields") or []:
            name = field.get("ID")
            if name and name not in existing:
                fields.append(copy.deepcopy(field))
                existing.add(name)
                added += 1
            elif name:
                index = _find_index(fields, "ID", name)
                for prop in ("Name", "Description"):
                    if prop in field and prop not in fields[index]:
                        fields[index][prop] = field.get(prop) or ""
                        added += 1
        return added

    if category == "param_category":
        blocks = zh_doc.setdefault("DisplayNames", [])
        if not any(block.get("Language") == target_language for block in blocks):
            source = ""
            for block in en_doc.get("DisplayNames") or []:
                if block.get("Language") == "English":
                    source = block.get("Name") or ""
                    break
            blocks.append({"Language": target_language, "Name": source})
            added += 1
        return added

    if category == "tae_annotation":
        events = zh_doc.setdefault("Events", [])
        existing = {event.get("ID"): event for event in events}
        for source_event in en_doc.get("Events") or []:
            event_id = source_event.get("ID")
            if event_id not in existing:
                events.append(copy.deepcopy(source_event))
                existing[event_id] = events[-1]
                added += 1
                continue
            target_event = existing[event_id]
            target_fields = target_event.setdefault("Fields", [])
            by_name = {field.get("Field"): field for field in target_fields}
            for field in source_event.get("Fields") or []:
                name = field.get("Field")
                if name not in by_name:
                    target_fields.append(copy.deepcopy(field))
                    by_name[name] = target_fields[-1]
                    added += 1
                else:
                    for prop in ("Name", "Description"):
                        if prop in field and prop not in by_name[name]:
                            by_name[name][prop] = field.get(prop) or ""
                            added += 1
        return added

    if category in ENUM_CATEGORIES:
        if not any(block.get("Language") == target_language for block in zh_doc.get("Names") or []):
            zh_doc.setdefault("Names", []).append({"Language": target_language, "Text": ""})
            added += 1
        options = zh_doc.setdefault("Options", [])
        existing = {option.get("Key") for option in options}
        for option in en_doc.get("Options") or []:
            option_key = option.get("Key")
            if option_key in existing:
                index = _find_index(options, "Key", option_key)
                for field in ("Names", "Descriptions"):
                    if not any(b.get("Language") == target_language for b in options[index].get(field) or []):
                        if option.get(field):
                            options[index].setdefault(field, []).append({"Language": target_language, "Text": ""})
                            added += 1
            elif option_key is not None:
                clone = copy.deepcopy(option)
                for field in ("Names", "Descriptions"):
                    if clone.get(field):
                        clone[field].append({"Language": target_language, "Text": ""})
                options.append(clone)
                existing.add(option_key)
                added += 1
        return added

    if category == "rownames":
        entries = zh_doc.setdefault("Entries", [])
        existing = {row.get("ID") for row in entries}
        for row in en_doc.get("Entries") or []:
            row_id = row.get("ID")
            slots = row.get("Entries") or []
            if row_id not in existing:
                entries.append({"ID": row_id, "Entries": list(slots)})
                existing.add(row_id)
                added += len(slots)
            else:
                index = _find_index(entries, "ID", row_id)
                mine = entries[index].setdefault("Entries", [])
                while len(mine) < len(slots):
                    mine.append(slots[len(mine)])
                    added += 1
        return added

    return 0


def filter_extra(category, zh_doc, en_doc):
    """删掉中文侧多出来的条目（mod 新增、英文侧不存在），返回删除数量。

    英文参照文件缺失时不处理，避免把整份文件清空。
    """
    if en_doc is None or zh_doc is None:
        return 0
    removed = 0

    if category == "ui":
        allowed = {entry.get("Key") for entry in en_doc.get("Entries") or []}
        kept = [entry for entry in zh_doc.get("Entries") or [] if entry.get("Key") in allowed]
        removed = len(zh_doc.get("Entries") or []) - len(kept)
        zh_doc["Entries"] = kept
        return removed

    if category == "annotation":
        allowed = {field.get("Field") for field in en_doc.get("Fields") or []}
        kept = [field for field in zh_doc.get("Fields") or [] if field.get("Field") in allowed]
        removed = len(zh_doc.get("Fields") or []) - len(kept)
        zh_doc["Fields"] = kept
        return removed

    if category == "gparam_annotation":
        allowed = {field.get("ID") for field in en_doc.get("Fields") or []}
        kept = [field for field in zh_doc.get("Fields") or [] if field.get("ID") in allowed]
        removed = len(zh_doc.get("Fields") or []) - len(kept)
        zh_doc["Fields"] = kept
        return removed

    if category == "param_category":
        # DisplayNames 是多语言注册表，其它语言节点必须保留，不做条目级清洗。
        return 0

    if category == "tae_annotation":
        allowed = {}
        for event in en_doc.get("Events") or []:
            allowed[event.get("ID")] = {field.get("Field") for field in event.get("Fields") or []}
        kept = []
        for event in zh_doc.get("Events") or []:
            event_id = event.get("ID")
            if event_id not in allowed:
                removed += 1
                continue
            fields = event.get("Fields") or []
            kept_fields = [field for field in fields if field.get("Field") in allowed[event_id]]
            removed += len(fields) - len(kept_fields)
            event["Fields"] = kept_fields
            kept.append(event)
        zh_doc["Events"] = kept
        return removed

    if category in ENUM_CATEGORIES:
        allowed = {option.get("Key") for option in en_doc.get("Options") or []}
        kept = [option for option in zh_doc.get("Options") or [] if option.get("Key") in allowed]
        removed = len(zh_doc.get("Options") or []) - len(kept)
        zh_doc["Options"] = kept
        return removed

    if category == "rownames":
        widths = {}
        en_rows = {}
        for row in en_doc.get("Entries") or []:
            widths[row.get("ID")] = len(row.get("Entries") or [])
            en_rows[row.get("ID")] = row.get("Entries") or []
        kept = []
        for row in zh_doc.get("Entries") or []:
            row_id = row.get("ID")
            if row_id not in widths:
                removed += 1
                continue
            slots = row.get("Entries") or []
            width = widths[row_id]
            if len(slots) > width:
                removed += len(slots) - width
                row["Entries"] = slots[:width]
            # 英文侧该槽位为空：原版没有名称，中文多出来的就是 mod 追加内容，一并清掉。
            source_slots = en_rows.get(row_id) or []
            for position, source in enumerate(source_slots):
                if position >= len(row["Entries"]):
                    break
                if not (source or "").strip() and (row["Entries"][position] or "").strip():
                    row["Entries"][position] = ""
                    removed += 1
            kept.append(row)
        zh_doc["Entries"] = kept
        return removed

    return 0


def skeleton(category, en_doc):
    """为新增文件生成中文侧骨架：结构照抄英文，文本留英文待译。"""
    return copy.deepcopy(en_doc)
