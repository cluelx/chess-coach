"""Dump THEME_CN / THEME_TO_KPS, read zip members read-only (no extraction)."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from src import knowledge  # noqa: E402

print("== THEME_CN ==")
print(json.dumps(knowledge.THEME_CN, ensure_ascii=False, indent=0))
print("\n== THEME_TO_KPS ==")
print(json.dumps({k: v for k, v in knowledge.THEME_TO_KPS.items()}, ensure_ascii=False))

zp = ROOT / "chess_kb_collection.zip"
with zipfile.ZipFile(zp) as z:
    with z.open("raw/themes/source.xml") as fh:
        head = fh.read().decode("utf-8", "replace")
    print("\n== themes XML (first 3000) ==")
    print(head[:3000])
    print("\n== openings a.tsv head ==")
    with z.open("raw/openings/a.tsv") as fh:
        print(fh.read(1200).decode("utf-8", "replace"))
    with z.open("raw/openings/README.md") as fh:
        print("\n== openings README ==")
        print(fh.read().decode("utf-8", "replace")[:1500])
