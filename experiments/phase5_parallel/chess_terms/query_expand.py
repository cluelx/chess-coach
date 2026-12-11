"""Deterministic Chinese/English chess-term query expansion.

No model calls, no network, no writes. Given a user question it returns the
original question, the terms it recognised, a capped list of Chinese and
English search terms, and explicit ambiguity hints. Everything the function
cannot resolve is echoed back unchanged -- it never guesses a translation.

Matching rules (all explicit, all deterministic)
------------------------------------------------
1. Text is normalised with NFKC and ASCII-only lower-casing. Length is
   preserved, so reported spans always point into the original string.
2. Chinese aliases are matched as literal substrings with ``len >= 2``.
   English aliases are matched with ``(?<![a-z0-9])...(?![a-z0-9])`` word
   boundaries, with ``space / hyphen / apostrophe`` treated as equivalent
   separators (so ``x-ray``, ``x ray`` and ``X‑Ray`` all hit).
3. Overlaps are resolved longest-first: ``双象杀`` wins over ``双象``, and
   ``后翼弃兵`` never degrades into a bare ``弃兵``.
4. A leftover Chinese fragment is accepted as a *prefix* match only when
   exactly one term name starts with it (``西西里`` -> 西西里防御). If several
   terms contain it, it is reported as ambiguous instead of guessed.
5. Expansions are capped (``max_terms`` per list) and marked with
   ``truncated``. The original question is always kept in ``raw_queries``.

CLI::

    python experiments/phase5_parallel/chess_terms/query_expand.py "只查本地：西班牙开局的牵制"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

TERMS_PATH = Path(__file__).with_name("terms.json")

SCHEMA = "chess-query-expansion-v1"
DEFAULT_MAX_TERMS = 12
MIN_ZH_FRAGMENT = 2
MIN_EN_FRAGMENT = 3

# User constraints that must survive expansion untouched. Each hit is reported
# in ``constraints`` and excluded from term matching, but the original query is
# always preserved verbatim in ``raw_queries``.
CONSTRAINT_RULES = [
    ("local_only",
     r"只(?:查|用|搜|看)?本[地库]|仅(?:查|用|搜)?本[地库]|本地(?:题库|资料|数据|棋局|棋谱)"
     r"|不(?:要)?联网|别联网|离线|offline|local[\s-]?only|no\s+internet"),
    ("no_model",
     r"不(?:要|用|调用)(?:大模型|模型|llm|ai)|no[\s-]?llm"),
    ("own_games_only",
     r"只(?:看|查|找)(?:我|本人|自己)(?:的)?(?:棋局|对局|棋谱)"),
]
_CONSTRAINT_RE = [(name, re.compile(p, re.IGNORECASE)) for name, p in CONSTRAINT_RULES]

_CJK = r"\u3400-\u4dbf\u4e00-\u9fff"
_SEGMENT_RE = re.compile(rf"[{_CJK}]+|[a-z0-9][a-z0-9'\-]*")
_STOP_EN = {"the", "and", "for", "with", "how", "why", "what", "when", "this", "that",
            "game", "games", "line", "lines", "move", "moves", "please", "help"}


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load_terms(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or TERMS_PATH).read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def _index(path_str: str) -> tuple[dict, tuple[tuple[str, str, str, str], ...], dict]:
    """(term_id -> term, [(lang, alias, kind, term_id)], meta)."""
    doc = load_terms(path_str)
    terms = {t["id"]: t for t in doc["terms"]}
    entries: list[tuple[str, str, str, str]] = []
    for term in doc["terms"]:
        tid = term["id"]
        entries.append(("zh", _normalize(term["zh"]), "primary", tid))
        entries.append(("en", _normalize(term["en"]), "primary", tid))
        for alias in term["aliases"]["zh"]:
            if len(alias) >= MIN_ZH_FRAGMENT:
                entries.append(("zh", _normalize(alias), "alias", tid))
        for alias in term["aliases"]["en"]:
            if len(alias) >= MIN_EN_FRAGMENT:
                entries.append(("en", _normalize(alias), "alias", tid))
    meta = {"schema": doc["schema"], "version": doc["version"], "count": len(doc["terms"])}
    return terms, tuple(entries), meta


# ---------------------------------------------------------------------------
# Primitives
# ---------------------------------------------------------------------------
def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    if len(normalized) != len(text or ""):
        normalized = text or ""  # keep offsets aligned with the original string
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in normalized)


def _en_pattern(alias: str) -> re.Pattern:
    parts = [p for p in re.split(r"[\s\-'’]+", alias) if p]
    body = r"[\s\-'’]+".join(re.escape(p) for p in parts)
    return re.compile(r"(?<![a-z0-9])" + body + r"(?![a-z0-9])")


def _find_spans(norm: str, lang: str, alias: str) -> list[tuple[int, int]]:
    if lang == "zh":
        spans, start = [], norm.find(alias)
        while start != -1:
            spans.append((start, start + len(alias)))
            start = norm.find(alias, start + 1)
        return spans
    return [m.span() for m in _en_pattern(alias).finditer(norm)]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def expand_query(text: str, *, max_terms: int = DEFAULT_MAX_TERMS,
                 terms_path: str | Path | None = None) -> dict:
    """Expand a user question into deterministic bilingual search terms."""
    original = text or ""
    norm = _normalize(original)
    terms, entries, meta = _index(str(terms_path or TERMS_PATH))

    constraints = _constraints(norm)
    match_norm = _mask(norm, constraints)

    matches, ambiguities = _match(match_norm, terms, entries, original)

    zh_terms: list[str] = []
    en_terms: list[str] = []
    themes: list[str] = []
    kps: list[str] = []
    slugs: list[str] = []
    for hit in matches:
        term = terms[hit["term_id"]]
        _push(zh_terms, term["zh"])
        _push(en_terms, term["en"])
        for alias in term["aliases"]["en"]:
            _push(en_terms, alias)
        if term["links"]["theme"]:
            _push(themes, term["links"]["theme"])
        if term["links"]["knowledge_point"]:
            _push(kps, term["links"]["knowledge_point"])
        if term["links"]["project_opening"]:
            _push(slugs, term["links"]["project_opening"])

    truncated = {}
    zh_terms, truncated["zh"] = _cap(zh_terms, max_terms)
    en_terms, truncated["en"] = _cap(en_terms, max_terms)
    themes, truncated["themes"] = _cap(themes, max_terms)
    kps, truncated["knowledge_points"] = _cap(kps, max_terms)
    slugs, truncated["opening_slugs"] = _cap(slugs, max_terms)

    return {
        "schema": SCHEMA,
        "query": original,
        "normalized": norm,
        "matches": matches,
        "search_terms": {"zh": zh_terms, "en": en_terms, "themes": themes,
                         "knowledge_points": kps, "opening_slugs": slugs},
        "raw_queries": [original] if original.strip() else [],
        "constraints": constraints,
        "scope": "local" if any(c["type"] == "local_only" for c in constraints) else "unspecified",
        "ambiguities": ambiguities,
        "unrecognized": _leftovers(match_norm, matches),
        "truncated": truncated,
        "meta": {"terms_schema": meta["schema"], "terms_version": meta["version"],
                 "terms_count": meta["count"], "max_terms": max_terms,
                 "model_calls": 0},
    }


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------
def _constraints(norm: str) -> list[dict]:
    found, used = [], []
    for name, pattern in _CONSTRAINT_RE:
        for m in pattern.finditer(norm):
            if any(s < m.end() and m.start() < e for s, e in used):
                continue
            used.append(m.span())
            found.append({"type": name, "text": m.group(), "span": list(m.span())})
    found.sort(key=lambda c: c["span"][0])
    return found


def _mask(norm: str, constraints: list[dict]) -> str:
    chars = list(norm)
    for c in constraints:
        start, end = c["span"]
        for i in range(start, end):
            chars[i] = " "
    return "".join(chars)


def _match(norm: str, terms: dict, entries, original: str) -> tuple[list[dict], list[dict]]:
    candidates = []
    for lang, alias, kind, tid in entries:
        for start, end in _find_spans(norm, lang, alias):
            candidates.append((end - start, -start, lang, alias, kind, tid, start, end))
    # longest alias first, then left-most: "双象杀" beats "双象"
    candidates.sort(key=lambda c: (-c[0], -c[1]))

    taken: list[tuple[int, int]] = []
    accepted: list[tuple[int, int, str, str, str, str]] = []
    for length, _, lang, alias, kind, tid, start, end in candidates:
        if any(start < e and s < end for s, e in taken):
            continue
        taken.append((start, end))
        accepted.append((start, end, lang, alias, kind, tid))

    accepted.sort(key=lambda a: (a[0], a[1]))

    matches: list[dict] = []
    ambiguities: list[dict] = []
    seen_terms: set[str] = set()
    by_span: dict[tuple[int, int], list[tuple]] = {}
    for item in accepted:
        by_span.setdefault((item[0], item[1]), []).append(item)

    for (start, end), group in sorted(by_span.items()):
        distinct = sorted({item[5] for item in group})
        if len(distinct) > 1:
            ambiguities.append({
                "text": original[start:end],
                "span": [start, end],
                "reason": "alias_shared",
                "candidates": [_brief(terms[t]) for t in distinct],
                "note": "同一词形对应多个术语，未替你选择。",
            })
        for item in group:
            _, _, lang, alias, kind, tid = item
            if tid in seen_terms:
                continue
            seen_terms.add(tid)
            term = terms[tid]
            match_type = ("primary" if kind == "primary" else "alias") + f"_{lang}"
            matches.append({
                "term_id": tid, "zh": term["zh"], "en": term["en"],
                "category": term["category"], "kind": term["kind"],
                "matched_alias": original[item[0]:item[1]] or alias,
                "lang": lang, "match_type": match_type,
                "span": [item[0], item[1]],
                "relations": term["relations"],
                "links": term["links"],
                "ambiguous_term": term["flags"]["ambiguous"],
            })
            if term["flags"]["ambiguous"]:
                ambiguities.append({
                    "text": term["zh"], "span": [item[0], item[1]],
                    "reason": "term_flagged",
                    "candidates": [_brief(term)],
                    "note": term["note"] or "该术语本身有多种含义。",
                })

    # A short name that is the beginning of a longer term is ambiguous in practice:
    # "菲利多尔" is both an endgame and the start of "菲利多尔防御".
    for hit in list(matches):
        if hit["lang"] != "zh":
            continue
        fragment = norm[hit["span"][0]:hit["span"][1]]
        longer = [t for t in terms.values()
                  if t["id"] != hit["term_id"] and t["zh"].startswith(fragment)
                  and len(t["zh"]) > len(fragment)]
        if longer:
            ambiguities.append({
                "text": hit["matched_alias"], "span": hit["span"],
                "reason": "prefix_of_other_term",
                "candidates": [_brief(terms[hit["term_id"]])] + [_brief(t) for t in longer],
                "note": "该词同时是一些更长术语的开头，可能指的是其中之一。",
            })

    # soft prefix matches + ambiguity for leftover Chinese fragments
    matched_ids = {m["term_id"] for m in matches}
    soft, leftover_ambiguities = _resolve_leftovers(norm, terms, taken, original, matched_ids)
    matches.extend(soft)
    ambiguities.extend(leftover_ambiguities)
    matches.sort(key=lambda m: m["span"][0])
    return matches, ambiguities


def _resolve_leftovers(norm: str, terms: dict, taken: list[tuple[int, int]],
                       original: str, matched_ids: set[str] | None = None
                       ) -> tuple[list[dict], list[dict]]:
    soft: list[dict] = []
    ambiguities: list[dict] = []
    taken = list(taken)
    seen = set(matched_ids or ())
    for start, end, chunk in _segments(norm, taken):
        if not re.fullmatch(rf"[{_CJK}]+", chunk):
            continue
        if len(chunk) < MIN_ZH_FRAGMENT:
            continue
        prefixed = [t for t in terms.values() if t["zh"].startswith(chunk)]
        contained = [t for t in terms.values() if chunk in t["zh"]]
        if len(prefixed) == 1 and prefixed[0]["id"] not in seen:
            term = prefixed[0]
            seen.add(term["id"])
            soft.append({
                "term_id": term["id"], "zh": term["zh"], "en": term["en"],
                "category": term["category"], "kind": term["kind"],
                "matched_alias": chunk, "lang": "zh", "match_type": "prefix_zh",
                "span": [start, end], "relations": term["relations"],
                "links": term["links"], "ambiguous_term": term["flags"]["ambiguous"],
            })
            taken.append((start, end))
            others = [t for t in contained if t["id"] != term["id"]]
            if others:
                ambiguities.append({
                    "text": chunk, "span": [start, end], "reason": "common_substring",
                    "candidates": [_brief(term)] + [_brief(t) for t in others],
                    "note": "按前缀唯一匹配到第一个；同一片段也出现在其他术语里，需要确认。",
                })
        elif len(contained) >= 2:
            ambiguities.append({
                "text": chunk, "span": [start, end], "reason": "common_substring",
                "candidates": [_brief(t) for t in contained],
                "note": "该片段是多个术语的公共部分，未自动展开。",
            })
    return soft, ambiguities


def _segments(norm: str, taken: list[tuple[int, int]]):
    blocked = [False] * len(norm)
    for s, e in taken:
        for i in range(s, min(e, len(norm))):
            blocked[i] = True
    i = 0
    while i < len(norm):
        if blocked[i]:
            i += 1
            continue
        j = i
        while j < len(norm) and not blocked[j]:
            j += 1
        for m in _SEGMENT_RE.finditer(norm[i:j]):
            yield i + m.start(), i + m.end(), m.group()
        i = j


def _leftovers(norm: str, matches: list[dict], limit: int = 8) -> list[dict]:
    taken = [tuple(m["span"]) for m in matches]
    out = []
    for start, end, chunk in _segments(norm, taken):
        if re.fullmatch(rf"[{_CJK}]+", chunk):
            if len(chunk) < MIN_ZH_FRAGMENT:
                continue
        elif len(chunk) < MIN_EN_FRAGMENT or chunk in _STOP_EN:
            continue
        out.append({"text": chunk, "span": [start, end]})
        if len(out) >= limit:
            break
    return out


def _brief(term: dict) -> dict:
    return {"term_id": term["id"], "zh": term["zh"], "en": term["en"],
            "category": term["category"], "kind": term["kind"]}


def _push(items: list[str], value: str | None) -> None:
    if value and value not in items:
        items.append(value)


def _cap(items: list[str], limit: int) -> tuple[list[str], bool]:
    if limit > 0 and len(items) > limit:
        return items[:limit], True
    return items, False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Expand a chess question into search terms")
    parser.add_argument("query", nargs="*", help="用户问题，可多段")
    parser.add_argument("--max-terms", type=int, default=DEFAULT_MAX_TERMS)
    parser.add_argument("--compact", action="store_true", help="单行输出")
    args = parser.parse_args(argv)
    text = " ".join(args.query).strip()
    if not text:
        parser.error("需要一个问题文本")
    result = expand_query(text, max_terms=args.max_terms)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False,
                     indent=None if args.compact else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
