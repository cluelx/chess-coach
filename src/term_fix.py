"""Chess terminology correction for ASR subtitles.

Two layers, deliberately separated:

1. Lexicon layer (deterministic, always on). A curated table of homophone mishearings
   that only occur in chess speech (藍燈系統 -> 倫敦體系, 把巷走 -> 把象走, 七王 -> 棋王),
   plus coordinate normalisation (F4 -> f4). Regex-anchored context keeps ordinary words
   untouched: 巷 only becomes 象 when it sits in a move phrase, never in 小巷.

2. LLM layer (opt-in). Batches segments to the configured model (same provider switch as
   the rest of the app: CodeBuddy CLI or an OpenAI-compatible endpoint) and asks for the
   segments that still contain chess-term errors. Every proposal is validated before it is
   accepted -- id must exist, edit distance bounded, digit and Latin-letter counts preserved,
   script (traditional/simplified) preserved. Anything that looks like a rewrite is rejected
   and recorded, never silently applied.

The original transcript.json is never modified. Output goes to
data/term-fixes/<artifact_id>/ as transcript.corrected.json (same schema, plus per-segment
text_original), corrections.json (every accepted and rejected edit with its reason) and
report.md (human-readable diff).

CLI: python -m src.term_fix --intake <artifact-id> [--no-llm] [--script keep]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import json
import re
import time
from pathlib import Path

from . import paths

ROOT = paths.app_root()
INTAKE_DIR = paths.data_root() / "video-intake"
FIX_DIR = paths.data_root() / "term-fixes"

SCHEMA = "term-fix-v1"
ARTIFACT_ID_RE = re.compile(r"^[0-9a-f]{8,64}$")

# Traditional-only glyphs used to pick which variant of a term to write back.
HANT_MARKERS = set("會馬這來個為與學說時麼樣開對後車將點實習體動過還進邊關們發現問題應該"
                   "體系燈藍統輪書寫語讀認識讓給從頭東長門間問實際幾條邊總結準備錯誤")

# ---------------------------------------------------------------------------
# Lexicon. `pattern` is a regex with lookarounds so the surrounding word survives;
# `right` holds the traditional and simplified spelling of the replacement.
# `note` is what the model (and the report) sees as the justification.
# ---------------------------------------------------------------------------
LEXICON = [
    # --- openings and systems ------------------------------------------------
    {"id": "opening-london", "category": "opening",
     "pattern": r"藍燈系統|蓝灯系统|蘭燈系統|兰灯系统|倫登體系|伦登体系|輪敦體系|轮敦体系",
     "right": {"t": "倫敦體系", "s": "伦敦体系"},
     "note": "London System 的音译误写（藍燈系統 -> 倫敦體系）"},
    {"id": "opening-london-short", "category": "opening",
     "pattern": r"藍燈|蓝灯|蘭燈|兰灯",
     "right": {"t": "倫敦", "s": "伦敦"},
     "note": "London System 的简称被听成「藍燈」"},
    {"id": "opening-ruy", "category": "opening",
     "pattern": r"[羅罗]伊[·\s]?洛佩[茲兹斯]|洛伊洛佩[茲兹]|路易洛佩斯",
     "right": {"t": "西班牙開局", "s": "西班牙开局"},
     "note": "Ruy Lopez，中文通称西班牙开局"},
    {"id": "player-fischer", "category": "general",
     "pattern": r"爆[笔筆比][飞飛]射|鮑比[·\s]?菲舍爾|鲍比[·\s]?菲舍尔",
     "right": {"t": "鮑比·菲舍爾", "s": "鲍比·菲舍尔"},
     "note": "Bobby Fischer 的音译误写"},
    {"id": "player-ding", "category": "general",
     "pattern": r"丁[利里立][元原][卡卡]",
     "right": {"t": "丁立人、卡爾森", "s": "丁立人、卡尔森"},
     "note": "「丁立人、卡尔森」被连读成一个词"},
    {"id": "word-netclass", "category": "general",
     "pattern": r"开期(?=网课|課|课)",
     "right": {"t": "開局", "s": "开局"},
     "note": "「开局」被听成「开期」"},
    {"id": "opening-caro", "category": "opening",
     "pattern": r"卡羅康|卡罗康|卡羅-康恩|卡罗-康恩",
     "right": {"t": "卡羅-康", "s": "卡罗-康"},
     "note": "Caro-Kann 的缩写被听成康"},
    {"id": "opening-catalan", "category": "opening",
     "pattern": r"卡塔蘭|卡塔兰|卡特蘭開局|卡特兰开局",
     "right": {"t": "卡塔蘭開局", "s": "卡塔兰开局"},
     "note": "Catalan Opening"},
    {"id": "opening-nimzo", "category": "opening",
     "pattern": r"尼姆佐([^-\u4e00-\u9fff])", "right": {"t": "尼姆佐-印度", "s": "尼姆佐-印度"},
     "note": "Nimzo-Indian，常被截断成尼姆佐"},

    # --- pieces --------------------------------------------------------------
    {"id": "piece-xiang-xiang", "category": "piece",
     "pattern": r"(?<=把)巷(?=[走吃到在])|(?<=走)巷(?=[到在吃])|(?<=[黑白])格巷|巷(?=走|到|吃|換|换)"
                r"|(?<=出)巷|(?<=用)巷|巷(?=[種种走])",
     "right": {"t": "象", "s": "象"},
     "note": "「象」被听成「巷」（只在走子语境替换）"},
    {"id": "piece-xiang-xiang2", "category": "piece",
     "pattern": r"(?<=[是就把用走吃掉換换的個个出])像(?=[到走吃掉在])|(?<=把)像(?=[a-hA-H1-8])"
                r"|像(?=[a-hA-H][1-8])|(?<=的)像(?=[，。,、\s]|$)",
     "right": {"t": "象", "s": "象"},
     "note": "「象」被听成「像」"},
    {"id": "piece-xiang-box", "category": "piece",
     "pattern": r"(?<=把|走|用|出)箱|箱(?=[種种走吃到])",
     "right": {"t": "象", "s": "象"},
     "note": "「象」被听成「箱」"},
    {"id": "piece-xiang-dao", "category": "piece",
     "pattern": r"向道(?=[a-hA-H][1-8])|象道(?=[a-hA-H][1-8])",
     "right": {"t": "象到", "s": "象到"},
     "note": "「象到」被听成「向道」"},
    {"id": "piece-xiang-before-square", "category": "piece",
     "pattern": r"(?<!方)向(?=[a-hA-H][1-8])",
     "right": {"t": "象", "s": "象"},
     "note": "「象b5」被听成「向b5」（排除「方向」）"},
    {"id": "word-sacrifice", "category": "tactic",
     "pattern": r"棋兵",
     "right": {"t": "棄兵", "s": "弃兵"},
     "note": "「弃兵」被听成「棋兵」"},
    {"id": "word-qiwang", "category": "general",
     "pattern": r"七王(?=[卡也們们]|卡爾森|卡尔森)",
     "right": {"t": "棋王", "s": "棋王"},
     "note": "「棋王」被听成「七王」"},
    {"id": "word-qishou-qi", "category": "general",
     "pattern": r"旗手",
     "right": {"t": "棋手", "s": "棋手"},
     "note": "「棋手」被听成「旗手」"},
    {"id": "word-qishou-qi2", "category": "general",
     "pattern": r"(?<=方|的)起手(?![式布招法])",
     "right": {"t": "棋手", "s": "棋手"},
     "note": "「棋手」被听成「起手」"},

    # --- rules and vocabulary ------------------------------------------------
    {"id": "rule-castle-short", "category": "rule",
     "pattern": r"短衣[衛卫位]|短一位",
     "right": {"t": "短易位", "s": "短易位"},
     "note": "「短易位」被听成「短衣卫/短一位」"},
    {"id": "rule-castle-long", "category": "rule",
     "pattern": r"[長长]衣[衛卫位]|[長长]一位",
     "right": {"t": "長易位", "s": "长易位"},
     "note": "「长易位」被听成「长衣卫/长一位」"},
    {"id": "word-side-white", "category": "general",
     "pattern": r"白芳",
     "right": {"t": "白方", "s": "白方"},
     "note": "「白方」被听成「白芳」"},
    {"id": "word-side-black", "category": "general",
     "pattern": r"黑芳",
     "right": {"t": "黑方", "s": "黑方"},
     "note": "「黑方」被听成「黑芳」"},
    {"id": "word-slant", "category": "general",
     "pattern": r"鞋[线線]",
     "right": {"t": "斜線", "s": "斜线"},
     "note": "「斜线」被听成「鞋线」"},
    {"id": "word-exchange", "category": "tactic",
     "pattern": r"換電|换电|對換|对换",
     "right": {"t": "兌換", "s": "兑换"},
     "note": "「兑换」被听成「换电」"},
    {"id": "word-example", "category": "general",
     "pattern": r"(?<=那個|那个|這個|这个)粒子",
     "right": {"t": "例子", "s": "例子"},
     "note": "「例子」被听成「粒子」"},

    # --- chess vocabulary ----------------------------------------------------
    {"id": "word-qiLu", "category": "general",
     "pattern": r"起路(?=又|都|太|很|的)|(?<=的)起路",
     "right": {"t": "棋路", "s": "棋路"},
     "note": "「棋路」被听成「起路」"},
    {"id": "word-qiku", "category": "general",
     "pattern": r"(?<=開局|开局)機庫|(?<=開局|开局)机库",
     "right": {"t": "棋庫", "s": "棋库"},
     "note": "「棋库」被听成「机库」"},
    {"id": "word-qiyi", "category": "general",
     "pattern": r"提升奇异|奇异水平|奇異水平|提升奇異",
     "right": {"t": "棋藝", "s": "棋艺"},
     "note": "「棋艺」被听成「奇异」"},
    {"id": "word-sijiybei", "category": "general",
     "pattern": r"死計應備|死记应备|死記應備|死计应备",
     "right": {"t": "死記硬背", "s": "死记硬背"},
     "note": "「死记硬背」被听成「死计应备」"},
    {"id": "word-yidu", "category": "general",
     "pattern": r"(?<=簡單)一堵|(?<=简单)一堵|(?<=非常)一堵",
     "right": {"t": "易懂", "s": "易懂"},
     "note": "「易懂」被听成「一堵」"},
    {"id": "word-yinqi", "category": "general",
     "pattern": r"(?<=輕鬆)引起|(?<=轻松)引起",
     "right": {"t": "贏棋", "s": "赢棋"},
     "note": "「赢棋」被听成「引起」"},
    {"id": "word-yingbian", "category": "rule",
     "pattern": r"應便|应便",
     "right": {"t": "應變", "s": "应变"},
     "note": "「应变」被听成「应便」"},
    {"id": "word-guoLubing", "category": "rule",
     "pattern": r"吃過路兵|吃过路兵",
     "right": {"t": "吃過路兵", "s": "吃过路兵"},
     "note": "吃过路兵（en passant）"},
]
LEXICON = [t for t in LEXICON if t["id"] != "piece-mustang"]  # 占位条目不入库

COORD_RE = re.compile(r"(?<![A-Za-z0-9])([A-Ha-h])([1-8])(?![0-9A-Za-z])")
# 棋子名后面直接跟中文数字，多半是把坐标读成了数字（马一五 = 马e5），词典不处理，只提示。
RESIDUAL_RE = re.compile(r"[马馬象車车后後王兵][一二三四五六七八]")
CATEGORY_ZH = {"piece": "棋子名", "opening": "开局体系", "coordinate": "格子坐标",
               "tactic": "战术术语", "rule": "规则术语", "general": "棋类用词",
               "llm_review": "模型复核"}


class TermFixError(ValueError):
    """Caller-facing failure (bad id, missing transcript, no model credentials)."""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def detect_script(texts) -> str:
    """'t' if the transcript is mostly traditional, else 's'."""
    sample = "".join(texts)
    if not sample:
        return "s"
    hits = sum(1 for ch in sample if ch in HANT_MARKERS)
    return "t" if hits * 40 >= len(sample) else "s"


def _count_digits(text):
    return sum(ch.isdigit() for ch in text)


def _count_latin(text):
    return sum(("a" <= ch <= "z") or ("A" <= ch <= "Z") for ch in text)


def validate_edit(before: str, after: str, script: str) -> str | None:
    """Return a rejection reason, or None when the edit is a plausible term fix."""
    if not after or not after.strip():
        return "empty_text"
    if after == before:
        return "no_change"
    ratio = difflib.SequenceMatcher(None, before, after).ratio()
    if ratio < 0.55:
        return f"rewritten_too_much({ratio:.2f})"
    if abs(_count_digits(after) - _count_digits(before)) > 1:
        return "digit_count_changed"
    if abs(_count_latin(after) - _count_latin(before)) > max(2, _count_latin(before) // 2):
        return "latin_count_changed"
    guard = 0.6 if script == "t" else 0.5
    if script == "t":
        before_markers = sum(ch in HANT_MARKERS for ch in before)
        after_markers = sum(ch in HANT_MARKERS for ch in after)
        if before_markers and after_markers < before_markers * guard:
            return "script_flipped_to_simplified"
    if abs(len(after) - len(before)) > max(6, int(len(before) * 0.35)):
        return "length_changed_too_much"
    return None


def apply_lexicon(text: str, script: str):
    """Apply every matching lexicon rule to one segment. Returns (new_text, terms)."""
    terms = []
    for term in LEXICON:
        right = term["right"].get(script) or term["right"]["s"]
        def _sub(match, term=term, right=right):
            terms.append({"id": term["id"], "category": term["category"],
                          "wrong": match.group(0), "right": right, "note": term["note"]})
            return right
        text = re.sub(term["pattern"], _sub, text)
    # coordinate case normalisation, reported separately from terminology
    def _coord(match):
        if match.group(1).islower():
            return match.group(0)
        fixed = match.group(1).lower() + match.group(2)
        terms.append({"id": "coord-case", "category": "coordinate",
                      "wrong": match.group(0), "right": fixed, "note": "格子坐标统一小写"})
        return fixed
    text = COORD_RE.sub(_coord, text)
    return text, terms


def load_transcript(artifact_id: str):
    if not isinstance(artifact_id, str) or not ARTIFACT_ID_RE.match(artifact_id.strip()):
        raise TermFixError("artifact_id 需为 acquire_video_transcript 返回的媒体产物 ID")
    path = INTAKE_DIR / artifact_id.strip() / "transcript.json"
    if not path.is_file():
        raise TermFixError(f"该产物没有字幕：{path}；请先调用 acquire_video_transcript")
    return path, json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# LLM layer
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """你是国际象棋教程字幕的术语校对员。输入是一段中文语音识别（ASR）结果，可能混用繁体与简体，含同音误写。

