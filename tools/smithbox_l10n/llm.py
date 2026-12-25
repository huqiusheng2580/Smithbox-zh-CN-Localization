"""本地 LM Studio 翻译客户端：提示词、格式校验、请求重试。

提示词与校验规则是全项目唯一的定义处，旧的 lmstudio_translate.py 也从这里导入。
"""

import json
import os
import re
import urllib.error
import urllib.request
from collections import Counter

PLACEHOLDER = re.compile(r"\{[^{}\r\n]+\}")
PRINTF = re.compile(r"%(?:\d+\$)?[+-]?\d*(?:\.\d+)?[diufoxXeEfFgGsp%]")
CJK = re.compile(r"[\u3400-\u9fff]")
NUMBER_PREFIX = re.compile(r"^(\s*[+-]?\d+(?:\.\d+)?\s*:?)")
TARGET_NUMBER_PREFIX = re.compile(r"^(\s*[+-]?\d+(?:\.\d+)?\s*[:：]?)")

ENUM_CATEGORIES = ("enum", "gparam_enum", "tae_enum")

# 本地化风格约束：与 docs/localization-style.md 保持一致。
# 目的不是逐字对译，而是让玩家读到符合官方简中语气、术语统一的编辑器文本。
STYLE_RULES = (
    "【本地化风格】"
    "1. 这是游戏编辑器的界面与参数说明：界面标签用简短名词短语，不写“请”“您”“点击以”一类客套。"
    "2. 避免翻译腔：不用“被……所……”“进行……的操作”“对于……来说”，改成主动、直接的表达。"
    "3. 不用日常义替换游戏术语：Poise=韧性、Stamina=精力、Incantation=祷告、Ashes of War=战灰。"
    "4. 人名、地名、Boss、装备与战灰必须用官方简中译名；没有把握时保留英文原名，"
    "绝不自行音译、意译或拼接出一个新名字。"
    "5. 界面文本用中文全角标点；数字、ID、枚举前缀与冒号格式保持不变。"
    "6. 不补充原文没有的说明、括号注释、译者注，也不改写技术含义。"
)

SYSTEM_PROMPT = (
    "你是 Smithbox 与《艾尔登法环》参数编辑器的专业英译简中翻译器。"
    "只输出简体中文译文，不输出解释、引号或 Markdown。"
    "完整保留 {0} 等占位符、printf 标记、数字、ID、字段标识符及 SpEffect、HP、FP、FLVER、BLAS 等技术词。"
    "固定术语：Retail 指游戏原版，必须译为“原版”，禁止译为“零售”“零售价”或“原版价格”；"
    "Padding=填充；Unknown=未知；Unused=未使用；viewport=视口；map=地图；project=项目；"
    "collision=碰撞；Lever=拉杆；Examine=调查。不要增删技术含义。"
    "官方译名对照：Scadutree=幽影树，Blessing=庇佑，Perfume Bottle=调香瓶，"
    "Great Katana=大刀，Twinblade=双头剑，Greataxe=巨斧，Hammer=石槌，Heavy Spear=厚重矛，"
    "Scythe=大镰刀，Lantern=携带照明灯，Memory of Grace=赐福记忆，Golden Seed=黄金种子，"
    "Sacred Tear=圣杯露滴，Memory Stone=记忆石，Talisman=护符，Perfume=香水。"
    + STYLE_RULES
    + "方括号里的敌人、Boss、装备或地名必须翻译并保留方括号，例如 [Crab]=[螃蟹]；"
    "名称末尾单独出现的 -、... 等符号原样保留。"
)

FEWSHOT = [
    {"role": "user", "content": "Appears unused by the game. Retail: 0."},
    {"role": "assistant", "content": "游戏中似乎未使用。原版：0。"},
    {"role": "user", "content": "[Dragonlord Placidusax]"},
    {"role": "assistant", "content": "[龙王普拉顿桑克斯]"},
    {"role": "user", "content": "[Godskin Apostle]"},
    {"role": "assistant", "content": "[神皮使徒]"},
    {"role": "user", "content": "Cipher Pata -"},
    {"role": "assistant", "content": "密码帕塔 -"},
    {"role": "user", "content": "Tick to fork it: the copy gets its own MATBIN."},
    {"role": "assistant", "content": "勾选后创建分支：副本拥有独立的 MATBIN。"},
    {"role": "user", "content": "New Project"},
    {"role": "assistant", "content": "新建项目"},
    {"role": "user", "content": "Show the item lot references as aliases."},
    {"role": "assistant", "content": "将道具抽取引用显示为别名。"},
]


