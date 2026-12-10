"""Versioned temporal semantics shared by BinProp, reports and the coach UI."""

import chess
import json
from pathlib import Path

VERSION = "coach-concepts-v2"

# A tactical predicate describes an available resource, not its execution or payoff.
TACTICAL = frozenset({
    "opponent starved of forcing resources",
    "winning capture with no counter-strike",
    "opponent moves keep walking into loss of material",
    "checking initiative against the enemy king",
    "true material edge hidden without a visible lead",
    "enemy queen harassed with tempo",
    "stronger double attack threat with nothing hanging",
    "enemy camp riddled with concrete pressure points",
    "opponent pieces cornered and hanging",
    "tempo-gaining threat creation dominance",
    "line pressure with pins and x-rays",
})

_FAMILIES = {
    "material": ["material advantage for the side to move"],
    "position": ["positional dominance without material deficit", "favorable piece imbalance without a material lead"],
    "weak_squares": ["permanent holes in the enemy camp", "grip on the opponent weak colour complex"],
    "pawns": ["superior pawn structure and passed pawn edge", "dangerous advanced passed pawn"],
    "king": ["enemy king stranded without shelter", "pressure on weak squares around the enemy king"],
    "activity": ["safe piece infiltration in enemy territory", "opponent saddled with a bad minor piece", "opponent pieces tied to passive defence", "more active king in a simplified position"],
    "space": ["space-gaining pawn wedge in the centre"],
    "development": ["opponent lags in mobilization and king shelter"],
    "defence": ["own camp free of enemy pressure"],
    "targets": ["pressure on the opponent weak pawns", "enemy pawn over-extended into our camp", "opponent burdened with two different kinds of weakness"],
    "forcing": ["opponent starved of forcing resources", "checking initiative against the enemy king"],
    "capture": ["winning capture with no counter-strike", "true material edge hidden without a visible lead"],
    "threats": ["opponent moves keep walking into loss of material", "enemy queen harassed with tempo", "stronger double attack threat with nothing hanging", "tempo-gaining threat creation dominance"],
    "pressure": ["enemy camp riddled with concrete pressure points", "opponent pieces cornered and hanging", "line pressure with pins and x-rays"],
}
FAMILIES = {name: family for family, names in _FAMILIES.items() for name in names}


# IDs are the published library order, checked against names on load.
_NAMES = [m["name"] for m in json.loads((Path(__file__).resolve().parents[1] /
          "vendor/binprop/binary_properties/motifs/chess/claude-opus-5.json").read_text(encoding="utf-8"))["motifs"]]
STATIC = frozenset({1, 3, 4, 7, 21, 22})
DYNAMIC = frozenset({8, 14, 17, 18, 24, 25, 28})
SETTLED = frozenset({1, 2, 14, 21, 23})
ROBUSTNESS = frozenset({6, 11, 12, 13, 15, 16, 19, 26, 27, 30})


def policy(name):
    number = _NAMES.index(name) + 1
    nature = "static" if number in STATIC else "dynamic" if number in DYNAMIC else "mixed"
    return {"concept_id": number, "nature": nature,
            "validation_policy": "settled" if number in SETTLED else "robustness" if number in ROBUSTNESS else "immediate",
            "kind": "tactical" if name in TACTICAL else "strategic",  # Legacy presentation only.
            "comparison": "absolute" if number == 9 else "relative",
            "family": FAMILIES.get(name, "other"), "version": VERSION}


def position_key(fen):
    """Ignore move counters, retain side, castling and en passant rights."""
    return " ".join(fen.split()[:4])


def applicable(name, fen, side):
    """Expose the absolute safety rule's material gate as unknown, not pressure."""
    if name != "own camp free of enemy pressure":
        return True
    board = chess.Board(fen)
    opponent = side != "white"
    material = sum(value * len(board.pieces(piece, opponent)) for piece, value in
                   ((chess.KNIGHT, 3), (chess.BISHOP, 3), (chess.ROOK, 5), (chess.QUEEN, 9)))
    return material >= 6


def deduplicate_concepts(items):
    """Fold related labels only when their measured evidence is identical."""
    unique = {}
    for item in items:
        key = (policy(item["name"])["family"],
               tuple(item.get("positive_indices", [])), tuple(item.get("negative_indices", [])),
               item.get("before"), item.get("after_positive"), item.get("after_negative"),
               item.get("main_difference"), policy(item["name"])["kind"],
               tuple((moment, tuple(sorted(sides.items()))) for moment, sides in sorted(item.get("observed", {}).items())),
               tuple((side, tuple((tuple(row.get("true_plies", [])), tuple(row.get("true_rounds", [])), row.get("pending"))
                                  for row in rows)) for side, rows in sorted(item.get("lines", {}).items())))
        if key in unique:
            unique[key].setdefault("related_names", []).append(item["name"])
        else:
            unique[key] = dict(item)
    return list(unique.values())
