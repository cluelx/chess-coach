import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from audit import audit_qa, findings, iter_jsonl, unsafe_path, _nested_archive


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name)
        self.outer = self.root / "fixture.zip"

    def tearDown(self):
        self.temp.cleanup()

    def test_jsonl_corruption_and_duplicate_id_are_counted(self):
        with zipfile.ZipFile(self.outer, "w") as archive:
            archive.writestr("rows.jsonl", '{"id":1}\nnot-json\n{"id":1}\n')
        with zipfile.ZipFile(self.outer) as archive:
            rows = list(iter_jsonl(archive, "rows.jsonl", full=True))
        self.assertEqual(3, len(rows))
        self.assertIn("__audit_error__", rows[1][1])
        self.assertEqual([1, 1], [row["id"] for _, row in (rows[0], rows[2])])

    def test_qa_duplicate_ids_and_metadata_gaps(self):
        question = {"question_id": 9, "title": "Q", "body": "<p>x</p>", "owner": {}, "link": None,
                    "creation_date": None, "content_license": None}
        answer = {"answer_id": 12, "question_id": 9, "body": "<p>a</p>", "owner": {},
                  "creation_date": None, "content_license": None}
        with zipfile.ZipFile(self.outer, "w") as archive:
            archive.writestr("raw/qa/questions/1.json", json.dumps({"items": [question, question]}))
            archive.writestr("raw/qa/answers/1.json", json.dumps({"items": [answer]}))
        with zipfile.ZipFile(self.outer) as archive:
            result = audit_qa(archive, ["raw/qa/questions/1.json", "raw/qa/answers/1.json"])
        self.assertEqual(2, result["questions"]["original_records"])
        self.assertEqual(1, result["questions"]["deduplicated_records"])
        self.assertEqual(1, result["questions"]["duplicate_id_rows"])
        self.assertEqual(2, result["questions"]["missing_metadata_counts"]["author"])
        self.assertEqual(1, result["answers"]["missing_metadata_counts"]["original_link"])

    def test_nested_zip_path_traversal_is_detected_without_extraction(self):
        nested_buffer = io.BytesIO()
        with zipfile.ZipFile(nested_buffer, "w") as nested:
            nested.writestr("../escape.txt", "no extraction")
        with zipfile.ZipFile(self.outer, "w") as outer:
            outer.writestr("raw/books/sample.zip", nested_buffer.getvalue())
        with zipfile.ZipFile(self.outer) as outer:
            result = _nested_archive(outer, "raw/books/sample.zip", full=True)
        self.assertTrue(any(unsafe_path(name) for name in result["unsafe_paths"]))
        self.assertEqual("invalid", result["status"])
        self.assertFalse((self.root.parent / "escape.txt").exists())

    def test_manifest_directory_path_with_real_children_is_not_missing(self):
        manifest = [{"path": "collection/raw/praxis/dataset", "status": "complete", "group": "praxis"}]
        inventory = [{"path": "raw/praxis/dataset/README.md"}]
        result = findings(manifest, inventory, [], {"tactical_puzzles": {"status": "present"}})
        self.assertFalse(any(item["kind"] == "manifest_success_but_missing_file" for item in result))


if __name__ == "__main__":
    unittest.main()