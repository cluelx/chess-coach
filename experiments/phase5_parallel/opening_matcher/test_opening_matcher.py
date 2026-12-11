import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import chess

from opening_matcher import OpeningIndex, TSV_MEMBERS


def record(eco, name, pgn, line=2):
    return {"eco": eco, "name": name, "pgn": pgn, "source_file": "raw/openings/a.tsv",
            "line": line, "raw_record": f"{eco}\t{name}\t{pgn}"}


class OpeningMatcherTests(unittest.TestCase):
    def setUp(self):
        self.index = OpeningIndex.from_records([
            record("A00", "Reti transposition", "1. Nf3 d5 2. g3 Nf6 3. Bg2"),
            record("C20", "King's Pawn Game", "1. e4 e5 2. Nf3 Nc6", 3),
        ])

    def test_standard_line_matches_and_keeps_source_record(self):
        result = self.index.recognize_moves(["e4", "e5", "Nf3", "Nc6"])
        self.assertEqual("matched", result["status"])
        self.assertEqual("C20", result["eco"])
        self.assertEqual("King's Pawn Game", result["opening_name"])
        self.assertEqual("move_sequence", result["match_method"])
        self.assertEqual(4, result["matched_ply"])
        self.assertIn("raw_record", result["candidates"][0])
        self.assertEqual("unknown_no_mapping", result["opening_system_status"])

    def test_transposed_move_order_matches_position(self):
        result = self.index.recognize_moves(["g3", "d5", "Nf3", "Nf6", "Bg2"])
        self.assertEqual("matched", result["status"])
        self.assertEqual("Reti transposition", result["opening_name"])
        self.assertEqual("position_transposition", result["match_method"])
        self.assertEqual(5, result["matched_ply"])

    def test_multiple_names_at_deepest_position_are_ambiguous(self):
        ambiguous = OpeningIndex.from_records([
            record("C20", "King's Pawn Game", "1. e4 e5 2. Nf3 Nc6"),
            record("C20", "Open Game", "1. e4 e5 2. Nf3 Nc6", 3),
        ])
        result = ambiguous.recognize_moves(["e4", "e5", "Nf3", "Nc6"])
        self.assertEqual("ambiguous", result["status"])
        self.assertTrue(result["ambiguous"])
        self.assertIsNone(result["opening_name"])
        self.assertEqual({"King's Pawn Game", "Open Game"}, {row["opening_name"] for row in result["candidates"]})

    def test_pgn_header_is_evidence_only_and_conflict_is_reported(self):
        pgn = '[Event "test"]\n[ECO "Z99"]\n[Opening "Wrong Name"]\n\n1. e4 e5 2. Nf3 Nc6 *\n'
        result = self.index.recognize_pgn(pgn)
        self.assertEqual("C20", result["eco"])
        self.assertEqual(2, len(result["header_conflicts"]))

    def test_short_and_unknown_games_have_distinct_statuses(self):
        short = self.index.recognize_moves(["e4", "e5"])
        unknown = self.index.recognize_moves(["h4", "h5", "Rh3", "Rh6"])
        self.assertEqual("insufficient_moves", short["status"])
        self.assertIsNone(short["opening_name"])
        self.assertEqual("unknown_opening", unknown["status"])

    def test_custom_start_and_variant_are_not_misclassified(self):
        board = chess.Board()
        board.push_san("e4")
        custom = self.index.recognize_moves(["e5", "Nf3", "Nc6"], board.fen())
        self.assertEqual("non_standard_initial_position", custom["status"])
        variant = self.index.recognize_pgn('[Variant "Chess960"]\n\n1. e4 *\n')
        self.assertEqual("unsupported_variant", variant["status"])

    def test_illegal_pgn_and_explicit_move_are_rejected(self):
        pgn = "1. e4 e5 2. e5 *"
        self.assertEqual("illegal_pgn", self.index.recognize_pgn(pgn)["status"])
        self.assertEqual("illegal_moves", self.index.recognize_moves(["e4", "e5", "e5"])["status"])

    def test_batch_returns_simple_timing_statistics(self):
        result = self.index.recognize_batch([{"moves": ["e4", "e5", "Nf3", "Nc6"]}, {"moves": ["e4"]}])
        self.assertEqual(2, result["statistics"]["items"])
        self.assertGreaterEqual(result["statistics"]["elapsed_ms"], 0)

    def test_zip_loader_validates_and_retains_original_rows(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp:
            path = Path(temp) / "openings.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for member in TSV_MEMBERS:
                    payload = "eco\tname\tpgn\nA00\tTest opening\t1. e4 e5 2. Nf3 Nc6\n"
                    archive.writestr(member, payload)
            index = OpeningIndex.from_zip(path)
            self.assertEqual(5, index.valid_records)
            self.assertFalse(index.invalid_records)
            self.assertEqual("A00\tTest opening\t1. e4 e5 2. Nf3 Nc6", index.records[0]["raw_record"])
            self.assertEqual(64, len(index.data_version))


if __name__ == "__main__":
    unittest.main()