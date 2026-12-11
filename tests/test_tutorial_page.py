import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import tutorial_page as tp
from src.sdk_tools import register_tools

SAMPLE = "7a5d6ac1eb6e1a585f7ae43e"   # London sample kept in data/ for regression
PARSE = Path("data") / "video-parses" / "83b7a1219157f01b2a608f320e66860a296767868c82ff0d6c4e1523da5bf212"


def fake_intake(root, artifact_id, media_extra=None, with_transcript=True, with_graph=False):
    folder = Path(root) / artifact_id
    folder.mkdir(parents=True)
    media = {"sha256": "ef" * 32, "file": "v.mkv", "video_id": "BVtest_p1",
             "title": "fixture", "media_completeness": {"status": "duration_verified"},
             "board_verified": False}
    media.update(media_extra or {})
    (folder / "media.json").write_text(json.dumps(media), encoding="utf-8")
    if with_transcript:
        (folder / "transcript.json").write_text(json.dumps({"segments": []}), encoding="utf-8")
    if with_graph:
        result = Path(root) / "parses" / media["sha256"] / "result"
        result.mkdir(parents=True)
        (result / "graph.json").write_text(json.dumps({"nodes": []}), encoding="utf-8")
    return folder


class TutorialPageBuildTests(unittest.TestCase):
    def test_invalid_artifact_id_rejected(self):
        for bad in ("../escape", "ABCDEF0123456789abcdef01", "abc", ""):
            with self.assertRaises(ValueError):
                tp.ensure_page(bad)

    def test_unknown_artifact_reports_missing_intake(self):
        with self.assertRaisesRegex(FileNotFoundError, "acquire_video_transcript"):
            tp.ensure_page("0" * 24)

    def test_incomplete_media_refused_before_alignment(self):
        with tempfile.TemporaryDirectory(dir=".tmp") as tmp:
            fake_intake(tmp, "a" * 24, {"media_completeness": {"status": "unknown"}})
            with patch("src.tutorial_page.INTAKE_DIR", Path(tmp)):
                with self.assertRaisesRegex(ValueError, "完整性"):
                    tp.ensure_page("a" * 24)

    def test_missing_graph_points_to_parse_tool(self):
        with tempfile.TemporaryDirectory(dir=".tmp") as tmp:
            fake_intake(tmp, "b" * 24)
            with patch("src.tutorial_page.INTAKE_DIR", Path(tmp)), \
                 patch("src.tutorial_align.INTAKE_DIR", Path(tmp)), \
                 patch("src.tutorial_align.PARSE_DIR", Path(tmp) / "parses"):
                with self.assertRaisesRegex(FileNotFoundError, "parse_chess_video"):
                    tp.ensure_page("b" * 24)

    @unittest.skipUnless((Path("data") / "video-intake" / SAMPLE / "media.json").is_file()
                         and PARSE.joinpath("result", "graph.json").is_file(),
                         "real sample artifacts are not present")
    def test_real_sample_statistics_and_cache(self):
        first = tp.ensure_page(SAMPLE)
        stats = first["stats"]
        self.assertEqual(first["url"], f"/tutorial/{SAMPLE}")
        self.assertEqual((stats["positions_total"], stats["positions_selected"]), (197, 175))
        self.assertEqual((stats["segments_total"], stats["segments_with_positions"]), (676, 168))
        self.assertEqual(stats["nodes_with_issues"], 37)
        self.assertEqual((stats["trees_total"], stats["trees_selected"]), (19, 3))
        self.assertTrue(any("board_verified=false" in w for w in first["warnings"]))
        second = tp.ensure_page(SAMPLE)
        self.assertTrue(second["cache"]["hit"])
        self.assertEqual(first["cache"]["key"], second["cache"]["key"])
        meta = json.loads((tp.PAGES / SAMPLE / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["params"], tp.PARAMS)
        self.assertTrue((tp.PAGES / SAMPLE / "alignment.json").is_file())

    @unittest.skipUnless((Path("data") / "video-intake" / SAMPLE / "media.json").is_file()
                         and PARSE.joinpath("result", "graph.json").is_file(),
                         "real sample artifacts are not present")
    def test_render_inlines_data_without_leaking_token(self):
        tp.ensure_page(SAMPLE)
        html = tp.render_page(SAMPLE)
        self.assertIn("window.TUTORIAL_DATA", html)
        self.assertIn('"intake_id": "' + SAMPLE + '"', html)
        self.assertNotIn("__TUTORIAL_DATA__", html)
        self.assertNotIn("__TUTORIAL_META__", html)
        self.assertIn("/static/tutorial/page.js", html)
        self.assertIn("/static/js/board.js", html)
        self.assertIn("/static/tutorial/variation-tree.js", html)

    def test_render_missing_page_returns_none(self):
        self.assertIsNone(tp.render_page("c" * 24))


class TutorialToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_returns_page_and_records_events(self):
        events = []
        server, names = register_tools(lambda kind, **data: events.append({"type": kind, **data}))
        self.assertIn("mcp__chess-coach__build_tutorial_page", names)

        def fake(intake_id):
            return {"url": f"/tutorial/{intake_id}", "stats": {"positions_total": 1}, "warnings": []}

        handler = server["server"].tools["build_tutorial_page"].handler
        with patch("src.tutorial_page.ensure_page", fake):
            result = await handler({"artifact_id": "a" * 24})
        payload = json.loads(result["content"][0]["text"])
        self.assertEqual(payload["url"], "/tutorial/" + "a" * 24)
        self.assertEqual([e["type"] for e in events], ["tool_started", "tool_completed"])
        self.assertEqual(events[0]["call_id"], events[-1]["call_id"])

    async def test_tool_reports_missing_prerequisite(self):
        events = []
        server, _ = register_tools(lambda kind, **data: events.append({"type": kind, **data}))

        def fake(intake_id):
            raise FileNotFoundError("缺少该视频的棋谱识别结果；请先调用 parse_chess_video")

        handler = server["server"].tools["build_tutorial_page"].handler
        with patch("src.tutorial_page.ensure_page", fake):
            result = await handler({"artifact_id": "a" * 24})
        self.assertTrue(result["isError"])
        self.assertIn("parse_chess_video", result["content"][0]["text"])
        self.assertEqual(events[-1]["type"], "tool_failed")

    async def test_tool_rejects_empty_argument(self):
        events = []
        server, _ = register_tools(lambda kind, **data: events.append({"type": kind, **data}))
        handler = server["server"].tools["build_tutorial_page"].handler
        result = await handler({"artifact_id": "   "})
        self.assertTrue(result["isError"])
        self.assertEqual(events[-1]["type"], "tool_failed")


if __name__ == "__main__":
    unittest.main()
