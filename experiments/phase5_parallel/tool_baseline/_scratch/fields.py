"""Dump per-field byte contributions for the report tables."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
doc = json.loads((BASE / "baseline.json").read_text(encoding="utf-8"))

for rec in doc["results"]:
    if rec["layer"] != "data_function" or rec["status"] != "ok":
        continue
    print(f"\n### {rec['name']}  {rec['utf8_bytes']} bytes  records={json.dumps(rec['records'], ensure_ascii=False)}")
    for field in rec["top_level_fields"]:
        print(f"   {field['path']:40s} {field['bytes']:>7}  {field['type']}")
    print("   -- second level --")
    for field in rec["field_tree"]:
        if "." in field["path"] and field["bytes"] > 200:
            print(f"   {field['path']:40s} {field['bytes']:>7}")
    print("   long strings:", rec["long_strings"])
    print("   duplicates:", json.dumps(rec["duplicates"], ensure_ascii=False))
