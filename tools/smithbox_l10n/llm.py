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
    "方括号里的敌人、Boss、装备或地名必须翻译并保留方括号，例如 [Crab]=[螃蟹]；"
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
        "and ellipses. Do not add or remove technical meaning." % (name, name)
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


def normalize_terms(source, target):
    if re.search(r"\bRetail\b", source, re.IGNORECASE):
        for wrong in ("零售价格", "原版价格", "零售价", "原版价", "零售"):
            target = target.replace(wrong, "原版")
    return target


def validate_text(source, target):
    if not target.strip():
        raise ValueError("空译文")
    if tokens(source) != tokens(target):
        raise ValueError("占位符或 printf 标记不一致")
    if source.count("\n") != target.count("\n") or source.count("\r") != target.count("\r"):
        raise ValueError("换行数量不一致")


def normalize_enum_prefix(source, target, category):
    if category != "enum":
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
                 language=None):
        from . import config

        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self.chunk_chars = chunk_chars
        self.language = config.get_language(language)
        self.system_prompt, self.fewshot = prompt_for(self.language)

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
            "messages": [{"role": "system", "content": self.system_prompt}, *self.fewshot,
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
