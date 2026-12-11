"""Print the parts of baseline.json that go into REPORT.md."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
doc = json.loads((BASE / "baseline.json").read_text(encoding="utf-8"))

print("generated_at:", doc["generated_at"])
print("preflight:", json.dumps(doc["preflight_before_patch"], ensure_ascii=False))
print("patch:", json.dumps(doc["snapshot_patch"], ensure_ascii=False))
print("scale:", json.dumps(doc["dataset"]["scale"], ensure_ascii=False))
print("row_counts:", json.dumps(doc["dataset"]["snapshot"].get("row_counts"), ensure_ascii=False))
print("integrity:", doc["dataset"]["snapshot"].get("integrity_check"))
print("source:", json.dumps(doc["source_state"], ensure_ascii=False))
print("env:", json.dumps(doc["environment"], ensure_ascii=False))

for rec in doc["results"]:
    print("\n==", rec["layer"], rec["name"], rec["status"], rec["utf8_bytes"], "bytes")
    if rec["status"] != "ok":
        print("  error:", rec["error"])
        continue
    print("  timing:", rec["timing"]["cold_ms"], "cold /", rec["timing"]["warm_median_ms"], "warm /",
          rec["timing"]["warm_min_ms"], "-", rec["timing"]["warm_max_ms"])
    print("  ascii_escaped:", rec["ascii_escaped_bytes_for_reference"])
    print("  records:", json.dumps(rec["records"], ensure_ascii=False)[:400])
    print("  top fields:", [(f["path"], f["bytes"]) for f in rec["top_level_fields"][:8]])
    print("  long strings:", [(s["path"], s["bytes"]) for s in rec["long_strings"][:4]])
    print("  dupes:", json.dumps(rec["duplicates"], ensure_ascii=False)[:200])

print("\n== slim variants ==")
for key, value in doc["slim_variants"].items():
    if isinstance(value, dict) and "full_bytes" in value:
        print(key, value["full_bytes"], "->", value["slim_bytes"], "bytes",
              f"({value['slim_bytes'] / value['full_bytes']:.1%})")
print("capabilities:", json.dumps(doc["capabilities"], ensure_ascii=False)[:800])
