import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch as mock_patch

from benchmark.__main__ import ROOT, evaluate, evaluate_native, frozen_suite, load, prompt, run_matrix, unique_keys
from benchmark.compare import compare, read
from benchmark.grader import patch
from benchmark.review import review


class Grader:
    def __init__(self):
        self.observed = []

    def observe(self, files, operation):
        self.observed.append((dict(files), operation))
        return {"check": {"valid": bool(files)}}

    def evaluate(self, ticket, files):
        return all(files.get(path) == body for path, body in ticket["reference"]["files"].items()), {}


def completion(value):
    return {"text": json.dumps(value)}


class BenchmarkTest(unittest.TestCase):
    def setUp(self):
        _, tickets = frozen_suite(ROOT / "tasks/v1/suite.json")
        self.ticket = next(ticket for ticket in tickets if ticket["kind"] == "implementation")
        self.grader = Grader()

    def test_rejects_protected_file_overwrite_and_duplicate_keys(self):
        with self.assertRaises(ValueError):
            patch(self.ticket, {"files": self.ticket["checks"]})
        with self.assertRaises(ValueError):
            json.loads('{"files":{},"files":{}}', object_pairs_hook=unique_keys)

    def test_reference_is_profile_specific_and_checks_stay_private(self):
        bare = prompt(self.ticket, "worker", "bare", "distinct context marker")
        opened = prompt(self.ticket, "worker", "reference", "distinct context marker")
        self.assertNotIn("distinct context marker", bare[0]["content"])
        self.assertIn("distinct context marker", opened[0]["content"])
        self.assertEqual(bare[1], opened[1])
        for path in self.ticket["checks"]:
            self.assertNotIn(path, bare[1]["content"])

    def test_worker_updates_and_checks_without_receiving_protected_tests(self):
        replies = iter([
            completion({"action": "write", **self.ticket["reference"]}),
            completion({"action": "test"}),
            completion({"action": "submit"}),
        ])
        messages = prompt(self.ticket, "worker", "bare", "")
        passed, _, calls = evaluate(self.ticket, "worker", messages, lambda _: next(replies),
                                    self.grader, {"worker_calls": 5})
        self.assertTrue(passed)
        self.assertEqual(len(calls), 3)
        workspace, operation = self.grader.observed[0]
        self.assertEqual(operation, "test")
        self.assertFalse(workspace.keys() & self.ticket["checks"].keys())

    def test_worker_cannot_exceed_fixed_budget(self):
        passed, evidence, calls = evaluate(
            self.ticket, "worker", [], lambda _: completion({"action": "check"}),
            self.grader, {"worker_calls": 2})
        self.assertFalse(passed)
        self.assertIn("budget", evidence["protocol_error"])
        self.assertEqual(len(calls), 2)

    def test_full_matrix_records_both_arms_tracks_and_profiles(self):
        suite_path = ROOT / "tasks/v1/suite.json"
        suite, _ = frozen_suite(suite_path)
        protocol = load(ROOT / "protocol/v1.0.json")
        config = load(ROOT / "benchmark.example.json")
        self.grader.identity = {"mode": "fixture"}

        def respond(model, messages, protocol):
            if "Each reply is one action" not in messages[0]["content"]:
                return completion(self.ticket["reference"])
            if len(messages) == 2:
                return completion({"action": "write", **self.ticket["reference"]})
            return completion({"action": "submit"})

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "first"
            args = argparse.Namespace(out=folder)
            with mock_patch("benchmark.__main__.ask", side_effect=respond), mock_patch.dict(
                "os.environ", {"BASE_ENDPOINT": "http://base/v1", "FT_ENDPOINT": "http://ft/v1"}
            ), redirect_stdout(io.StringIO()):
                self.assertEqual(run_matrix(config, protocol, args, self.grader,
                                            suite, [self.ticket], suite_path), 0)
            meta, rows = read(folder)
            self.assertEqual(len(meta["models"]), 2)
            self.assertEqual(len(rows), 8)
            self.assertTrue(all(result == "pass" for result in rows.values()))
            self.assertTrue(all(result["transitions"] == {"pass→pass": 1}
                                for result in compare(folder, folder)))

    def test_native_agent_handoff_scores_only_editable_workspace(self):
        with tempfile.TemporaryDirectory() as work:
            runner = Path(work) / "adapter.py"
            expected = self.ticket["reference"]["files"]
            runner.write_text(
                "import json, sys\nfrom pathlib import Path\n"
                "request = json.loads(Path(sys.argv[1]).read_text())\n"
                f"files = {expected!r}\n"
                "for name, text in files.items():\n"
                "    path = Path(request['workspace']) / name\n"
                "    path.parent.mkdir(parents=True, exist_ok=True)\n"
                "    path.write_text(text)\n"
                "Path(request['response']).write_text('{}')\n"
            )
            passed, evidence, calls = evaluate_native(
                self.ticket, prompt(self.ticket, "native", "bare", ""),
                {"agent_argv": [sys.executable, str(runner)]}, self.grader,
                {"native_timeout_seconds": 5}, None)
        self.assertTrue(passed)
        self.assertEqual(evidence["candidate"], {**self.ticket["start"], **expected})
        self.assertEqual(calls[0]["exit_code"], 0)

    def test_architecture_reviews_bind_exact_candidate_and_note(self):
        _, tickets = frozen_suite(ROOT / "tasks/v1/suite.json")
        ticket = next(t for t in tickets if t["section"] == "ddd-architecture")
        passed, evidence, _ = evaluate(ticket, "oneshot", [],
                                       lambda _: completion(ticket["reference"]), self.grader, {})
        self.assertTrue(passed)
        self.assertEqual(evidence["architecture_review"], "pending")
        key = {"model": "m", "track": "oneshot", "profile": "bare", "ticket": ticket["id"]}
        ratings = {name: {"score": 1, "evidence": "Model declaration and submitted rationale"}
                   for name in ticket["rubric"]}
        entry = {**key, "reviewer": "reviewer", "candidate_sha256": evidence["candidate_sha256"],
                 "decision_sha256": evidence["decision_sha256"], "ratings": ratings}
        with tempfile.TemporaryDirectory() as work:
            results, input_file = (Path(work) / name for name in ("results.jsonl", "reviews.json"))
            results.write_text(json.dumps({**key, "status": "pass", "evidence": evidence}) + "\n")
            input_file.write_text(json.dumps([entry]))
            self.assertEqual(review(results, input_file)["reviews"][0]["functional_status"], "pass")
            entry["decision_sha256"] = "modified"
            input_file.write_text(json.dumps([entry]))
            with self.assertRaisesRegex(ValueError, "decision hash mismatch"):
                review(results, input_file)

    def test_infrastructure_error_blocks_comparison(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            metadata = {"models": [{"label": "base"}], "tracks": ["oneshot"], "profiles": ["bare"],
                        "ticket_order": ["example"]}
            (folder / "run.json").write_text(json.dumps(metadata))
            row = {"model": "base", "track": "oneshot", "profile": "bare", "ticket": "example",
                   "status": "infrastructure_error"}
            (folder / "results.jsonl").write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "unscored"):
                read(folder)

    def test_site_preview_copies_match_the_frozen_suite(self):
        for path in (ROOT / "tasks/v1").glob("*.json"):
            self.assertEqual(path.read_bytes(), (ROOT / "site/examples" / path.name).read_bytes())


if __name__ == "__main__":
    unittest.main()
