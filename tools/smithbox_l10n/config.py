"""路径与本地配置。

配置文件放在项目根目录的 ``.l10n.json``（已 gitignore），只保存路径和少量参数。
API Key 放在同目录的 ``.env``（也已 gitignore），支持 ``LM_STUDIO_API_KEY``。
"""

import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / ".l10n.json"
ENV_PATH = PROJECT_ROOT / ".env"

_ENV_LOADED = False


def load_env():
    """把项目根目录 .env 里的 KEY=VALUE 写入环境变量（不覆盖已有值）。"""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    if not ENV_PATH.exists():
        return
    try:
        text = ENV_PATH.read_text(encoding="utf-8-sig")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)

DEFAULT_INSTALL = r"d:\v\法环\Smithbox\Smithbox-3.0.0"

_LANGUAGE_FIELDS = (
    "id", "code", "name", "label", "native_name", "folder", "enum_name",
    "prompt_name", "culture", "script",
)
_LANGUAGE_ROWS = (
    ("SimplifiedChinese", "zh-CN", "Chinese", "中文", "简体中文", "Chinese", "Chinese", "Simplified Chinese", "zh", "cjk"),
    ("TraditionalChinese", "zh-TW", "Traditional Chinese", "繁体中文", "繁體中文", "Traditional Chinese", "TraditionalChinese", "Traditional Chinese", "zh-TW", "cjk"),
    ("Japanese", "ja-JP", "Japanese", "日文", "日本語", "Japanese", "Japanese", "Japanese", "ja", "japanese"),
    ("Korean", "ko-KR", "Korean", "韩文", "한국어", "Korean", "Korean", "Korean", "ko", "korean"),
    ("French", "fr-FR", "French", "法文", "Français", "French", "French", "French", "fr", "latin"),
    ("German", "de-DE", "German", "德文", "Deutsch", "German", "German", "German", "de", "latin"),
    ("Italian", "it-IT", "Italian", "意大利文", "Italiano", "Italian", "Italian", "Italian", "it", "latin"),
    ("Spanish", "es-ES", "Spanish", "西班牙文", "Español", "Spanish", "Spanish", "Spanish", "es", "latin"),
    ("SpanishLatin", "es-419", "Spanish (Latin)", "西班牙文（拉丁）", "Español latinoamericano", "Spanish (Latin)", "SpanishLatin", "Latin American Spanish", "es-419", "latin"),
    ("SpanishNeutral", "es-NEUTRAL", "Spanish (Neutral)", "西班牙文（中性）", "Español neutro", "Spanish (Neutral)", "SpanishNeutral", "Neutral Spanish", "es", "latin"),
    ("Polish", "pl-PL", "Polish", "波兰文", "Polski", "Polish", "Polish", "Polish", "pl", "latin"),
    ("Russian", "ru-RU", "Russian", "俄文", "Русский", "Russian", "Russian", "Russian", "ru", "cyrillic"),
    ("Portuguese", "pt-PT", "Portuguese", "葡萄牙文", "Português", "Portuguese", "Portuguese", "Portuguese", "pt", "latin"),
    ("PortugueseLatin", "pt-BR", "Portuguese (Latin)", "葡萄牙文（拉丁）", "Português latino-americano", "Portuguese (Latin)", "PortugueseLatin", "Latin American Portuguese", "pt-BR", "latin"),
    ("Thai", "th-TH", "Thai", "泰文", "ไทย", "Thai", "Thai", "Thai", "th", "thai"),
    ("Arabic", "ar-SA", "Arabic", "阿拉伯文", "العربية", "Arabic", "Arabic", "Arabic", "ar", "arabic"),
    ("Danish", "da-DK", "Danish", "丹麦文", "Dansk", "Danish", "Danish", "Danish", "da", "latin"),
    ("Finnish", "fi-FI", "Finnish", "芬兰文", "Suomi", "Finnish", "Finnish", "Finnish", "fi", "latin"),
    ("Dutch", "nl-NL", "Dutch", "荷兰文", "Nederlands", "Dutch", "Dutch", "Dutch", "nl", "latin"),
    ("Norwegian", "nb-NO", "Norwegian", "挪威文", "Norsk", "Norwegian", "Norwegian", "Norwegian", "nb", "latin"),
    ("Swedish", "sv-SE", "Swedish", "瑞典文", "Svenska", "Swedish", "Swedish", "Swedish", "sv", "latin"),
    ("Turkish", "tr-TR", "Turkish", "土耳其文", "Türkçe", "Turkish", "Turkish", "Turkish", "tr", "latin"),
)
LANGUAGES = {
    row[0]: dict(zip(_LANGUAGE_FIELDS, row))
    for row in _LANGUAGE_ROWS
}


