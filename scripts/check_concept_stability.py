"""Real Stockfish + BinProp sensitivity grid. Saves after each run for inspection."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import chess
from src import engine
from src.concept_stability import experiment

CASES = {
    "opening": (chess.STARTING_FEN, "e2e4", "a2a3"),
    "tactic": ("4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1", "e1e2", "g1h1"),
    "endgame": ("8/5pk1/6p1/4P3/5KP1/8/8/8 w - - 0 1", "f4e4", "f4g3"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--depths", nargs="+", type=int, default=[10, 12])
    parser.add_argument("--replies", nargs="+", default=["1x1", "3x2"])
    parser.add_argument("--output", type=Path, default=ROOT / "data/benchmarks" / ("concept-stability-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
    args = parser.parse_args()
    replies = [tuple(map(int, value.lower().split("x"))) for value in args.replies]
    args.output.mkdir(parents=True, exist_ok=True)
    try:
        for name in args.cases:
            print(f"START {name}: {args.depths}, {replies}", flush=True)
            def save(report):
                (args.output / (name + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                row = report["runs"][-1]
                print(f"{name} depth={row['depth']} replies={row['reply_counts']} {row['status']} {row['seconds']}s; {report['comparison']['counts']}", flush=True)
            experiment(*CASES[name], depths=args.depths, reply_profiles=replies, on_run=save)
    finally:
        engine.shutdown()
    print(f"REPORT {args.output}", flush=True)


if __name__ == "__main__":
    main()
