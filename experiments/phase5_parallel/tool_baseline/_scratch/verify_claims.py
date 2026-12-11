"""Verify the specific numbers quoted in REPORT.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE.parents[2]))

from src import db as dbmod  # noqa: E402

dbmod.DB_PATH = str(BASE / "_work" / "snapshot.db")
from src import learning_system as learning, personal, training  # noqa: E402


def size(value) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


full = personal.profile("local")
print("profile_full total:", size(full))
for key, value in full.items():
    print(f"  {key:15s} {size(value):>7}  {type(value).__name__}")

ev = learning.evidence("local", limit=10, offset=0)
print("\nevidence:", size(ev), "items", len(ev["items"]), "total", ev["total"],
      "returned", ev["returned"])
print("  per item avg:", size(ev["items"]) // max(1, len(ev["items"])))
print("  findings bytes:", size(ev["items"][0]["findings"]))

op = learning.opening_summary("local", limit=10, offset=0)
print("\nopening_summary:", size(op), "items", len(op["items"]), "total", op.get("total"))

cs = learning.category_stats("local")
print("\ncategory_stats:", size(cs), "rows", len(cs["items"]),
      [i["phase"] for i in cs["items"]])

summ = personal.agent_summary("local")
print("\nagent_summary:", size(summ), {k: size(v) for k, v in summ.items()})

plan = training.plan("local")
print("\nplan:", size(plan), "tasks", len(plan["tasks"]))

rec = training.recommendations("local", limit=8)
print("\nrecs:", size(rec), "items", len(rec["items"]),
      "recommendation bytes/item", size(rec["items"][0]["recommendation"]),
      "evidence_refs", size(rec["items"][0]["recommendation"]["evidence_refs"]))