def get_language(value=None):
    if isinstance(value, dict):
        value = value.get("target_language") or value.get("id")
    language_id = value or "SimplifiedChinese"
    if language_id not in LANGUAGES:
        raise ValueError("不支持的翻译目标语言：%s" % language_id)
    language = dict(LANGUAGES[language_id])
    language["param_key"] = "PARAM_Language_" + language_id
    system_suffix = "Chinese" if language_id == "SimplifiedChinese" else language_id
    language["system_key"] = "SYS_Language_" + system_suffix
    return language


DEFAULTS = {
    "install_root": DEFAULT_INSTALL,
    # Smithbox 项目目录（含 project.json 的那一层），项目级别名部署到这里。
    "project_root": "",
    "model": "hy-mt2-1.8b",
    "base_url": "http://127.0.0.1:1234",
    "timeout": 90,
    "chunk_chars": 900,
    "max_output_tokens": 1024,
    "shard_size": 50,
    "max_consecutive_failures": 10,
    "package_version": "3.0.0",
    "language": "zh-CN",
    "target_language": "SimplifiedChinese",
    # 严格索引模式：索引未收录的多词专名不送模型，交人工确认。
    "index_strict": True,
    "qa_rounds": 5,
    "qa_per_group": 4,
}


def load_config():
    data = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            stored = {}
        for key, value in stored.items():
            if isinstance(value, (str, int, float, bool)) and value is not None:
                data[key] = value
    return data


def save_config(patch):
    data = load_config()
    if "target_language" in patch:
        get_language(patch["target_language"])
    for key, value in patch.items():
        if key in DEFAULTS and isinstance(value, (str, int, float, bool)):
            data[key] = value
    CONFIG_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return data


class Roots(object):
    """集中解析各类资源的中英文路径。"""

    def __init__(self, config=None):
        self.config = config or load_config()
        self.language = get_language(self.config.get("target_language"))
        self.project = PROJECT_ROOT
        self.assets = PROJECT_ROOT / "Assets"
        self.install = Path(os.path.expandvars(str(self.config["install_root"]))).expanduser()
        self.install_assets = self.install / "Assets"

    # 目标语言写入 project，英文原文从 install 读取
    def target_dir(self, category):
        folder = self.language["folder"]
        return {
            "ui": self.assets / "Localization" / folder,
            "annotation": self.assets / "PARAM" / "ER" / "Param Annotations" / folder,
            "enum": self.assets / "PARAM" / "ER" / "Param Enums",
            "rownames": self.assets / "PARAM" / "ER" / "Param Row Names" / folder,
            "param_category": self.assets / "PARAM" / "ER" / "Param Categories",
            "gparam_annotation": self.assets / "GPARAM" / "ER" / "Gparam Annotations" / folder,
            "gparam_enum": self.assets / "GPARAM" / "ER" / "Gparam Enums",
            "tae_annotation": self.assets / "TAE" / "ER" / "Annotations" / folder,
            "tae_enum": self.assets / "TAE" / "ER" / "Enums",
        }[category]

    def en_dir(self, category):
        return {
            "ui": self.install_assets / "Localization" / "English",
            "annotation": self.install_assets / "PARAM" / "ER" / "Param Annotations" / "English",
            "enum": self.install_assets / "PARAM" / "ER" / "Param Enums",
            "rownames": self.install_assets / "PARAM" / "ER" / "Param Row Names" / "English",
            "param_category": self.install_assets / "PARAM" / "ER" / "Param Categories",
            "gparam_annotation": self.install_assets / "GPARAM" / "ER" / "Gparam Annotations" / "English",
            "gparam_enum": self.install_assets / "GPARAM" / "ER" / "Gparam Enums",
            "tae_annotation": self.install_assets / "TAE" / "ER" / "Annotations" / "English",
            "tae_enum": self.install_assets / "TAE" / "ER" / "Enums",
        }[category]

    # 运行产物
    @property
    def work(self):
        return self.project / "work"

    @property
    def reports(self):
        return self.project / "reports"

    @property
    def exports(self):
        return self.reports / "exports"

    @property
    def dist(self):
        return self.project / "dist"

    @property
    def backup_root(self):
        return self.project / "migration-backups"

    @property
    def baseline_path(self):
        return self.work / "state" / "baseline.json"

    def exists(self):
        return self.assets.is_dir() and self.en_dir("ui").is_dir()

    def problems(self):
        issues = []
        if not self.assets.is_dir():
            issues.append("找不到工作副本目录：%s" % self.assets)
        if not self.install.is_dir():
            issues.append("找不到 Smithbox 安装目录：%s" % self.install)
        elif not self.en_dir("ui").is_dir():
            issues.append("安装目录缺少英文界面资源：%s" % self.en_dir("ui"))
        return issues
