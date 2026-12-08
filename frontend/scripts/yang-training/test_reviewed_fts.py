import copy
import unittest

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location("reviewed_fts", Path(__file__).with_name("rank-reviewed-fts.py"))
fts = module_from_spec(spec)
spec.loader.exec_module(fts)


class ReviewedFtsTest(unittest.TestCase):
    def setUp(self):
        self.docs = [
            {"id": "a", "text": "山水書 · 序：修訂書目"},
            {"id": "b", "text": "海洋書 · 引：海魚圖鑑"},
        ]

    def row(self, query):
        return {"id": "q", "query": query, "allReviewed": self.docs, "fixedLexicalTop4": self.docs[:1]}

    def test_missing_evidence_can_enter_only_from_the_wider_pool(self):
        result, = fts.rank_plan([self.row('海魚" NOT * )')])
        self.assertEqual(result["allReviewed"], ["b", "a"])
        self.assertEqual(result["allReviewedMatches"], 1)
        self.assertEqual(result["fixedLexicalTop4Matches"], 0)

    def test_no_terms_is_not_a_match(self):
        result, = fts.rank_plan([self.row("OR 123 : + 漢，字")])
        self.assertEqual(result["allReviewedMatches"], 0)
        self.assertEqual(result["allReviewed"], ["a", "b"])

    def test_missing_duplicate_or_altered_candidates_are_rejected(self):
        plan = [self.row("海魚")]
        for damaged in [
            [*plan, copy.deepcopy(plan[0])],
            [{**plan[0], "fixedLexicalTop4": [self.docs[0]] * 2}],
            [{**plan[0], "fixedLexicalTop4": [{"id": "a", "text": "更改"}]}],
            [{**plan[0], "fixedLexicalTop4": [{"id": "c", "text": "錯誤"}]}],
        ]:
            with self.subTest(damaged=damaged), self.assertRaises(ValueError):
                fts.rank_plan(damaged)
