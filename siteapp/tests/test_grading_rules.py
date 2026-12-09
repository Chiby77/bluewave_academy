"""Pure-Python tests for the v3 grading rules (no database needed)."""
import unittest

from siteapp import grading_rules as g


class ObjectiveGradingTests(unittest.TestCase):
    def test_mcq_letter_case_insensitive(self):
        self.assertEqual(g.grade_mcq("b", "B"), 1.0)
        self.assertEqual(g.grade_mcq("a", "B"), 0.0)
        self.assertEqual(g.grade_mcq("", "B"), 0.0)

    def test_mcq_legacy_text_key(self):
        opts = {"A": "Central Processing Unit", "B": "Control Unit"}
        self.assertEqual(g.grade_mcq("a", "central processing unit", opts), 1.0)
        self.assertEqual(g.grade_mcq("b", "central processing unit", opts), 0.0)

    def test_true_false(self):
        self.assertEqual(g.grade_true_false("true", "True"), 1.0)
        self.assertEqual(g.grade_true_false("false", "t"), 0.0)
        self.assertEqual(g.grade_true_false("no", "false"), 1.0)

    def test_multi_select_partial_credit(self):
        self.assertEqual(g.grade_multi_select("A,C", "A,C"), 1.0)
        self.assertEqual(g.grade_multi_select("A", "A,C"), 0.5)
        self.assertEqual(g.grade_multi_select("A,B", "A,C"), 0.0)
        self.assertEqual(g.grade_multi_select("A,B,C", "A,C"), 0.5)
        self.assertEqual(g.grade_multi_select("", "A,C"), 0.0)

    def test_parse_letters_rejects_words(self):
        self.assertEqual(g.parse_letters('["a","c"]'), ["A", "C"])
        self.assertEqual(g.parse_letters("CPU"), [])

    def test_fill_blank_alternatives(self):
        self.assertEqual(g.grade_fill_blank("RAM", "ram"), 1.0)
        self.assertEqual(g.grade_fill_blank("main memory", "RAM", ["main memory", "primary memory"]), 1.0)
        self.assertEqual(g.grade_fill_blank("ROM", "RAM"), 0.0)
        self.assertEqual(g.grade_fill_blank("Ram", "RAM", case_sensitive=True), 0.0)
        self.assertEqual(g.grade_fill_blank("loop.", "loop|iteration"), 1.0)

    def test_fill_multiple_blanks(self):
        self.assertEqual(g.grade_fill_blank("int || float", "int || float|double"), 1.0)
        self.assertEqual(g.grade_fill_blank("int || char", "int || float|double"), 0.5)

    def test_numeric(self):
        self.assertEqual(g.grade_numeric("3.14", "3.14159", 0.01), 1.0)
        self.assertEqual(g.grade_numeric("3", "3.0"), 1.0)
        self.assertEqual(g.grade_numeric("1,024", "1024"), 1.0)
        self.assertEqual(g.grade_numeric("3/4", "0.75"), 1.0)
        self.assertEqual(g.grade_numeric("abc", "1"), 0.0)

    def test_dispatcher_and_subjective(self):
        self.assertIsNone(g.grade_objective("essay", "x", "y"))
        self.assertEqual(g.grade_objective("numeric", "10", "10"), 1.0)

    def test_negative_marking(self):
        self.assertEqual(g.marks_for(0, 4, answered=True, negative_pct=25), -1.0)
        self.assertEqual(g.marks_for(0, 4, answered=False, negative_pct=25), 0.0)
        self.assertEqual(g.marks_for(0.5, 4, answered=True, negative_pct=25), 2.0)
        self.assertEqual(g.marks_for(0, 4, answered=True, negative_pct=25, objective=False), 0.0)


class CodeAndOfflineTests(unittest.TestCase):
    def test_outputs_match(self):
        self.assertTrue(g.outputs_match("hello \r\n\n", "hello"))
        self.assertTrue(g.outputs_match("3.0", "3"))
        self.assertFalse(g.outputs_match("1\n2", "1\n3"))

    def test_score_test_results(self):
        self.assertEqual(g.score_test_results([{"passed": True}, {"passed": False}]), 0.5)
        self.assertEqual(g.score_test_results([{"passed": True, "weight": 3}, {"passed": False, "weight": 1}]), 0.75)
        self.assertEqual(g.score_test_results([]), 0.0)

    def test_offline_keyword(self):
        ref = "A compiler translates the whole source program into machine code before execution."
        good = "The compiler translates the entire source program to machine code before it runs (execution)."
        self.assertGreater(g.offline_subjective_fraction(good, ref), 0.5)
        self.assertEqual(g.offline_subjective_fraction("", ref), 0.0)
        self.assertLess(g.offline_subjective_fraction("compiler", ref), 0.3)


if __name__ == "__main__":
    unittest.main()
