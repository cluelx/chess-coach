import json
import tempfile
import unittest
from pathlib import Path

import chess

from tutorial_index import build_index, list_tutorials, search_fen, search_text


class TutorialIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name) / "repo"
        self.db = Path(self.temp.name) / "index.sqlite3"
        self.tutorial_id = "a" * 24
        self.sha = "b" * 64
        intake = self.root / "data" / "video-intake" / self.tutorial_id
        page = self.root / "data" / "tutorial-pages" / self.tutorial_id
        parse = self.root / "data" / "video-parses" / self.sha
        (intake).mkdir(parents=True)
        page.mkdir(parents=True)
        (parse / "result").mkdir(parents=True)

        self._write(intake / "media.json", {
            "title": "London System lesson", "platform": "Example", "video_id": "vid-1",
            "source_url": "https://example.invalid/video", "sha256": self.sha,
            "board_verified": False, "media_completeness": {"status": "duration_verified"},
        })
        self._write(intake / "transcript.json", {
            "source": "local", "model": None, "warnings": ["transcript review"],
            "segments": [{"id": "s0", "start_s": 1.0, "end_s": 3.0, "text": "London system develops the bishop."}],
        })
        fen = chess.STARTING_FEN
        graph_node = {"id": "n0", "tree": 0, "parent": None, "fen": fen, "state_status": "observed", "sources": []}
        self._write(parse / "result" / "graph.json", {"nodes": [graph_node]})
        self._write(parse / "manifest.json", {"status": "completed_with_pending", "summary": {"pending_deep_ambiguities": ["pending-check"]}})
        page_data = {
            "schema": "tutorial-page-v1",
            "video": {"title": "London System lesson", "platform": "Example", "video_id": "vid-1", "source_url": "https://example.invalid/video"},
            "trees": {"0": {"nodes": {"n0": {"fen": fen, "ply": 0, "parentId": None, "issues": [], "state_status": "observed"}}}},
            "segments": [{"id": "s0", "start_s": 1.0, "end_s": 3.0, "text": "London system develops the bishop.",
                          "positions": [{"node_id": "n0", "tree": "0", "time_s": 1.2, "status": "accepted",
                                         "relationship": "initial", "confidence": "time", "inferred": False,
                                         "evidence": []}]}],
        }
        self._write(page / "tutorial-data.json", page_data)
        self._write(page / "meta.json", {"built_at": "2026-01-01T00:00:00Z", "warnings": ["page warning"], "media_sha256": self.sha})

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def _write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_build_is_idempotent_and_indexes_only_explicit_links(self):
        first = build_index(self.root, self.db)
        second = build_index(self.root, self.db)
        self.assertEqual(first["counts"], second["counts"])
        self.assertGreater(first["counts"]["segment_nodes"], 0)
        self.assertEqual([], second["source_changes"]["changed_or_new"])
        self.assertEqual("needs_review", list_tutorials(self.db)[0]["quality_status"])
        hits = search_text(self.db, "London system", start_s=0.5, end_s=4)
        self.assertEqual(self.tutorial_id, hits[0]["tutorial_id"])
        self.assertEqual("/tutorial/" + self.tutorial_id, hits[0]["local_url"])
        self.assertEqual("accepted", hits[0]["positions"][0]["status"])
        self.assertEqual("missing", list_tutorials(self.db)[0]["author_status"])

    def test_fen_search_separates_exact_same_position_and_board_only(self):
        build_index(self.root, self.db)
        exact = search_fen(self.db, chess.STARTING_FEN)
        self.assertEqual(1, exact["counts"]["exact_fen"])
        changed_clocks = " ".join(chess.STARTING_FEN.split()[:4] + ["8", "17"])
        same = search_fen(self.db, changed_clocks)
        self.assertEqual(1, same["counts"]["same_position_ignoring_move_counters"])
        other_turn = chess.STARTING_FEN.replace(" w ", " b ")
        board_only = search_fen(self.db, other_turn)
        self.assertEqual(1, board_only["counts"]["same_piece_placement_different_turn_or_rights"])
        self.assertIn("not a similarity search", board_only["match_semantics"]["same_piece_placement_different_turn_or_rights"])

    def test_corrupt_json_is_recorded_and_scan_continues(self):
        bad = self.root / "data" / "video-intake" / ("c" * 24)
        bad.mkdir(parents=True)
        (bad / "media.json").write_text("{broken", encoding="utf-8")
        report = build_index(self.root, self.db)
        self.assertEqual(2, report["counts"]["tutorials"])
        self.assertGreaterEqual(report["counts"]["failures"], 1)
        self.assertEqual(2, len(list_tutorials(self.db)))

    def test_illegal_node_fen_is_recorded_as_failure(self):
        graph_path = self.root / "data" / "video-parses" / self.sha / "result" / "graph.json"
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        graph["nodes"].append({"id": "bad-node", "tree": 1, "fen": "not a fen"})
        self._write(graph_path, graph)
        report = build_index(self.root, self.db)
        self.assertEqual(1, report["quality"]["invalid_fen_nodes"])
        failures = self._read_failures()
        self.assertTrue(any("invalid FEN for node bad-node" in error for _path, error in failures))

    def _read_failures(self):
        import sqlite3

        connection = sqlite3.connect(self.db)
        try:
            return connection.execute("SELECT source_path,error FROM failures").fetchall()
        finally:
            connection.close()

    def test_rebuild_reports_changed_and_deleted_sources_without_stale_tutorial(self):
        build_index(self.root, self.db)
        media = self.root / "data" / "video-intake" / self.tutorial_id / "media.json"
        data = json.loads(media.read_text(encoding="utf-8"))
        data["title"] = "Updated title"
        self._write(media, data)
        updated = build_index(self.root, self.db)
        self.assertIn(f"data/video-intake/{self.tutorial_id}/media.json", updated["source_changes"]["changed_or_new"])
        self.assertEqual("Updated title", list_tutorials(self.db)[0]["title"])

        for folder in [self.root / "data" / "video-intake" / self.tutorial_id,
                       self.root / "data" / "tutorial-pages" / self.tutorial_id]:
            for path in sorted(folder.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            folder.rmdir()
        removed = build_index(self.root, self.db)
        self.assertEqual([], list_tutorials(self.db))
        self.assertEqual([self.tutorial_id], removed["source_changes"]["stale_tutorial_ids_removed"])


if __name__ == "__main__":
    unittest.main()