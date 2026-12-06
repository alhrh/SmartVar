"""Regressions for binding, lossless edits, collision rejection, and paired decisions."""
import tempfile
from pathlib import Path
import unittest

from evaluate import subtoken_f1
from run import evaluate
from smartvar import Java, ROOT, WORK, leakage, read_json


class RenameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.java = Java(ROOT / "javaparser-core.jar")

    def edit(self, source, original="count", replacement="var1", line=0):
        with tempfile.TemporaryDirectory(dir=WORK) as directory:
            path = Path(directory) / "Sample.java"
            path.write_bytes(source.encode())
            return self.java.edit([("test", path, line, original, replacement)])["test"]

    def test_field_before_local_and_sibling_scope(self):
        source = (
            "class Sample { int count = 3;\r\n"
            "\tint work() {\r\n"
            "\t\tint seed = count;\r\n"
            "\t\tint count = seed; // count is a local now\r\n"
            "\t\tif (seed > 0) { count++; }\r\n"
            "\t\treturn count + this.count;\r\n"
            "\t}\r\n"
            "\tint other() { return count; }\r\n"
            "}\r\n"
        )
        result = self.edit(source.replace(" + this.count", ""), line=4)
        self.assertEqual(result["references"], 2)
        self.assertEqual(result["source"], source.replace("int count = seed", "int var1 = seed")
                         .replace("count++", "var1++").replace("return count + this.count", "return var1"))
        self.assertTrue(leakage("count", result["C3"]))
        self.assertNotIn("local now", result["C2"])
        self.assertIn("error", self.edit(source, line=4))

    def test_collisions_keywords_and_nested_scopes(self):
        source = "class Sample { int run(int existing) { int count = 1; return count; } }"
        for name in ("existing", "return", "1count"):
            self.assertIn("error", self.edit(source, replacement=name))
        self.assertIn("error", self.edit("class Sample { int run() { int count = 1;"
                                         "Runnable use = () -> System.out.println(count); return count; } }"))

    def test_strings_are_never_renamed(self):
        source = 'class Sample { int run() { int count = "count".length(); return count; } }'
        result = self.edit(source)
        self.assertIn('"count".length()', result["source"])
        self.assertTrue(leakage("count", result["C2"]))


class EvaluationTest(unittest.TestCase):
    def test_gate_replays_identical_level_checks(self):
        row = dict(id="test", source="fixture", kind="synthetic", reference="httpStatus")
        levels = {level: {"level": level, "grounded": level == "C2", "sufficient": True,
                          "candidates": [{"state": "pass", "name": "httpStatus"}]}
                  for level in ("C1", "C2", "C3")}
        results = {r["mode"]: r for r in evaluate(row, levels)}
        self.assertEqual(results["adaptive"]["selected_context"], "C2")
        self.assertEqual(results["adaptive_no_evidence"]["selected_context"], "C1")
        self.assertEqual(subtoken_f1("HTTPStatus", "httpStatusCode"), .8)
        self.assertEqual(subtoken_f1(None, "httpStatusCode"), 0)

    def test_real_dataset_inventory(self):
        audit = read_json(ROOT / "datasets/real_scope_audit.json")
        self.assertEqual(len({row["id"] for row in audit}), 120)
        self.assertTrue(all(row["provenance"] == "verified" for row in audit))
        for row in read_json(ROOT / "datasets/real_scope_verified.json"):
            for level in ("C1", "C2", "C3"):
                self.assertFalse(leakage(row["reference"], row[level]), (row["id"], level))


if __name__ == "__main__":
    unittest.main()
