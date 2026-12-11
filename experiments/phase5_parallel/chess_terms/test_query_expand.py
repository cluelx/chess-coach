"""Tests for the term table and the deterministic query expander.

Run::

    python -m unittest discover -s experiments/phase5_parallel/chess_terms -p "test_*.py" -v

The suite mixes three groups on purpose: normal hits, ambiguous input, and
inputs that must *not* hit (false-positive guards).
"""
from __future__ import annotations

import json
import sys
import unittest
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from query_expand import expand_query, load_terms  # noqa: E402

DOC = load_terms()
TERMS = {t["id"]: t for t in DOC["terms"]}


def ids(result: dict) -> list[str]:
    return [m["term_id"] for m in result["matches"]]


def reasons(result: dict) -> list[str]:
    return [a["reason"] for a in result["ambiguities"]]


class TestTermTable(unittest.TestCase):
    def test_schema(self):
        self.assertEqual(DOC["schema"], "chess-terms-v1")
        self.assertEqual(DOC["languages"], ["zh", "en"])

    def test_ids_are_unique_and_shaped(self):
        raw = [t["id"] for t in DOC["terms"]]
        self.assertEqual(len(raw), len(set(raw)))
        for tid in raw:
            self.assertRegex(tid, r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")

    def test_categories_known(self):
        for term in DOC["terms"]:
            self.assertIn(term["category"], DOC["categories"])

    def test_every_term_has_provenance(self):
        for term in DOC["terms"]:
            for field in ("zh", "en", "aliases"):
                origin = term["provenance"][field]["origin"]
                self.assertIn(origin, {"project_code_verbatim", "dataset_verbatim",
                                       "human_maintained"}, term["id"])
                self.assertTrue(term["provenance"][field]["ref"], term["id"])

    def test_human_translations_are_marked(self):
        # Zulu: a translated opening name that no dataset provides verbatim.
        term = TERMS["opening.nimzo_indian"]
        self.assertEqual(term["provenance"]["zh"]["origin"], "human_maintained")
        self.assertEqual(term["provenance"]["en"]["origin"], "dataset_verbatim")
        # And a name taken from the project code is labelled as such.
        self.assertEqual(TERMS["opening.spanish"]["provenance"]["zh"]["origin"],
                         "project_code_verbatim")
        self.assertEqual(TERMS["tactic.fork"]["provenance"]["zh"]["origin"],
                         "project_code_verbatim")

    def test_aliases_are_long_enough(self):
        for term in DOC["terms"]:
            for alias in term["aliases"]["zh"]:
                self.assertGreaterEqual(len(alias), 2, term["id"])
            for alias in term["aliases"]["en"]:
                self.assertGreaterEqual(len(alias), 3, term["id"])

    def test_broader_narrower_are_consistent(self):
        for term in DOC["terms"]:
            for narrower in term["relations"]["narrower"]:
                self.assertEqual(TERMS[narrower]["relations"]["broader"], term["id"])
            broader = term["relations"]["broader"]
            if broader:
                self.assertIn(term["id"], TERMS[broader]["relations"]["narrower"])

    def test_relations_are_acyclic(self):
        for term in DOC["terms"]:
            seen, cur = {term["id"]}, term["relations"]["broader"]
            while cur:
                self.assertNotIn(cur, seen, term["id"])
                seen.add(cur)
                cur = TERMS[cur]["relations"]["broader"]

    def test_related_is_symmetric(self):
        for term in DOC["terms"]:
            for other in term["relations"]["related"]:
                self.assertIn(term["id"], TERMS[other]["relations"]["related"])

    def test_variation_is_never_an_alias_of_its_family(self):
        for term in DOC["terms"]:
            names = {term["zh"], term["en"].casefold(),
                     *term["aliases"]["zh"],
                     *[a.casefold() for a in term["aliases"]["en"]]}
            cur = term["relations"]["broader"]
            while cur:
                parent = TERMS[cur]
                self.assertNotIn(parent["zh"], names, term["id"])
                self.assertNotIn(parent["en"].casefold(), names, term["id"])
                cur = parent["relations"]["broader"]

    def test_dataset_names_are_verified(self):
        for term in DOC["terms"]:
            if term["links"]["dataset_name"]:
                self.assertTrue(term["links"]["dataset_eco"], term["id"])
        self.assertEqual(DOC["unresolved_sources"]["dataset"], [])

    def test_theme_ids_flag_package_presence(self):
        missing = [t["id"] for t in DOC["terms"]
                   if t["links"]["theme"] and not t["links"]["theme_in_package"]]
        # Themes that live only in the project's THEME_CN must stay visible instead
        # of silently pretending the package verified them.
        self.assertEqual(sorted(missing), sorted([
            "endgame.perpetual_check", "mate.support",
            "rule.castling_long", "rule.castling_short", "tactic.overloading"]))

    def test_no_alias_collisions(self):
        self.assertEqual(DOC["alias_conflicts"], [])

    def test_coverage_minimums(self):
        stats = DOC["stats"]
        self.assertGreaterEqual(stats["terms"], 100)
        for cat in ("tactic", "strategy", "endgame", "mate", "opening"):
            self.assertGreaterEqual(stats["by_category"].get(cat, 0), 10, cat)


class TestExpandNormal(unittest.TestCase):
    def test_chinese_opening(self):
        r = expand_query("西班牙开局")
        self.assertEqual(ids(r), ["opening.spanish"])
        self.assertIn("西班牙开局", r["search_terms"]["zh"])
        self.assertIn("Ruy Lopez", r["search_terms"]["en"])

    def test_english_name(self):
        r = expand_query("Ruy Lopez")
        self.assertEqual(ids(r), ["opening.spanish"])

    def test_english_is_case_insensitive(self):
        r = expand_query("RUY LOPEZ")
        self.assertEqual(ids(r), ["opening.spanish"])
        self.assertEqual(r["matches"][0]["matched_alias"], "RUY LOPEZ")

    def test_fullwidth_input_is_normalised(self):
        r = expand_query("Ｒｕｙ　Ｌｏｐｅｚ")
        self.assertEqual(ids(r), ["opening.spanish"])

    def test_two_terms_in_one_sentence(self):
        r = expand_query("伦敦体系怎么搭兵形")
        self.assertEqual(ids(r), ["opening.london", "strategy.pawn_structure"])
        self.assertIn("pawn skeleton", r["search_terms"]["en"])

    def test_tactics_pair(self):
        r = expand_query("牵制和击双的区别")
        self.assertEqual(ids(r), ["tactic.pin", "tactic.fork"])
        self.assertEqual(r["search_terms"]["themes"], ["pin", "fork"])
        self.assertEqual(r["search_terms"]["knowledge_points"], ["k07", "k06"])

    def test_english_theme_name(self):
        r = expand_query("back rank mate")
        self.assertEqual(ids(r), ["mate.back_rank"])
        self.assertEqual(r["search_terms"]["zh"], ["底线杀"])

    def test_chinese_mate_english_hint(self):
        r = expand_query("底线杀")
        self.assertIn("back-rank mate", r["search_terms"]["en"])

    def test_zugzwang_transliteration(self):
        r = expand_query("楚茨旺格")
        self.assertEqual(ids(r), ["endgame.zugzwang"])

    def test_alias_match(self):
        r = expand_query("双叉")
        self.assertEqual(ids(r), ["tactic.fork"])
        self.assertEqual(r["matches"][0]["match_type"], "alias_zh")

    def test_english_alias_with_apostrophe_variants(self):
        self.assertEqual(ids(expand_query("Queens Gambit")), ["opening.queens_gambit"])
        self.assertEqual(ids(expand_query("Queen's Gambit")), ["opening.queens_gambit"])

    def test_xray_separator_variants(self):
        for text in ("X-Ray attack", "x ray attack", "X光攻击"):
            self.assertEqual(ids(expand_query(text)), ["tactic.xray"], text)

    def test_prefix_match_for_unique_opening(self):
        r = expand_query("西西里")
        self.assertEqual(ids(r), ["opening.sicilian"])
        self.assertEqual(r["matches"][0]["match_type"], "prefix_zh")
        self.assertEqual(r["search_terms"]["zh"], ["西西里防御"])

    def test_broader_is_exposed_for_review(self):
        r = expand_query("纳道尔夫")
        self.assertEqual(ids(r), ["opening.najdorf"])
        self.assertEqual(r["matches"][0]["relations"]["broader"], "opening.sicilian")


class TestAmbiguity(unittest.TestCase):
    def test_shared_prefix_between_endgame_and_opening(self):
        r = expand_query("菲利多尔")
        self.assertIn("prefix_of_other_term", reasons(r))
        self.assertEqual(len(r["ambiguities"]), 1)
        candidates = {c["term_id"] for c in r["ambiguities"][0]["candidates"]}
        self.assertEqual(candidates, {"endgame.philidor", "opening.philidor_defense"})

    def test_disambiguated_philidor(self):
        self.assertEqual(ids(expand_query("菲利多尔局面")), ["endgame.philidor"])
        self.assertEqual(ids(expand_query("菲利多尔防御")), ["opening.philidor_defense"])

    def test_indian_prefix_points_at_family_and_lists_others(self):
        r = expand_query("印度")
        self.assertEqual(ids(r), ["opening.indian"])
        self.assertIn("common_substring", reasons(r))
        candidates = {c["term_id"] for c in r["ambiguities"][0]["candidates"]}
        self.assertIn("opening.nimzo_indian", candidates)
        self.assertIn("opening.kings_indian", candidates)

    def test_wing_is_not_guessed(self):
        r = expand_query("王翼")
        self.assertEqual(ids(r), [])
        self.assertIn("common_substring", reasons(r))
        self.assertEqual([u["text"] for u in r["unrecognized"]], ["王翼"])

    def test_flagged_term_reports_ambiguity(self):
        r = expand_query("先手")
        self.assertEqual(ids(r), ["strategy.tempo"])
        self.assertIn("term_flagged", reasons(r))

    def test_bishop_pair_vs_double_bishop_mate(self):
        self.assertEqual(ids(expand_query("双象")), ["strategy.two_bishops"])
        self.assertIn("prefix_of_other_term", reasons(expand_query("双象")))
        r = expand_query("双象杀")
        self.assertEqual(ids(r), ["mate.double_bishop"])
        self.assertEqual(r["ambiguities"], [])

    def test_ambiguity_entries_carry_candidates(self):
        for field in ("term_id", "zh", "en", "category", "kind"):
            self.assertIn(field, expand_query("印度")["ambiguities"][0]["candidates"][0])


class TestConstraints(unittest.TestCase):
    def test_local_only_is_kept(self):
        r = expand_query("只查本地：西西里防御的牵制")
        self.assertEqual(r["scope"], "local")
        self.assertEqual([c["type"] for c in r["constraints"]], ["local_only"])
        self.assertEqual(r["raw_queries"], ["只查本地：西西里防御的牵制"])
        self.assertEqual(ids(r), ["opening.sicilian", "tactic.pin"])
        for terms in r["search_terms"].values():
            self.assertNotIn("只查本地", terms)

    def test_offline_constraint(self):
        r = expand_query("不要联网，帮我找王翼印度防御")
        self.assertEqual(r["scope"], "local")
        self.assertEqual(ids(r), ["opening.kings_indian"])

    def test_own_games_constraint(self):
        r = expand_query("只看我的对局里的孤兵")
        self.assertIn("own_games_only", [c["type"] for c in r["constraints"]])
        self.assertEqual(ids(r), ["strategy.isolated_pawn"])

    def test_constraint_words_are_not_expanded(self):
        r = expand_query("本地题库里的车残局")
        self.assertEqual(ids(r), ["endgame.rook_endgame"])
        self.assertNotIn("本地题库", r["search_terms"]["zh"])
        self.assertEqual(r["scope"], "local")

    def test_no_constraint_means_unspecified_scope(self):
        self.assertEqual(expand_query("西西里防御")["scope"], "unspecified")


class TestFalsePositives(unittest.TestCase):
    def test_english_stem_does_not_match(self):
        self.assertEqual(ids(expand_query("pinned piece")), [])
        self.assertEqual(ids(expand_query("forklift")), [])

    def test_word_inside_longer_word_does_not_match(self):
        self.assertEqual(ids(expand_query("workspace settings")), [])

    def test_chinese_non_chess_sentence(self):
        r = expand_query("请帮我打开文件")
        self.assertEqual(ids(r), [])

    def test_shorter_notion_is_not_absorbed_by_longer_term(self):
        r = expand_query("后翼弃兵")
        self.assertEqual(ids(r), ["opening.queens_gambit"])
        self.assertNotIn("tactic.sacrifice", ids(r))

    def test_kings_gambit_is_not_queens_gambit(self):
        self.assertEqual(ids(expand_query("王翼弃兵")), ["opening.kings_gambit"])

    def test_checkmate_does_not_hit_check(self):
        r = expand_query("checkmate")
        self.assertEqual(ids(r), ["rule.checkmate"])

    def test_draw_word_boundary(self):
        self.assertEqual(ids(expand_query("drawing conclusions")), [])
        self.assertEqual(ids(expand_query("draw")), ["rule.draw"])

    def test_single_chinese_character_is_ignored(self):
        self.assertEqual(ids(expand_query("马")), [])

    def test_rook_endgame_beats_endgame(self):
        r = expand_query("车残局")
        self.assertEqual(ids(r), ["endgame.rook_endgame"])


class TestEdgeCases(unittest.TestCase):
    def test_empty_query(self):
        r = expand_query("")
        self.assertEqual(r["matches"], [])
        self.assertEqual(r["raw_queries"], [])

    def test_punctuation_only(self):
        self.assertEqual(ids(expand_query("？？？")), [])

    def test_traditional_chinese_is_not_translated(self):
        # Documented limitation: the table is simplified-Chinese only.
        r = expand_query("納道爾夫")
        self.assertEqual(ids(r), [])
        self.assertEqual([u["text"] for u in r["unrecognized"]], ["納道爾夫"])

    def test_unrecognised_text_is_kept_verbatim(self):
        r = expand_query("西班牙开局会不会被翻盘")
        self.assertIn("西班牙开局", [m["matched_alias"] for m in r["matches"]])
        self.assertIn("会不会被翻盘", [u["text"] for u in r["unrecognized"]])
        self.assertEqual(r["raw_queries"], ["西班牙开局会不会被翻盘"])

    def test_expansion_is_capped(self):
        text = "牵制击双闪将引离引入过渡着腾挪拦截过载弃子困子静着"
        r = expand_query(text, max_terms=3)
        self.assertEqual(len(r["search_terms"]["zh"]), 3)
        self.assertTrue(r["truncated"]["zh"])
        self.assertEqual(len(r["matches"]), 12)  # matches stay complete

    def test_default_cap_respected(self):
        r = expand_query("牵制击双闪将引离引入过渡着腾挪拦截过载弃子困子静着")
        for value in r["search_terms"].values():
            self.assertLessEqual(len(value), 12)

    def test_no_model_calls(self):
        self.assertEqual(expand_query("牵制")["meta"]["model_calls"], 0)

    def test_deterministic(self):
        a = expand_query("西班牙开局的牵制")
        b = expand_query("西班牙开局的牵制")
        self.assertEqual(json.dumps(a, ensure_ascii=False, sort_keys=True),
                         json.dumps(b, ensure_ascii=False, sort_keys=True))

    def test_result_is_json_serialisable(self):
        payload = json.dumps(expand_query("双象杀与后翼弃兵"), ensure_ascii=False)
        self.assertIn("mate.double_bishop", payload)
        self.assertEqual(unicodedata.normalize("NFC", payload), payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
