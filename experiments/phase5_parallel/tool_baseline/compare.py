"""Compare two baseline files (before/after a change).

    python experiments/phase5_parallel/tool_baseline/compare.py \
        experiments/phase5_parallel/tool_baseline/baseline.json \
        experiments/phase5_parallel/tool_baseline/baseline_after.json

Prints one row per (layer, tool) with byte and warm-latency deltas. Bytes are
bytes; this tool never converts them to tokens.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def load(path: str) -> dict[tuple[str, str], dict]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return {(r["layer"], r["name"]): r for r in doc["results"]}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    before, after = load(argv[1]), load(argv[2])
    print(f"{'layer':26s}{'tool':30s}{'bytes':>16s}{'warm ms':>20s}")
    for key in sorted(set(before) | set(after)):
        b, a = before.get(key), after.get(key)
        if not b or not a:
            print(f"{key[0]:26s}{key[1]:30s}{'only in one file':>16s}")
            continue
        if b.get("status") != "ok" or a.get("status") != "ok":
            print(f"{key[0]:26s}{key[1]:30s}{'error':>16s}"
                  f"  {b.get('error') or ''} -> {a.get('error') or ''}")
            continue
        bb, ab = b["utf8_bytes"], a["utf8_bytes"]
        bt = b["timing"]["warm_median_ms"]
        at = a["timing"]["warm_median_ms"]
        pct = (ab - bb) / bb * 100 if bb else 0.0
        print(f"{key[0]:26s}{key[1]:30s}{bb:>7}->{ab:<7}"
              f"({pct:+5.1f}%){bt:>8.1f}->{at:<7.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
