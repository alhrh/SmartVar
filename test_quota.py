import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import gemini_preflight
from smartvar import read_json

from evaluate import measured_collection, summarize
from run import CollectionPaused, RequestBudget, evaluate, load_response

ROW = dict(id="T1", kind="synthetic", source="mock", reference="sample",
           C1="return var1;", C2="return var1;", C3="return var1;")
ARGS = SimpleNamespace(provider="gemini", model="mock", attempts=4, timeout=1)


def reply(tokens):
    return io.BytesIO(json.dumps({
        "candidates": [{"content": {"parts": [{"text": json.dumps(
            dict(names=["sample"], sufficient=True, evidence=["return var1;"]))}]}}],
        "usageMetadata": {"totalTokenCount": tokens},
    }).encode())


class QuotaTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, {"GEMINI_API_KEY": "mock-only"})
        env.start()
        self.addCleanup(env.stop)

    def path(self, level):
        return self.root / "checkpoints/T1" / f"{level}.response.json"

    def test_budget_quota_wait_resume_and_success_preservation(self):
        limited = HTTPError("https://example.invalid", 429, "", {"Retry-After": "60"}, None)
        with patch("run.urllib.request.urlopen", side_effect=[reply(100), limited, reply(200)]) as api:
            budget = RequestBudget(1)
            load_response(ARGS, ROW, "C1", self.path("C1"), budget)
            successful_bytes = self.path("C1").read_bytes()
            with self.assertRaisesRegex(CollectionPaused, "request_budget"):
                load_response(ARGS, ROW, "C2", self.path("C2"), budget)
            self.assertEqual(api.call_count, 1)
            with patch("run.time.time", return_value=100):
                with self.assertRaisesRegex(CollectionPaused, "http_429"):
                    load_response(ARGS, ROW, "C2", self.path("C2"), RequestBudget(2))
                with self.assertRaisesRegex(CollectionPaused, "retry_after"):
                    load_response(ARGS, ROW, "C2", self.path("C2"), RequestBudget(2))
            self.assertFalse(self.path("C2").exists())
            self.assertEqual(measured_collection(self.root, {})["http_429_responses"], 1)
            with patch("run.time.time", return_value=161):
                load_response(ARGS, ROW, "C2", self.path("C2"), RequestBudget(2))
            load_response(ARGS, ROW, "C1", self.path("C1"), RequestBudget(0))
            self.assertEqual(self.path("C1").read_bytes(), successful_bytes)
            self.assertEqual(api.call_count, 3)
            observed = measured_collection(self.root, {})
            self.assertEqual(observed["http_429_responses"], 1)
            self.assertEqual(observed["reported_total_tokens"], 300)
            self.assertEqual(observed["logged_http_attempts"], 3)

    def test_retry_uses_budget_and_stays_resumable(self):
        unavailable = HTTPError("https://example.invalid", 503, "", {}, None)
        with patch("run.urllib.request.urlopen", side_effect=[unavailable, reply(123)]) as api:
            with self.assertRaisesRegex(CollectionPaused, "request_budget"):
                load_response(ARGS, ROW, "C1", self.path("C1"), RequestBudget(1))
            self.assertFalse(self.path("C1").exists())
            result = load_response(ARGS, ROW, "C1", self.path("C1"), RequestBudget(1))
            self.assertEqual(api.call_count, 2)
            self.assertEqual(result["earlier_collection_attempts"][0]["status"], 503)

    def test_preflight_persists_usage_and_quota_without_key(self):
        receipt = self.root / "receipt.json"
        cli = ["gemini_preflight.py", "--rpm", "5", "--tpm", "10000", "--rpd", "50",
               "--confirm-free-no-billing", "--output", str(receipt)]
        response = {"reply": {"names": ["sample"]}, "attempts": [
            {"usage": {"input": 8100, "total": 8200}}], "seconds": 0.5}
        with patch("sys.argv", cli), patch("gemini_preflight.get_reply", return_value=response) as call:
            gemini_preflight.main()
        self.assertEqual(call.call_count, 1)
        result = read_json(receipt)
        self.assertEqual(result["quota_from_ai_studio"], {"rpm": 5, "tpm": 10000, "rpd": 50})
        self.assertEqual(result["usage"]["input"], 8100)
        self.assertNotIn("mock-only", receipt.read_text())

    def test_replay_charges_only_reached_levels(self):
        levels = {f"C{i}": dict(level=f"C{i}", sufficient=True, grounded=i >= 2, seconds=i,
                                attempts=[{"usage": {"total": 100 * i}}],
                                candidates=[dict(name="sample", state="pass", validation_seconds=5)])
                  for i in range(1, 4)}
        strategies = {r["mode"]: summarize([r]) for r in evaluate(ROW, levels)}
        self.assertEqual(strategies["adaptive"]["replay_reported_total_tokens"], 300)
        self.assertEqual(strategies["adaptive"]["replay_mean_model_seconds"], 3)
        self.assertEqual(strategies["adaptive"]["replay_mean_validation_seconds"], 5)
        self.assertEqual(strategies["adaptive_no_evidence"]["replay_reported_total_tokens"], 100)
        self.assertEqual(strategies["fixed_C3"]["replay_reported_total_tokens"], 300)


if __name__ == "__main__":
    unittest.main()