只修正与国际象棋有关的术语错误，范围限定为：
- 棋子：马/象/车/后/王/兵（含繁體：馬/象/車/後/王/兵）
- 格子坐标：e4、c6、f4 这类小写字母+数字；中文数字读法（如「馬錫六」）改写成「马c6」
- 开局与体系名：伦敦体系、西班牙开局、西西里防御、后翼弃兵、意大利开局、卡罗-康、卡塔兰、尼姆佐-印度、王翼印度、格林菲尔德、法兰西防御
- 战术与规则术语：牵制、闪击、钉住、悬兵、通路兵、弱格、兵形、弃子、兑子、易位、吃过路兵、升变、将军、将死、逼和、重复局面
- 棋类泛指：棋手、棋王、棋谱、棋路、棋库、棋艺、背谱

严格禁止：
- 改标点、断句、语序、口语词（嗯、那么、就是说）
- 改写句子、补全原文没有的信息、润色表达
- 改动与国际象棋无关的普通词
- 统一繁简：原文是繁体就写繁体，原文是简体就写简体

输出 JSON：{"fixes":[{"id":"段ID","after":"修正后的完整段落文本","reason":"术语: 原词→正确词"}]}
只输出确实需要修改的段落；未修改的段落不要出现在 fixes 里。没有需要修改的就返回 {"fixes":[]}。"""


def _complete(system: str, user: str, max_tokens: int = 3000, timeout: int = 180) -> dict:
    """One JSON-mode model call, using whichever provider the app settings select."""
    import urllib.request
    from . import codebuddy, learning

    settings = learning.load_settings()
    provider = settings.get("provider", "codebuddy")
    if provider == "codebuddy":
        return codebuddy.request(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            model=settings.get("cli_model"), effort=settings.get("cli_effort"),
            max_turns=1, timeout=timeout)
    key = settings.get("api_key")
    if not key:
        raise TermFixError("未配置模型：请在设置页填写 API Key，或改用 --no-llm 仅跑词典")
    payload = {"model": settings.get("api_model"), "messages": [
        {"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"}, "max_tokens": max_tokens, "temperature": 0}
    request = urllib.request.Request(
        settings.get("api_base", "").rstrip("/") + "/chat/completions",
        json.dumps(payload).encode(), {"Authorization": "Bearer " + key,
                                       "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read(2_000_000))
    raw = body["choices"][0]["message"]["content"]
    try:
        return json.loads(raw)
    except ValueError:
        start = raw.find("{")
        return json.loads(raw[start:raw.rfind("}") + 1]) if start >= 0 else {}


def _batches(segments, max_chars=2600, max_items=40):
    batch, size = [], 0
    for seg in segments:
        length = len(seg["text"]) + 24
        if batch and (size + length > max_chars or len(batch) >= max_items):
            yield batch
            batch, size = [], 0
        batch.append(seg)
        size += length
    if batch:
        yield batch


def llm_review(segments, script, progress=None):
    """Ask the model for remaining term fixes. Returns (fixes, rejected, calls)."""
    fixes, rejected, calls = [], [], 0
    for batch in _batches(segments):
        payload = [{"id": s["id"], "text": s["text"]} for s in batch]
        user = ("以下是编号连续的字幕段落，逐段检查并按规则输出修正：\n"
                + json.dumps(payload, ensure_ascii=False))
        calls += 1
        try:
            answer = _complete(SYSTEM_PROMPT, user)
        except TermFixError:
            raise
        except Exception as exc:  # network / CLI / decode: keep lexicon results, report it
            text = f"{type(exc).__name__}: {exc}"
            rejected.append({"segment_id": None, "reason": f"llm_call_failed: {text}"})
            if any(key in text.lower() for key in ("login", "登录", "authentication", "api key", "未配置模型")):
                rejected.append({"segment_id": None, "reason": "llm_unavailable_stopped_early"})
                break
            continue
        proposals = answer.get("fixes") if isinstance(answer, dict) else None
        if not isinstance(proposals, list):
            rejected.append({"segment_id": None, "reason": "llm_output_not_a_fixes_list"})
            continue
        index = {s["id"]: s for s in batch}
        for item in proposals:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id", ""))
            after = item.get("after")
            source = index.get(sid)
            if source is None:
                rejected.append({"segment_id": sid, "reason": "unknown_segment_id"})
                continue
            if not isinstance(after, str):
                rejected.append({"segment_id": sid, "reason": "after_not_a_string"})
                continue
            reason = validate_edit(source["text"], after.strip(), script)
            if reason:
                rejected.append({"segment_id": sid, "reason": reason, "proposed": after[:200]})
                continue
            fixes.append({"segment_id": sid, "after": after.strip(),
                          "why": str(item.get("reason", ""))[:200]})
        if progress:
            progress(len(fixes), calls)
    return fixes, rejected, calls


# ---------------------------------------------------------------------------
# main entry point
# ---------------------------------------------------------------------------
def fix_terms(artifact_id: str, use_llm: bool = True, script: str = "keep",
              progress=None) -> dict:
    """Correct chess terminology in one artifact's subtitles. Returns a summary dict."""
    started = time.monotonic()
    artifact_id = (artifact_id or "").strip()
    path, transcript = load_transcript(artifact_id)
    segments = transcript.get("segments") or []
    if not segments:
        raise TermFixError("该字幕文件没有 segments，无法校对")

    chosen = detect_script(s["text"] for s in segments) if script == "keep" else (
        "t" if script == "traditional" else "s")

    # edition 1: lexicon only
    rule_state = {}
    for seg in segments:
        new_text, terms = apply_lexicon(seg["text"], chosen)
        if terms:
            rule_state[seg["id"]] = {"text": new_text, "terms": terms}

    # edition 2: model review on top of the lexicon result
    llm_fixes, rejected, calls = [], [], 0
    if use_llm:
        working = [{"id": s["id"], "text": rule_state.get(s["id"], {}).get("text", s["text"])}
                   for s in segments]
        llm_fixes, rejected, calls = llm_review(working, chosen, progress)

    accepted = {}
    for seg in segments:
        sid = seg["id"]
        base = seg["text"]
        entry = {"segment_id": sid, "start_s": seg.get("start_s"), "before": base,
                 "after": base, "source": None, "terms": [], "reason": ""}
        if sid in rule_state:
            entry["after"] = rule_state[sid]["text"]
            entry["source"] = "rule"
            entry["terms"] = rule_state[sid]["terms"]
            entry["reason"] = "；".join(f"{t['wrong']}→{t['right']}" for t in rule_state[sid]["terms"])
        accepted[sid] = entry
    for fix in llm_fixes:
        entry = accepted[fix["segment_id"]]
        if entry["source"] == "rule":
            entry["source"] = "rule+llm"
        else:
            entry["source"] = "llm"
        entry["after"] = fix["after"]
        entry["reason"] = (entry["reason"] + "；" if entry["reason"] else "") + fix["why"]

    edits = [e for e in accepted.values() if e["after"] != e["before"]]
    category_counts = {}
    for edit in edits:
        for term in edit["terms"]:
            category_counts[term["category"]] = category_counts.get(term["category"], 0) + 1
        if edit["source"] in ("llm", "rule+llm") and not edit["terms"]:
            category_counts["llm_review"] = category_counts.get("llm_review", 0) + 1

    # --- write artifacts -----------------------------------------------------
    out_dir = FIX_DIR / artifact_id
    out_dir.mkdir(parents=True, exist_ok=True)
    corrected = json.loads(json.dumps(transcript, ensure_ascii=False))
    changed = {e["segment_id"]: e for e in edits}
    for seg in corrected["segments"]:
        edit = changed.get(seg["id"])
        if edit:
            seg["text_original"] = seg["text"]
            seg["text"] = edit["after"]
    stats = {
        "segments": len(segments),
        "changed_segments": len(edits),
        "rule_segments": sum(1 for e in edits if e["source"] in ("rule", "rule+llm")),
        "llm_segments": sum(1 for e in edits if e["source"] in ("llm", "rule+llm")),
        "term_edits": sum(len(e["terms"]) for e in edits),
        "rejected": sum(1 for r in rejected if r.get("segment_id")),
        "llm_errors": sum(1 for r in rejected if not r.get("segment_id")),
        "llm_calls": calls,
        "by_category": category_counts,
        "script": chosen,
    }
    corrected["terms_fix"] = {
        "schema": SCHEMA, "applied_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "stats": stats, "note": "words 数组仍对应原始音频切分，未随 text 同步修正",
    }
    (out_dir / "transcript.corrected.json").write_text(
        json.dumps(corrected, ensure_ascii=False), encoding="utf-8")
    document = {
        "artifact_id": artifact_id, "schema": SCHEMA, "source_transcript": str(path),
        "created": _dt.datetime.now().isoformat(timespec="seconds"),
        "params": {"use_llm": use_llm, "script": script, "resolved_script": chosen},
        "stats": stats, "edits": edits, "rejected": rejected,
    }
    (out_dir / "corrections.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "report.md").write_text(render_report(artifact_id, transcript, edits, stats, rejected),
                                       encoding="utf-8")

    duration = round(time.monotonic() - started, 3)
    result = {
        "artifact_id": artifact_id, "stats": stats,
        "outputs": {"corrected": str(out_dir / "transcript.corrected.json"),
                    "corrections": str(out_dir / "corrections.json"),
                    "report": str(out_dir / "report.md")},
        "duration_s": duration,
        "warnings": build_warnings(stats, edits, rejected, use_llm),
    }
    return result


