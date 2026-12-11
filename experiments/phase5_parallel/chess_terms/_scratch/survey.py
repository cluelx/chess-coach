"""Ad-hoc survey of existing project terminology. Read-only, not a deliverable."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from src import knowledge, motifs, openings, puzzles  # noqa: E402

print("== KPS ==")
for kp in knowledge.KPS:
    print(kp["id"], "|", kp["group"], "|", kp["name"], "|", ",".join(kp.get("themes") or []))

print("\n== MOTIF_TO_KP ==")
print(knowledge.MOTIF_TO_KP)

print("\n== knowledge module attrs ==")
print([n for n in dir(knowledge) if n.isupper()])

print("\n== motifs module ==")
print([n for n in dir(motifs) if n.isupper()])
for name in [n for n in dir(motifs) if n.isupper()]:
    val = getattr(motifs, name)
    if isinstance(val, dict):
        print(name, "=", list(val)[:40])

print("\n== puzzles ==")
print([n for n in dir(puzzles) if n.isupper()])
for name in [n for n in dir(puzzles) if n.isupper()]:
    val = getattr(puzzles, name)
    print(name, type(val).__name__, str(val)[:400])

print("\n== openings ==")
for op in openings.OPENINGS:
    print(op["id"], op["name"], len(op["branches"]))