SCRIPT_PATTERNS = {
    "cjk": CJK,
    "japanese": re.compile(r"[\u3040-\u30ff\u3400-\u9fff]"),
    "korean": re.compile(r"[\uac00-\ud7af]"),
    "cyrillic": re.compile(r"[\u0400-\u04ff]"),
    "arabic": re.compile(r"[\u0600-\u06ff]"),
    "thai": re.compile(r"[\u0e00-\u0e7f]"),
}


def prompt_for(language):
    if language["id"] == "SimplifiedChinese":
        return SYSTEM_PROMPT, FEWSHOT
    name = language["prompt_name"]
    prompt = (
        "You are a professional translator for Smithbox and the Elden Ring parameter editor. "
        "Translate from English into %s. Output only the %s translation, with no explanations, "
        "quotes, or Markdown. Preserve all placeholders such as {0}, printf markers, numbers, IDs, "
        "field identifiers, and technical terms such as SpEffect, HP, FP, FLVER, and BLAS. "
        "Translate names inside square brackets and preserve the brackets. Preserve trailing dashes "
        "and ellipses. Do not add or remove technical meaning. "
        "Match the official game localization: keep UI labels short, avoid literal translationese "
        "and honorifics, use the established official terms, and never invent a localized proper "
        "noun - if a character or place name has no known official form, keep the English name."
        % (name, name)
    )
    return prompt, []


class FatalError(RuntimeError):
    pass


def tokens(text):
    return Counter(PLACEHOLDER.findall(text or "") + PRINTF.findall(text or ""))


def api_headers():
    from . import config

    config.load_env()
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("LM_STUDIO_API_KEY", "")
    if key:
        headers["Authorization"] = "Bearer " + key
    return headers


def clean_translation(text):
    text = (text or "").strip()
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    text = re.sub(r"^(?:译文|翻译结果|翻译)\s*[:：]\s*", "", text)
    return text


