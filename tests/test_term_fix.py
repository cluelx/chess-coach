"""Terminology correction: lexicon safety, edit validation, and end-to-end output."""
import json
import tempfile
import unittest
from pathlib import Path

from src import term_fix

SAMPLE = "7a5d6ac1eb6e1a585f7ae43e"   # 繁体，伦敦体系
SAMPLE_CN = "de0861facf3544ddd8587689"  # 简体，西班牙开局
SAMPLE_EXISTS = (term_fix.INTAKE_DIR / SAMPLE / "transcript.json").is_file()


class LexiconTests(unittest.TestCase):
    def test_opening_and_piece_mishearing(self):
        text, terms = term_fix.apply_lexicon("然後把巷走到 F4 格就形成了藍燈系統", "t")
        self.assertEqual(text, "然後把象走到 f4 格就形成了倫敦體系")
        self.assertEqual({t["wrong"] for t in terms}, {"巷", "F4", "藍燈系統"})

    def test_simplified_variant_selected(self):
        text, _ = term_fix.apply_lexicon("白方旗手用伦敦体系", "s")
        self.assertEqual(text, "白方棋手用伦敦体系")

    def test_ordinary_word_is_protected(self):
        # 小巷/好像 must survive: context anchors keep the piece rules narrow
        for source in ("這條小巷很窄", "好像有問題", "像老古董一樣"):
            text, _ = term_fix.apply_lexicon(source, "t")
            self.assertEqual(text, source, f"误改了普通词：{source}")

    def test_direction_word_is_protected(self):
        text, _ = term_fix.apply_lexicon("往這個方向b5看", "t")
        self.assertIn("方向b5", text)

    def test_piece_before_square(self):
        text, _ = term_fix.apply_lexicon("向b5也就提到了开局核心", "s")
        self.assertEqual(text, "象b5也就提到了开局核心")

    def test_coordinate_normalised(self):
        text, terms = term_fix.apply_lexicon("走這個 A6 阻止我跳", "t")
        self.assertIn("a6", text)
        self.assertEqual(terms[0]["category"], "coordinate")

    def test_castling(self):
        text, _ = term_fix.apply_lexicon("去躲一个短衣卫", "s")
        self.assertEqual(text, "去躲一个短易位")


class ValidationTests(unittest.TestCase):
    def test_accepts_term_level_fix(self):
        self.assertIsNone(term_fix.validate_edit("把像到F5", "把象到f5", "s"))

    def test_rejects_full_rewrite(self):
        reason = term_fix.validate_edit("今天我會教你如何用藍燈系統", "今天我来给大家讲解一个全新的开局体系", "t")
        self.assertIsNotNone(reason)

    def test_rejects_script_flip(self):
        reason = term_fix.validate_edit("然後把馬走到 f4 格形成體系", "然后把马走到 f4 格形成体系", "t")
        self.assertEqual(reason, "script_flipped_to_simplified")

    def test_rejects_dropped_digits(self):
        reason = term_fix.validate_edit("走馬 f6 再走 a6 然後 b5", "走马 f6 然后再走", "t")
        self.assertIsNotNone(reason)

    def test_rejects_empty(self):
        self.assertEqual(term_fix.validate_edit("abc", "   ", "s"), "empty_text")


class ContractTests(unittest.TestCase):
    def test_invalid_id(self):
        with self.assertRaises(term_fix.TermFixError):
            term_fix.fix_terms("../../etc/passwd", use_llm=False)

    def test_missing_transcript(self):
        with self.assertRaises(term_fix.TermFixError):
            term_fix.fix_terms("0" * 24, use_llm=False)


