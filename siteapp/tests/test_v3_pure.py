"""Pure-Python tests for the v3 code runner, diagram engine and AI JSON helpers (no DB, no network)."""
import os
import unittest
from unittest import mock

from siteapp import code_runner, diagram_engine
from siteapp.ai_engine import extract_json, strip_reasoning


class CodeRunnerTests(unittest.TestCase):
    def test_language_registry(self):
        self.assertGreaterEqual(len(code_runner.LANGUAGES), 30)
        for key in ("python", "java", "vbnet", "c", "cpp", "csharp", "javascript", "html", "sql"):
            self.assertIn(key, code_runner.LANGUAGES)
        self.assertEqual(code_runner.resolve("VB.NET")["key"], "vbnet")
        self.assertEqual(code_runner.resolve("c#")["key"], "csharp")
        self.assertIsNone(code_runner.resolve("klingon"))

    def test_no_backend_is_browser_only(self):
        with mock.patch.dict(os.environ, {"CODE_RUNNER_BACKEND": "", "PISTON_URL": "", "JUDGE0_URL": ""}):
            res = code_runner.run_code("java", "class Main{}")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("browser_only"))

    def test_run_tests_compares_output(self):
        fake = {"ok": True, "stdout": "5\n", "stderr": "", "compile_output": "", "status": "OK"}
        with mock.patch.object(code_runner, "run_code", return_value=fake):
            results = code_runner.run_tests("python", "print(5)", [
                {"input": "2 3", "expected": "5"}, {"input": "1 1", "expected": "2", "hidden": True}])
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])
        self.assertEqual(results[1]["expected"], "")  # hidden details never leak

    def test_code_size_limit(self):
        res = code_runner.run_code("python", "x" * (70 * 1024))
        self.assertFalse(res["ok"])


class DiagramEngineTests(unittest.TestCase):
    def test_clean_source_strips_fences(self):
        src = diagram_engine.clean_source("Sure!\n```mermaid\nflowchart TD\n A-->B\n```\nHope it helps")
        self.assertTrue(src.startswith("flowchart TD"))
        self.assertTrue(diagram_engine.looks_valid(src, "flowchart"))
        self.assertFalse(diagram_engine.looks_valid(src, "erd"))

    def test_offline_fallbacks_are_valid(self):
        for kind in diagram_engine.HEADERS:
            src = diagram_engine.fallback("Students enrol in many courses. Teachers teach many courses.", kind)
            self.assertTrue(diagram_engine.looks_valid(src, kind), kind)

    def test_erd_relationships(self):
        src = diagram_engine.fallback_erd("Customers place many orders. Orders contain many products and products appear in many orders.")
        self.assertIn("CUSTOMER ||--o{ ORDER", src)
        self.assertIn("int customer_id PK", src)

    def test_generate_without_ai_uses_template(self):
        with mock.patch("siteapp.ai_engine.ai_chat", return_value=None):
            src, engine = diagram_engine.generate_diagram("Input a number, if it is even print even otherwise print odd", "flowchart")
        self.assertEqual(engine, "offline-template")
        self.assertIn("flowchart", src)


class AIHelperTests(unittest.TestCase):
    def test_extract_json(self):
        self.assertEqual(extract_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(extract_json('<think>hmm</think> {"questions": []}'), {"questions": []})
        self.assertIsNone(extract_json("no json here"))
        self.assertEqual(strip_reasoning("<think>x</think>Hi"), "Hi")


if __name__ == "__main__":
    unittest.main()