TERM_FIXES = (
    ("符文", "卢恩"),
    ("耐力", "精力"),
    ("人工智能", "AI"),
    ("灵魂召唤", "骨灰召唤"),
    ("毒症", "中毒"),
    ("猩红腐烂病", "猩红腐败"),
    ("未知之刃", "无形之刃"),
    ("greases", "油脂"),
    ("反暗光半径", "antiDarkSightRadius"),
    ("骑马 stagger", "骑马硬直"),
    ("去锯齿", "抗锯齿"),
    ("环境遮挡", "环境光遮蔽"),
    ("布莱德", "布莱泽"),
    ("雷纳拉", "蕾娜菈"),
    ("莫戈特", "蒙葛特"),
    ("拉达贡", "拉达冈"),
    ("玛丽卡", "玛莉卡"),
    ("玛莉卡股份", "玛莉卡楔石"),
    ("玛莉卡投币", "玛莉卡楔石"),
    ("玛莉卡的地标", "玛莉卡楔石"),
    ("战争灰烬", "战灰"),
    ("护身符", "护符"),
    ("护符袋", "护符皮袋"),
    ("幽灵马", "灵马"),
    ("手指切割器", "断指刀"),
    ("梅斯默", "梅瑟莫"),
    ("施魔者梅瑟莫", "穿刺者梅瑟莫"),
    ("埃德树", "黄金树"),
    ("诺克龙", "诺克隆恩"),
    ("黄金秩序", "黄金律法"),
    ("莫格温", "蒙格温"),
    ("拉亚卢卡里亚", "雷亚卢卡利亚"),
    ("斯卡杜特里", "幽影树"),
    ("幽影树祝福", "幽影树庇佑"),
    ("骨灰祝福", "骨灰庇佑"),
    ("受尊敬的骨灰庇佑", "受尊崇的骨灰庇佑"),
    ("受祝福的骨片", "祝福骨片"),
    ("幽影树的化身", "幽影树化身"),
    ("环境光遮挡", "环境光遮蔽"),
    ("神吞噬蛇", "噬神大蛇"),
    ("雷亚卡德王 of 亵渎", "“亵渎君王”拉卡德"),
    ("亵渎之主雷亚卡德", "“亵渎君王”拉卡德"),
    ("雷亚卡德", "拉卡德"),
    ("承诺的伴侣", "约定之王"),
    ("约定之王拉塔恩", "“约定之王”拉塔恩"),
    ("首领被击败", "击败首领"),
    ("布鲁姆", "泛光"),
    ("兽骨毒飞刀", "毒骨飞刀"),
    ("份额", "占比"),
    ("被击中时有机会继续滚动", "被击中时有几率向前翻滚"),
    ("死亡骑士", "死骑士"),
    ("投石机", "弩炮"),
    ("劳赫", "劳弗"),
    ("坟墓平原", "墓地平原"),
    ("无名陵墓", "无名灵庙"),
    ("陵墓", "灵庙"),
    ("西海德要塞", "海德要塞西边"),
    ("鳞片混种", "片鳞混种"),
    ("纹身", "刺青"),
    ("雷库森", "叛律者"),
    ("拉达恩", "拉塔恩"),
    ("拉塔恩，约定之王", "“约定之王”拉塔恩"),
    ("吞噬之神蛇", "噬神大蛇"),
    ("吞噬神蛇", "噬神大蛇"),
    ("里克德", "拉卡德"),
    ("瑞卡德", "拉卡德"),
    ("叛律者指头", "叛律指头"),
    ("叛律指幻影", "叛律指头幻影"),
    ("判律者", "叛律者"),
    ("抵抗者手指", "叛律指头"),
    ("拒绝者", "叛律者"),
    ("亨利克斯", "亨里克斯"),
    ("火山庄园", "火山官邸"),
    ("弩 弩炮", "弩炮"),
    ("弩炮 弩炮", "弩炮"),
    ("弩/弹弓", "弩/弩炮"),
    ("拉德汉", "拉塔恩"),
    ("拉雅·卢卡里亚", "雷亚卢卡利亚"),
    ("莱恩德尔", "罗德尔"),
    ("史托姆威尔", "史东薇尔"),
    ("哭泣半岛", "啜泣半岛"),
    ("巨人的山顶", "巨人山顶"),
    ("戈德里克", "葛瑞克"),
    ("幽影树步兵", "圣树步兵"),
    ("骨制弹弓箭矢", "骨制弩箭"),
    ("血骨弹弓", "血骨弩箭"),
    ("弹弓箭", "弩箭"),
    ("孤立商人", "隐者商人"),
    ("玛莱妮亚", "玛莲妮亚"),
    ("拉丹", "拉塔恩"),
    ("艾因塞尔", "安瑟尔"),
    ("戈弗雷", "葛孚雷"),
    ("凯利德", "盖利德"),
    ("阿尔图高原", "亚坛高原"),
    ("西奥弗拉", "希芙拉"),
    ("利姆格拉夫", "宁姆格福"),
    ("林格雷夫", "宁姆格福"),
    ("莉乌尼亚", "利耶尼亚"),
    ("拉妮", "菈妮"),
    ("兰妮", "菈妮"),
    ("灵魂灰烬", "骨灰"),
    ("蕾娜拉", "蕾娜菈"),
    ("猩红腐蚀", "猩红腐败"),
    ("护甲抗性百分比", "防御抗性百分比"),
    ("Poise - ", "韧性 - "),
    ("武器加成+", "武器上限+"),
    ("召唤标志", "召唤记号"),
    ("黑色关键词", "黑色暗语"),
    ("时间尺度", "时间倍率"),
    ("光线 marched", "光线步进"),
    ("佩林噪声", "柏林噪声"),
    ("湿效果", "潮湿效果"),
    ("电影对比度", "胶片对比度"),
    ("滚动中第", "抽取中第"),
    ("不会滚动", "不会被抽取"),
    ("风暴盾", "史东薇尔"),
    ("王家幽魂", "王室幽魂"),
    ("首领击败", "击败首领"),
    ("厄德树", "黄金树"),
    ("砍击", "斩击"),
    ("褪去旧贴花", "淡出旧贴花"),
    ("快速商品", "快速道具"),
    ("守护玩家", "防御中的玩家"),
    ("守护者会打破", "防御会被打破"),
    ("这个文件缺少什么变量", "缺少该变量时使用的值"),
    ("狂热游牧者", "发狂的游牧民"),
    ("堕落之徒", "腐败信徒"),
    ("悲叹监牢", "喟叹监牢"),
    ("南西海岸", "西南海岸"),
    ("格尔米尔山", "格密尔火山"),
    ("滚动中该行所有插槽", "该行所有被抽取插槽"),
    ("祭祀小枝", "牺牲细枝"),
    ("哀歌之面具", "喟叹者面具"),
    ("悲叹者的面具", "喟叹者面具"),
    ("岩石之心", "岩石心脏"),
    ("女祭司之心", "女巫心脏"),
    ("女祭司的心脏", "女巫心脏"),
    ("平民（罐子）", "平民（壶）"),
    ("商品栏", "道具栏"),
    ("阿尔图斯", "亚坛"),
    ("阿尔图", "亚坛"),
    ("恩典", "赐福"),
    ("巫术", "魔法"),
    ("优雅音效", "赐福音效"),
    ("卡里安", "卡利亚"),
    ("伤害：强韧", "伤害：韧性"),
    ("强韧度", "韧性"),
    ("魔法能力", "魔力"),
    ("闪电属性", "雷属性"),
    ("神圣属性", "圣属性"),
    ("火耐性", "火属性抗性"),
    ("拉乌基地", "劳弗基地"),
    ("拉乌古遗址", "劳弗古遗迹"),
    ("拉乌古代遗迹", "劳弗古代遗迹"),
    ("拉乌", "劳弗"),
    ("米莉森特", "米莉森"),
    ("布谷鸟骑士", "杜鹃骑士"),
    ("巨型蚂蚁", "巨蚁"),
    ("蔚蓝圣泪", "蓝秘密露滴"),
    ("蔚蓝隐藏露滴", "蓝秘密露滴"),
    ("神圣遮罩露滴碎片", "圣遮光露滴"),
    ("格米尔山", "格密尔火山"),
    ("幽火龙", "灵火龙"),
    ("墓园平原", "墓地平原"),
    ("塔unter", "嘲弄者"),
    ("弗ingerstone", "指岩"),
    ("Fingerstone", "指岩"),
    ("巫师墓穴", "墓地法师"),
    ("强韧", "韧性"),
    ("费尼斯通", "指岩"),
    ("芬格斯通", "指岩"),
    ("指石山", "指岩山丘"),
    ("指头石山", "指岩山丘"),
    ("幽影之景", "望影露台"),
    ("斯卡杜维尤", "望影露台"),
    ("指翼虫", "指虫"),
    ("锯齿峰", "尖刺山"),
    ("破解罐", "龟裂壶"),
    ("仪式罐", "仪式壶"),
    ("凯登剑士", "凯丹佣兵"),
    ("石头看门犬", "归树看门犬"),
    ("蔚蓝海岸", "青蓝海岸"),
    ("水晶人", "结晶人"),
    ("塞利亚", "瑟利亚"),
    ("黑刃族裔", "黑剑眷属"),
    ("兽性圣所", "野兽神殿"),
    ("骨灰召唤者蜗牛", "唤灵蜗牛"),
    ("燃烧教堂", "熏火教堂"),
    ("首都郊外", "王城外围"),
    ("凯斯特斯", "搏击手套"),
    ("梅利娜", "梅琳娜"),
    ("显示显示", "显示"),
    ("替换替换", "替换"),
    ("连接连接", "连接"),
    ("角色角色", "角色"),
    ("属性属性", "属性"),
    ("冲刺冲刺", "冲刺"),
    ("部分部分", "部分"),
    ("埃莱奥诺拉的双刃剑", "艾琉诺拉的双头刀"),
    ("霍拉赫·卢克斯的地球击者", "荷莱·露的撼地"),
    ("血猎者的脚步", "猎犬步法"),
    ("真空切片", "真空斩"),
    ("情报结晶体露滴", "智力瘤结晶露滴"),
    ("重型搏击手套", "厚重搏击手套"),
    ("哀悼者面具", "喟叹者面具"),
)


