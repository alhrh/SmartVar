"""Verify that parallel collection preserves completed response and strategy checkpoints."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import parallel_live as parallel
import run
from smartvar import LEVELS, read_json, write_json


class ParallelResumeTest(unittest.TestCase):
    def test_preserves_checkpoints_and_recreates_full_comparison(self):
        with TemporaryDirectory() as folder:
            args = SimpleNamespace(output=Path(folder), provider="fixture")
            sample = [
                dict(id=f"T{i:03}", kind="synthetic", source=f"repo{i % 5}",
                     reference="example", **dict.fromkeys(LEVELS, f"context-{i}"))
                for i in range(120)
            ]
            done, partial = sample[:2]
            event = dict(sufficient=True, grounded=True, attempts=[], seconds=0, candidates=[])
            done_events = {level: dict(event, level=level) for level in LEVELS}
            saved = args.output / "results.json"
            original = list(run.evaluate(done, done_events))
            write_json(saved, original)
            for level, item in done_events.items():
                write_json(parallel.response_path(args, done, level), item)
                write_json(parallel.event_path(args, done, level), item)
            partial_path = parallel.response_path(args, partial, "C1")
            write_json(partial_path, dict(event, level="C1", suggested_names=[]))
            saved_response = partial_path.read_bytes()
            requests = Counter()
            active = Counter()
            guard = Lock()

            def collect(args, row, level, budget):
                budget.take()
                with guard:
                    requests[row["id"], level] += 1
                return dict(event, level=level, suggested_names=[])

            def validate(args, java, row, response, prior, run_key):
                with guard:
                    active[row["source"]] += 1
                    self.assertEqual(active[row["source"]], 1)
                time.sleep(.001)
                with guard:
                    active[row["source"]] -= 1
                return dict(response, validation_seconds=0)

            with patch("run.collect_level", side_effect=collect), patch("run.validate_level", side_effect=validate),                     patch("builtins.print"):
                parallel.collect_cases(args, None, sample, "test", run.RequestBudget(356), {})
            self.assertEqual(len(read_json(saved)), 600)
            self.assertEqual(read_json(saved)[:5], original)
            self.assertEqual(partial_path.read_bytes(), saved_response)
            self.assertEqual(requests, Counter({(r["id"], level): 1 for r in sample[1:] for level in LEVELS
                                               if (r["id"], level) != (partial["id"], "C1")}))
            self.assertEqual(len(list(args.output.glob("checkpoints/*/*.response.json"))), 360)

    def test_paused_budget_blocks_new_requests(self):
        budget = parallel.SharedBudget(run.RequestBudget(10))
        budget.take()
        budget.stop(run.CollectionPaused("http_429", wait_until=120))
        with self.assertRaises(run.CollectionPaused) as caught:
            budget.take()
        self.assertEqual(caught.exception.wait_until, 120)
        self.assertEqual(budget.used, 1)


if __name__ == "__main__":
    unittest.main()
