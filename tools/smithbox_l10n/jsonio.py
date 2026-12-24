"""JSON 读写：保留换行风格与结尾换行，尽量不制造无意义 diff。"""

import json
import os
from pathlib import Path

CRLF = "\r\n"
LF = "\n"


def read_raw(path):
    path = Path(path)
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    eol = CRLF if CRLF in text else LF
    trailing = text.endswith("\n")
    return text, {"eol": eol, "trailing": trailing, "bom": bom}


def load(path):
    """返回 (doc, meta)。"""
    text, meta = read_raw(path)
    return json.loads(text), meta


def dumps(doc, meta):
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    if meta.get("eol", LF) != LF:
        text = text.replace(LF, meta["eol"])
    if meta.get("trailing", True):
        text += meta["eol"]
    return text


def save(path, doc, meta, backup_dir=None):
    path = Path(path)
    text = dumps(doc, meta)
    if backup_dir is not None and path.exists():
        backup = Path(backup_dir) / path.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            backup.write_bytes(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with open(str(temporary), "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(str(temporary), str(path))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError:
        return default