def normalize_terms(source, target):
    if re.search(r"\bRetail\b", source, re.IGNORECASE):
        for wrong in ("零售价格", "原版价格", "零售价", "原版价", "零售"):
            target = target.replace(wrong, "原版")
    for wrong, right in TERM_FIXES:
        if wrong not in target:
            continue
        # 先把已正确的词形保护起来，避免「潮湿效果」再被套成「潮潮湿效果」。
        target = target.replace(right, "\x00")
        target = target.replace(wrong, right)
        target = target.replace("\x00", right)
    return target


def validate_text(source, target):
    if not target.strip():
        raise ValueError("空译文")
    if tokens(source) != tokens(target):
        raise ValueError("占位符或 printf 标记不一致")
    if source.count("\n") != target.count("\n") or source.count("\r") != target.count("\r"):
        raise ValueError("换行数量不一致")


def normalize_enum_prefix(source, target, category):
    if category not in ENUM_CATEGORIES:
        return target
    source_match = NUMBER_PREFIX.match(source)
    if not source_match:
        return target
    target_match = TARGET_NUMBER_PREFIX.match(target)
    if target_match:
        source_number = source_match.group(1).strip().rstrip(":：").strip()
        target_number = target_match.group(1).strip().rstrip(":：").strip()
        if source_number == target_number:
            return source_match.group(1) + target[target_match.end():]
    raise ValueError("枚举数字前缀不一致")


