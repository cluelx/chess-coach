"""Exact-name existence check for every opening name the term table will cite."""
from __future__ import annotations

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[4]
ZIP = ROOT / "chess_kb_collection.zip"

WANTED = [
    "Italian Game", "Italian Game: Two Knights Defense", "Italian Game: Evans Gambit",
    "Italian Game: Two Knights Defense, Fried Liver Attack",
    "Ruy Lopez", "Ruy Lopez: Berlin Defense", "Ruy Lopez: Morphy Defense",
    "Queen's Gambit", "Queen's Gambit Declined", "Queen's Gambit Accepted",
    "Slav Defense", "Semi-Slav Defense", "Tarrasch Defense",
    "Indian Defense", "Nimzo-Indian Defense", "King's Indian Defense",
    "Queen's Indian Defense", "Bogo-Indian Defense", "Grünfeld Defense",
    "Benoni Defense", "Benko Gambit", "Budapest Gambit",
    "Sicilian Defense", "Sicilian Defense: Najdorf Variation", "Sicilian Defense: Dragon Variation",
    "Sicilian Defense: Alapin Variation", "Sicilian Defense: Nyezhmetdinov-Rossolimo Attack",
    "French Defense", "French Defense: Winawer Variation",
    "Caro-Kann Defense", "Caro-Kann Defense: Panov-Botvinnik Attack",
    "Caro-Kann Defense: Panov Attack",
    "Scandinavian Defense", "Petrov's Defense", "Four Knights Game", "Scotch Game",
    "Vienna Game", "King's Gambit", "Philidor Defense", "Pirc Defense", "Modern Defense",
    "Trompowsky Attack", "Queen's Pawn Game", "King's Indian Attack", "Colle System",
    "London System", "Catalan Opening", "Réti Opening", "English Opening",
    "Dutch Defense", "Alekhine Defense", "Nimzowitsch Defense",
]

rows = []
with zipfile.ZipFile(ZIP) as z:
    for letter in "abcde":
        with z.open(f"raw/openings/{letter}.tsv") as fh:
            for line in fh.read().decode("utf-8").splitlines()[1:]:
                if line.strip():
                    rows.append(tuple(line.split("\t")[:2]))

names = {}
for eco, name in rows:
    names.setdefault(name, eco)

out = []
for want in WANTED:
    if want in names:
        out.append(f"OK    {names[want]}  {want}")
    else:
        near = [n for n in names if n.startswith(want)][:3]
        out.append(f"MISS  {want}   -> {near}")
(HERE / "exact_names.txt").write_text("\n".join(out), encoding="utf-8")
print("checked", len(WANTED), "rows", len(rows))
