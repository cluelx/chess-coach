"""Collect the numbers quoted in REPORT.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))

from query_expand import expand_query, load_terms  # noqa: E402

path = BASE / "terms.json"
raw = path.read_bytes()
doc = load_terms()
terms = doc["terms"]

alias_zh = sum(len(t["aliases"]["zh"]) for t in terms)
alias_en = sum(len(t["aliases"]["en"]) for t in terms)
print("terms.json bytes:", len(raw))
print("terms.json lines:", raw.count(b"\n"))
print("terms:", len(terms), "zh aliases:", alias_zh, "en aliases:", alias_en)
print("stats:", json.dumps(doc["stats"], ensure_ascii=False))
print("relation edges: broader", sum(1 for t in terms if t["relations"]["broader"]),
      "related", sum(len(t["relations"]["related"]) for t in terms) // 2)
print("ambiguous terms:", [t["id"] for t in terms if t["flags"]["ambiguous"]])

for q in ("西班牙开局的牵制", "只查本地：后翼弃兵的兵形", "菲利多尔", "双象"):
    r = json.dumps(expand_query(q), ensure_ascii=False)
    print(f"{q!r} -> {len(r)} bytes")