def build_warnings(stats, edits, rejected, use_llm):
    warnings = []
    failed_calls = sum(1 for r in rejected if str(r.get("reason", "")).startswith("llm_call_failed"))
    if not use_llm:
        warnings.append("仅运行词典层：只覆盖已知同音误写，未被词典命中的术语错误仍然存在")
    elif failed_calls:
        warnings.append(f"模型调用失败 {failed_calls} 批（多为未登录或未配置 API Key），结果仅含词典层；"
                        "未覆盖的术语错误仍然存在")
    elif stats["llm_calls"] == 0:
        warnings.append("未实际调用模型，结果等同词典层")
    if stats["rejected"]:
        warnings.append(f"{stats['rejected']} 条模型建议被校验拒绝（可能是改写整句或繁简翻转），已保留原文")
    if stats["changed_segments"] > stats["segments"] * 0.5:
        warnings.append("改动段落超过一半，建议抽样复核是否存在系统性误改")
    if not edits:
        warnings.append("没有命中任何术语错误：可能是该视频术语本来就正确，或词典未覆盖")
    warnings.append("words 时间戳仍对应原始音频，逐字时间未随修正同步")
    return warnings


def render_report(artifact_id, transcript, edits, stats, rejected):
    lines = [f"# 字幕术语校正报告 {artifact_id}", "",
             f"- 段落总数：{stats['segments']}",
             f"- 修正段落：{stats['changed_segments']}（词典 {stats['rule_segments']} / 模型 {stats['llm_segments']}）",
             f"- 术语条目：{stats['term_edits']}",
             f"- 被拒绝建议：{stats['rejected']}",
             f"- 用字：{'繁体' if stats['script'] == 't' else '简体'}", ""]
    if stats["by_category"]:
        lines.append("| 类别 | 次数 |")
        lines.append("|---|---|")
        for key, value in sorted(stats["by_category"].items(), key=lambda kv: -kv[1]):
            lines.append(f"| {CATEGORY_ZH.get(key, key)} | {value} |")
        lines.append("")
    lines += ["## 逐条修正", "", "| 段 | 时间 | 原文 | 修正后 | 依据 |", "|---|---|---|---|---|"]
    for edit in edits:
        start = edit.get("start_s") or 0
        stamp = f"{int(start // 60):02d}:{int(start % 60):02d}"
        before = edit["before"].replace("|", "\\|")
        after = edit["after"].replace("|", "\\|")
        reason = (edit["reason"] or "").replace("|", "\\|")
        lines.append(f"| {edit['segment_id']} | {stamp} | {before} | {after} | {edit['source']}：{reason} |")
    fixed_text = {e["segment_id"]: e["after"] for e in edits}
    residual = [(s["id"], fixed_text.get(s["id"], s.get("text", ""))) for s in transcript["segments"]
                if RESIDUAL_RE.search(fixed_text.get(s["id"], s.get("text", "")))]
    if residual:
        lines += ["", "## 规则未处理、建议模型或人工复核的段落", "",
                  "棋子名后面跟着中文数字，通常是把坐标读成了数字（如「马一五」= 马e5）。词典不做猜测。", "",
                  "| 段 | 文本 |", "|---|---|"]
        for sid, text in residual[:20]:
            lines.append(f"| {sid} | {text[:70].replace('|', chr(92) + '|')} |")
        if len(residual) > 20:
            lines.append(f"| … | 另有 {len(residual) - 20} 段 |")
    if rejected:
        lines += ["", "## 被拒绝的模型建议", "", "| 段 | 原因 |", "|---|---|"]
        for item in rejected[:40]:
            lines.append(f"| {item.get('segment_id') or '-'} | {item.get('reason')} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="修正字幕中的国际象棋术语")
    parser.add_argument("--intake", required=True, help="媒体产物 ID")
    parser.add_argument("--no-llm", action="store_true", help="只跑词典层")
    parser.add_argument("--script", default="keep", choices=("keep", "simplified", "traditional"))
    args = parser.parse_args()
    result = fix_terms(args.intake, use_llm=not args.no_llm, script=args.script)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
