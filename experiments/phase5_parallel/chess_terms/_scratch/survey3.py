"""Stream-read the zip: themes id->en name, opening families with ECO/counts.

Writes UTF-8 text files under _scratch/ so the console codepage cannot mangle them.
No extraction to disk beyond these small text summaries.
"""
from __future__ import annotations

import collections
import zipfile
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[4]
ZIP = ROOT / "chess_kb_collection.zip"


def namelist_guard(z: zipfile.ZipFile) -> None:
    for info in z.infolist():
        p = Path(info.filename)
        if p.is_absolute() or ".." in p.parts:
            raise SystemExit(f"unsafe path in zip: {info.filename}")


with zipfile.ZipFile(ZIP) as z:
    namelist_guard(z)

    with z.open("raw/themes/source.xml") as fh:
        root = ElementTree.parse(fh).getroot()
    themes = {}
    for node in root.findall("string"):
        key = node.get("name") or ""
        if key.endswith("Description"):
            continue
        themes[key] = (node.text or "").strip()
    (HERE / "themes.txt").write_text(
        "\n".join(f"{k}\t{v}" for k, v in sorted(themes.items())), encoding="utf-8"
    )

    fam = collections.Counter()
    eco_of = {}
    total = 0
    for letter in "abcde":
        with z.open(f"raw/openings/{letter}.tsv") as fh:
            lines = fh.read().decode("utf-8", "replace").splitlines()
        for line in lines[1:]:
            if not line.strip():
                continue
            total += 1
            parts = line.split("\t")
            eco, name = parts[0], parts[1]
            family = name.split(":")[0].strip()
            fam[family] += 1
            eco_of.setdefault(family, eco)
    out = [f"# total rows: {total}  families: {len(fam)}"]
    for family, n in fam.most_common():
        out.append(f"{n}\t{eco_of[family]}\t{family}")
    (HERE / "opening_families.txt").write_text("\n".join(out), encoding="utf-8")
print("ok", total, len(fam), len(themes))
