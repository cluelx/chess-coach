"""Quick manual probe of expand_query behaviour (not part of the test suite)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from query_expand import expand_query  # noqa: E402

QUERIES = [
    "菲利多尔",
    "菲利多尔局面",
    "菲利多尔防御",
    "印度",
    "王翼",
    "先手",
    "双象",
    "双象杀",
    "西西里",
    "pinned piece",
    "forklift",
    "back rank mate",
    "RUY LOPEZ",
    "Ｒｕｙ　Ｌｏｐｅｚ",
    "后翼弃兵",
    "只查本地",
    "納道爾夫",
    "",
]

for q in QUERIES:
    r = expand_query(q)
    print("Q:", repr(q))
    print("  matches:", [(m["term_id"], m["match_type"], m["matched_alias"]) for m in r["matches"]])
    print("  zh:", r["search_terms"]["zh"], "| en:", r["search_terms"]["en"])
    print("  amb:", [a["reason"] + ":" + a["text"] for a in r["ambiguities"]])
    print("  unrec:", [u["text"] for u in r["unrecognized"]])
    print("  scope:", r["scope"], "| raw:", r["raw_queries"])

print(json.dumps(expand_query("西班牙开局的牵制")["meta"], ensure_ascii=False))
