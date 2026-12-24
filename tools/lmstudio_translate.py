import argparse
import json
import logging
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
TEMP_DIR = Path(os.environ.get("TEMP", str(SCRIPT_DIR)))
DEFAULT_MAPPING = TEMP_DIR / "smithbox_remaining_deduped.json"
DEFAULT_XLSX = PROJECT_DIR / "reports" / "Smithbox_3.0.0_待翻译索引.xlsx"
DEFAULT_RUN_DIR = PROJECT_DIR / "work" / "main"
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


class FatalError(RuntimeError):
    pass


def now_text():
    return datetime.now().isoformat(timespec="seconds")


def tokens(text):
    return Counter(PLACEHOLDER.findall(text or "") + PRINTF.findall(text or ""))


def append_jsonl(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_jsonl(path):
    if not path.exists():
        return []
    lines = [line for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    records = []
    for index, line in enumerate(lines):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                valid_text = "\n".join(lines[:index])
                path.write_text(valid_text + ("\n" if valid_text else ""), encoding="utf-8", newline="\n")
                break
            raise
    return records


def write_json_atomic(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    try:
        os.replace(temporary, path)
    except PermissionError:
        # 部分环境会短暂锁定临时文件，直接覆盖状态文件即可，内容本身已完成写入。
        path.write_text(text, encoding="utf-8")
        try:
            temporary.unlink()
        except OSError:
            pass


def make_logger(run_dir):
    run_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("lmstudio-translate-" + str(time.time_ns()))
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(run_dir / "run.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)
    return logger


def api_headers():
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("LM_STUDIO_API_KEY", "")
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    return headers


def list_models(base_url, timeout):
    request = urllib.request.Request(base_url.rstrip("/") + "/v1/models", headers=api_headers())
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    return [item["id"] for item in data.get("data", [])]


def clean_translation(text):
    text = text.strip()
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


def request_piece(args, source):
    match = re.fullmatch(r"(\s*)(.*?)(\s*)", source, re.DOTALL)
    leading, core, trailing = match.groups()
    if not core:
        return source, {"prompt_tokens": 0, "completion_tokens": 0}, False
    max_tokens = min(args.max_output_tokens, max(96, int(len(core) * 1.8) + 64))
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *FEWSHOT, {"role": "user", "content": core}]
    payload = {
        "model": args.model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    request = urllib.request.Request(
        args.base_url.rstrip("/") + "/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=api_headers(),
    )
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:500]
        if exc.code in (401, 403, 404):
            raise FatalError(f"HTTP {exc.code}：{body}") from exc
        raise RuntimeError(f"HTTP {exc.code}：{body}") from exc
    choice = data["choices"][0]
    if choice.get("finish_reason") == "length":
        raise ValueError("输出达到 max_tokens，为避免截断已跳过")
    target = normalize_terms(core, clean_translation(choice["message"].get("content", "")))
    target = leading + target + trailing
    validate_text(source, target)
    usage = data.get("usage", {})
    review = bool(re.search(r"[A-Za-z]", core)) and not CJK.search(target)
    return target, {
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
    }, review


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


def normalize_enum_prefix(source, target, category):
    if category != "PARAM_ENUM":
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


def translate_master(args, master):
    output = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    needs_review = False
    for kind, value in split_source(master["source"], args.chunk_chars):
        if kind == "fixed":
            output.append(value)
            continue
        translated, piece_usage, review = request_piece(args, value)
        output.append(translated)
        usage["prompt_tokens"] += piece_usage["prompt_tokens"]
        usage["completion_tokens"] += piece_usage["completion_tokens"]
        needs_review = needs_review or review
    target = normalize_enum_prefix(master["source"], "".join(output), master["category"])
    validate_text(master["source"], target)
    return target, usage, needs_review


def style_result_sheet(sheet, widths):
    fill = PatternFill("solid", fgColor="4472C4")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


def update_workbook(args, masters, completed, skipped, logger):
    if args.no_xlsx:
        return
    path = args.xlsx
    backup = args.run_dir / "workbook.before.xlsx"
    if not backup.exists():
        shutil.copy2(path, backup)
    workbook = load_workbook(path)
    pending_sheet = workbook["待翻译"]
    done_ids = set(completed) | set(skipped)
    for row in range(pending_sheet.max_row, 1, -1):
        if pending_sheet.cell(row, 1).value in done_ids:
            pending_sheet.delete_rows(row)

    for name in ("翻译结果", "跳过清单"):
        if name in workbook.sheetnames:
            workbook.remove(workbook[name])
    result_sheet = workbook.create_sheet("翻译结果", 2)
    result_sheet.append(["翻译ID", "分类", "英文原文", "中文译文", "重复位置数", "Prompt tokens", "Completion tokens", "需复核"])
    for index in sorted(completed):
        record = completed[index]
        master = masters[index]
        result_sheet.append([
            index, master["category"], master["source"], record["target"], len(master["indexes"]),
            record["usage"]["prompt_tokens"], record["usage"]["completion_tokens"],
            "是" if record.get("needs_review") else "",
        ])
    style_result_sheet(result_sheet, [12, 22, 75, 75, 14, 16, 18, 12])

    if skipped:
        skipped_sheet = workbook.create_sheet("跳过清单", 3)
        skipped_sheet.append(["翻译ID", "分类", "英文原文", "跳过原因", "时间"])
        for index in sorted(skipped):
            record = skipped[index]
            master = masters[index]
            skipped_sheet.append([index, master["category"], master["source"], record["error"], record["time"]])
        style_result_sheet(skipped_sheet, [12, 22, 85, 55, 24])

    temporary = path.with_name(path.stem + ".lmstudio.tmp.xlsx")
    try:
        workbook.save(temporary)
        os.replace(temporary, path)
        logger.info("工作簿已更新：完成 %d，跳过 %d，待处理 %d", len(completed), len(skipped), pending_sheet.max_row - 1)
    except (PermissionError, OSError) as exc:
        logger.warning("工作簿暂时无法写入，JSONL 进度不受影响：%s", exc)


def run(args):
    logger = make_logger(args.run_dir)
    mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
    master_list = mapping["masters"]
    masters = {item["id"]: item for item in master_list}
    completed = {}
    for record in load_jsonl(args.run_dir / "translations.jsonl"):
        completed[record["id"]] = record
    skipped = {}
    for record in load_jsonl(args.run_dir / "skipped.jsonl"):
        if record["id"] not in completed:
            skipped[record["id"]] = record
    for index, record in completed.items():
        if masters[index]["source"] != record["source"]:
            raise ValueError(f"已有译文与当前映射不一致：ID {index}")

    models = list_models(args.base_url, min(args.timeout, 30))
    logger.info("LM Studio 可用模型：%s", ", ".join(models))
    if args.model not in models:
        raise FatalError(f"找不到模型 {args.model}")
    if args.check:
        logger.info("连通性检查通过，选定模型：%s", args.model)
        return 0

    todo = [item for item in master_list if item["id"] not in completed and (args.retry_skipped or item["id"] not in skipped)]
    if args.ids:
        selected = {int(value) for value in args.ids.split(",")}
        todo = [item for item in todo if item["id"] in selected]
    if args.limit is not None:
        todo = todo[:args.limit]
    logger.info("开始运行：模型=%s，本轮=%d，历史完成=%d，历史跳过=%d", args.model, len(todo), len(completed), len(skipped))
    if completed or skipped:
        update_workbook(args, masters, completed, skipped, logger)

    prompt_tokens = sum(record["usage"]["prompt_tokens"] for record in completed.values())
    completion_tokens = sum(record["usage"]["completion_tokens"] for record in completed.values())
    consecutive_failures = 0
    exit_code = 0
    state_path = args.run_dir / "state.json"

    def save_state(current=None):
        write_json_atomic(state_path, {
            "time": now_text(),
            "model": args.model,
            "total_masters": len(master_list),
            "completed": len(completed),
            "skipped": len(skipped),
            "unattempted": len(master_list) - len(completed) - len(skipped),
            "current_id": current,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        })

    save_state()
    for processed, master in enumerate(todo, 1):
        index = master["id"]
        started = time.monotonic()
        save_state(index)
        try:
            target, usage, needs_review = translate_master(args, master)
        except FatalError as exc:
            logger.error("致命错误，保留剩余条目并停止：%s", exc)
            exit_code = 2
            break
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:1000]
            record = {
                "id": index, "category": master["category"], "source": master["source"],
                "error": error, "time": now_text(), "elapsed": round(time.monotonic() - started, 3),
            }
            append_jsonl(args.run_dir / "skipped.jsonl", record)
            skipped[index] = record
            consecutive_failures += 1
            logger.warning("跳过 ID %d（%d/%d）：%s", index, processed, len(todo), error)
        else:
            record = {
                "id": index, "category": master["category"], "source": master["source"],
                "target": target, "usage": usage, "needs_review": needs_review,
                "elapsed": round(time.monotonic() - started, 3), "time": now_text(),
            }
            append_jsonl(args.run_dir / "translations.jsonl", record)
            completed[index] = record
            skipped.pop(index, None)
            prompt_tokens += usage["prompt_tokens"]
            completion_tokens += usage["completion_tokens"]
            consecutive_failures = 0
            logger.info(
                "完成 ID %d（%d/%d）%.2fs，tokens=%d/%d%s",
                index, processed, len(todo), record["elapsed"], usage["prompt_tokens"],
                usage["completion_tokens"], "，需复核" if needs_review else "",
            )
        if processed % args.shard_size == 0:
            save_state()
            update_workbook(args, masters, completed, skipped, logger)
        if consecutive_failures >= args.max_consecutive_failures:
            logger.error("连续失败 %d 条，已暂停；剩余条目保持未尝试", consecutive_failures)
            exit_code = 3
            break

    save_state()
    update_workbook(args, masters, completed, skipped, logger)
    logger.info(
        "本轮结束：总完成=%d，总跳过=%d，未尝试=%d，累计 tokens=%d（prompt=%d，completion=%d）",
        len(completed), len(skipped), len(master_list) - len(completed) - len(skipped),
        prompt_tokens + completion_tokens, prompt_tokens, completion_tokens,
    )
    return exit_code


def parse_args():
    parser = argparse.ArgumentParser(description="使用本地 LM Studio 翻译去重后的 Smithbox 待翻译索引")
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    parser.add_argument("--base-url", default="http://127.0.0.1:1234")
    parser.add_argument("--model", default="hy-mt2-1.8b")
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--chunk-chars", type=int, default=900)
    parser.add_argument("--shard-size", type=int, default=100)
    parser.add_argument("--max-output-tokens", type=int, default=1024)
    parser.add_argument("--max-consecutive-failures", type=int, default=10)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--ids", help="仅处理逗号分隔的翻译 ID")
    parser.add_argument("--retry-skipped", action="store_true")
    parser.add_argument("--no-xlsx", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.chunk_chars < 100 or args.shard_size < 1 or args.timeout <= 0:
        parser.error("chunk-chars 至少 100，shard-size 至少 1，timeout 必须大于 0")
    return args


if __name__ == "__main__":
    try:
        sys.exit(run(parse_args()))
    except KeyboardInterrupt:
        print("收到中断；已完成的 JSONL 记录可直接用于断点续跑。", file=sys.stderr)
        sys.exit(130)