@unittest.skipUnless(SAMPLE_EXISTS, "样本产物不在本地")
class RealSampleTests(unittest.TestCase):
    def setUp(self):
        self.original = (term_fix.INTAKE_DIR / SAMPLE / "transcript.json").read_bytes()

    def test_lexicon_run_keeps_source_untouched(self):
        result = term_fix.fix_terms(SAMPLE, use_llm=False)
        self.assertGreater(result["stats"]["changed_segments"], 20)
        self.assertEqual(result["stats"]["llm_calls"], 0)
        self.assertEqual((term_fix.INTAKE_DIR / SAMPLE / "transcript.json").read_bytes(), self.original)
        for path in result["outputs"].values():
            self.assertTrue(Path(path).is_file(), path)

    def test_corrected_file_keeps_ids_and_records_original(self):
        term_fix.fix_terms(SAMPLE, use_llm=False)
        corrected = json.loads((term_fix.FIX_DIR / SAMPLE / "transcript.corrected.json")
                               .read_text(encoding="utf-8"))
        source = json.loads(self.original.decode("utf-8"))
        self.assertEqual([s["id"] for s in corrected["segments"]],
                         [s["id"] for s in source["segments"]])
        changed = [s for s in corrected["segments"] if s.get("text_original")]
        self.assertTrue(changed)
        self.assertTrue(all("text_original" in s and s["text"] != s["text_original"] for s in changed))
        self.assertEqual(corrected["terms_fix"]["schema"], term_fix.SCHEMA)

    def test_no_rule_hits_on_clean_words(self):
        # A segment without chess terms must pass through untouched.
        term_fix.fix_terms(SAMPLE, use_llm=False)
        document = json.loads((term_fix.FIX_DIR / SAMPLE / "corrections.json").read_text(encoding="utf-8"))
        touched = {e["segment_id"] for e in document["edits"]}
        source = json.loads(self.original.decode("utf-8"))
        clean = [s for s in source["segments"] if s["id"] not in touched]
        self.assertTrue(clean, "所有段落都被改动，规则过于激进")


class LlmLayerTests(unittest.TestCase):
    def setUp(self):
        self._real = term_fix._complete

    def tearDown(self):
        term_fix._complete = self._real

    def _stub(self, payload):
        term_fix._complete = lambda system, user, **kw: payload(user)

    def test_mocked_accept_and_reject(self):
        def payload(user):
            batch = json.loads(user.split("\n", 1)[1])
            first, second = batch[0], batch[1]
            return {"fixes": [
                {"id": first["id"], "after": first["text"].replace("象", "象"), "reason": "noop"},
                {"id": second["id"], "after": "完全重写的不相关句子内容", "reason": "rewrite"},
                {"id": "s999999", "after": "x", "reason": "unknown"},
            ]}
        self._stub(payload)
        fixes, rejected, calls = term_fix.llm_review(
            [{"id": "s000001", "text": "把象走到f4格"}, {"id": "s000002", "text": "这里讲一个开局思路"}], "s")
        self.assertEqual(calls, 1)
        self.assertEqual(fixes, [])
        reasons = {r["reason"] for r in rejected}
        self.assertIn("unknown_segment_id", reasons)
        self.assertTrue(any(r.startswith("rewritten_too_much") for r in reasons))

    def test_accepts_genuine_term_fix(self):
        # the guard must not kill a real term correction
        def payload(user):
            batch = json.loads(user.split("\n", 1)[1])
            target = batch[0]
            return {"fixes": [{"id": target["id"],
                              "after": "然後把象走到 f4 格形成倫敦體系",
                              "reason": "棋子: 巷→象；体系: 藍燈→倫敦"}]}
        self._stub(payload)
        fixes, rejected, _ = term_fix.llm_review(
            [{"id": "s000002", "text": "然後把巷走到 f4 格形成藍燈體系"}], "t")
        self.assertEqual(len(fixes), 1)
        self.assertEqual(fixes[0]["after"], "然後把象走到 f4 格形成倫敦體系")
        self.assertEqual(rejected, [])

    def test_model_failure_does_not_abort(self):
        def boom(user):
            raise RuntimeError("network down")
        self._stub(boom)
        fixes, rejected, _ = term_fix.llm_review([{"id": "s000001", "text": "把象走到f4格"}], "s")
        self.assertEqual(fixes, [])
        self.assertTrue(any("llm_call_failed" in r["reason"] for r in rejected))


if __name__ == "__main__":
    unittest.main()
