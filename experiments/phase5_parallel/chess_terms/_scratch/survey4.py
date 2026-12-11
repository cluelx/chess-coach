"""Confirm exact opening names exist in the dataset before curating them."""
from __future__ import annotations

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[4]
ZIP = ROOT / "chess_kb_collection.zip"

CANDIDATES = [
    "Two Knights", "Najdorf", "Dragon", "Alapin", "Rossolimo", "Fried Liver",
    "Berlin Defense", "Morphy Defense", "Evans Gambit", "Exchange Variation",
    "Winawer", "Panov", "Tarrasch", "Benko", "Semi-Slav", "Bogo-Indian",
    "Pirc", "Modern Defense", "Trompowsky", "Philidor", "Colle", "King's Indian Attack",
    "Queen's Pawn Game", "Nimzowitsch Defense", "Catalan", "Réti", "Grünfeld",
    "London System", "Dutch Defense", "Benoni", "Alekhine", "Vienna Game",
    "King's Gambit", "Scotch Game", "Four Knights", "Petrov", "Caro-Kann",
    "Scandinavian", "Sicilian Defense", "French Defense", "Ruy Lopez", "Italian Game",
    "English Opening", "Queen's Gambit Accepted", "Queen's Gambit Declined",
    "Slav Defense", "Nimzo-Indian", "King's Indian Defense", "Queen's Indian Defense",
]

rows = []
with zipfile.ZipFile(ZIP) as z:
    for letter in "abcde":
        with z.open(f"raw/openings/{letter}.tsv") as fh:
            for line in fh.read().decode("utf-8").splitlines()[1:]:
                if line.strip():
                    rows.append(line.split("\t"))

out = []
for cand in CANDIDATES:
    hits = [(r[0], r[1]) for r in rows if cand.lower() in r[1].lower()]
    exact_family = [r for r in rows if r[1].split(":")[0].strip().lower() == cand.lower()]
    out.append(f"### {cand}  hits={len(hits)}  family_rows={len(exact_family)}")
    for row in exact_family[:2]:
        out.append(f"   FAMILY {row[0]} {row[1]}")
    for eco, name in hits[:4]:
        out.append(f"   {eco} {name}")
(HERE / "candidates.txt").write_text("\n".join(out), encoding="utf-8")
print("done", len(rows))