def split_long_line(line, limit):
    while len(line) > limit:
        window = line[:limit + 1]
        sentence_breaks = list(re.finditer(r"(?<=[.!?;])\s+", window))
        if sentence_breaks and sentence_breaks[-1].start() >= limit * 0.45:
            separator = sentence_breaks[-1]
            yield line[:separator.start()], separator.group()
            line = line[separator.end():]
            continue
        cut = window.rfind(" ")
        if cut >= limit * 0.45:
            yield line[:cut], " "
            line = line[cut + 1:]
            continue
        cut = limit
        open_brace = line.rfind("{", 0, cut)
        close_brace = line.rfind("}", 0, cut)
        if open_brace > close_brace and open_brace > 0:
            cut = open_brace
        yield line[:cut], ""
        line = line[cut:]
    if line:
        yield line, ""


def split_source(source, limit):
    for part in re.split(r"(\r\n|\r|\n)", source):
        if part in ("\r\n", "\r", "\n"):
            yield "fixed", part
        elif part:
            for piece, separator in split_long_line(part, limit):
                yield "text", piece
                if separator:
                    yield "fixed", separator


class Client(object):
    def __init__(self, base_url, model, timeout=90, max_output_tokens=1024, chunk_chars=900,
                 language=None, glossary=None):
        from . import config

        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self.chunk_chars = chunk_chars
        self.language = config.get_language(language)
        self.system_prompt, self.fewshot = prompt_for(self.language)
        # 索引词条：原文里出现的专名会作为强制术语附在系统提示后，避免模型另造译名。
        self.glossary = {}
        if glossary:
            from . import glossary as glossary_mod

            self.glossary = glossary_mod.hint_index(glossary)

    def _system_for(self, source):
        if not self.glossary or self.language["id"] != "SimplifiedChinese":
            return self.system_prompt
        from . import glossary

        hits = glossary.hints_from(self.glossary, source)
        if not hits:
            return self.system_prompt
        pairs = "；".join("%s=%s" % (key, value) for key, value in hits)
        return self.system_prompt + "\n本次原文命中术语索引，必须照此翻译：" + pairs + "。"

    def list_models(self):
        request = urllib.request.Request(self.base_url + "/v1/models", headers=api_headers())
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)
        return [item["id"] for item in data.get("data", [])]

    def _request_piece(self, source):
        match = re.fullmatch(r"(\s*)(.*?)(\s*)", source, re.DOTALL)
        leading, core, trailing = match.groups()
        if not core:
            return source, {"prompt_tokens": 0, "completion_tokens": 0}, False
        max_tokens = min(self.max_output_tokens, max(96, int(len(core) * 1.8) + 64))
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": self._system_for(core)}, *self.fewshot,
                         {"role": "user", "content": core}],
            "temperature": 0,
            "max_tokens": max_tokens,
            "stream": False,
        }
        request = urllib.request.Request(
            self.base_url + "/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=api_headers(),
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:400]
            if exc.code in (401, 403, 404):
                raise FatalError("HTTP %s：%s" % (exc.code, body))
            raise RuntimeError("HTTP %s：%s" % (exc.code, body))
        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("输出达到 max_tokens，为避免截断已跳过")
        target = clean_translation(choice["message"].get("content", ""))
        if self.language["id"] == "SimplifiedChinese":
            target = normalize_terms(core, target)
        target = leading + target + trailing
        validate_text(source, target)
        usage = data.get("usage", {})
        script_pattern = SCRIPT_PATTERNS.get(self.language["script"])
        review = bool(re.search(r"[A-Za-z]", core)) and (
            (script_pattern is not None and not script_pattern.search(target))
            or (script_pattern is None and target.strip() == core.strip())
        )
        return target, {
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
        }, review

    def translate(self, source, category):
        """返回 (译文, usage, 是否需复核)。"""
        pieces = []
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        review = False
        for kind, value in split_source(source, self.chunk_chars):
            if kind == "fixed":
                pieces.append(value)
                continue
            translated, piece_usage, piece_review = self._request_piece(value)
            pieces.append(translated)
            usage["prompt_tokens"] += piece_usage["prompt_tokens"]
            usage["completion_tokens"] += piece_usage["completion_tokens"]
            review = review or piece_review
        target = normalize_enum_prefix(source, "".join(pieces), category)
        validate_text(source, target)
        return target, usage, review
