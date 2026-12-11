"""Offline regression contracts for the preregistered denominators and automated grader."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals/experiments/supermarket-receipt"))
import reporting
import capture
import host
import run


class ExperimentReportingTests(unittest.TestCase):
    def protocol(self, out):
        pre = out / "preflight"
        pre.mkdir(parents=True)
        (pre / "private-name.txt").write_text("ACCOUNT_MARKER", encoding="utf8")
        inputs = {"evals/experiments/supermarket-receipt/prompts/grader.md": reporting.digest(reporting.RUBRIC)}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "project"
            capture.copy_source(capture.FIXTURE, work)
            capture.repository(work)
            fixture_tree = capture.tree(work)
        data = {"orders": run.ORDERS, "inputs": inputs, "implementation_sha256": reporting.fingerprint(inputs),
                "source": {"source_sha256": reporting.fingerprint(reporting.file_map(capture.FIXTURE)), "tree": fixture_tree},
                "host_version": "test double", "model": host.MODEL, "effort": host.EFFORT,
                "preflight_sha256": reporting.fingerprint(reporting.file_map(pre))}
        reporting.save(out / "protocol.json", data)
        return reporting.digest(out / "protocol.json")

    def test_failed_and_skipped_phases_stay_in_denominators_and_expenses(self):
        def captured(seconds=1, accepted=True):
            return {"status": "captured", "elapsed_seconds": seconds, "accepted": accepted, "cost_usd": None,
                    "usage": [{"input_tokens": 2, "output_tokens": 1}]}
        failed = {"status": "failed", "elapsed_seconds": 12, "error": "timeout", "usage": []}
        skipped = {"status": "skipped", "error": "ineligible"}
        absent = {"status": "not-run", "error": "unavailable host"}
        phases = [(captured(), captured(), captured(10)), (captured(), captured(), captured(6, False)),
                  (captured(), captured(2, False), skipped), (failed, skipped, skipped),
                  (absent, absent, absent), (captured(), failed, skipped)]
        rows = [{"phases": dict(zip(reporting.PHASES, p)), "grading": None} for p in phases]
        result = reporting.metrics(rows)
        self.assertEqual((result["planned"], result["started"], result["refactor_passed"], result["joint_passed"]), (6, 5, 2, 1))
        self.assertEqual(result["followup_eligible"], 2)
        self.assertEqual(result["eligible_followup_latency_seconds"], {"n": 2, "median": 8.0, "min": 6, "max": 10})
        self.assertEqual(result["phase_statuses"]["followup"], {"skipped": 3, "not-run": 1, "captured": 2})
        self.assertEqual(result["failed_phase_expense"]["input_tokens"]["attempts"], 4)
        self.assertIsNone(result["expense"]["input_tokens"]["total"])
        self.assertEqual(result["expense"]["input_tokens"]["known_sum"], 18)
        self.assertIsNone(result["expense"]["cost_usd"]["known_sum"])
        self.assertIsNone(result["review_claims"])

    def test_aggregate_with_no_runs_reports_all_slots_and_no_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.protocol(out)
            reporting.aggregate(out)
            data = reporting.load(out / "summary.json")
            self.assertEqual(len(data["trajectories"]), 18)
            self.assertEqual(data["showcase"], ["block-01-A", "block-01-B", "block-01-C"])
            for result in data["conditions"].values():
                self.assertEqual(result["planned"], 6)
                self.assertEqual(result["started"], 0)
                self.assertIsNone(result["expense"]["cost_usd"]["total"])
            self.assertIn("no complete treatment comparison", (out / "report.md").read_text())
            with self.assertRaisesRegex(ValueError, "finish the scheduled series"):
                reporting.grade(out)

    def test_grader_uses_real_excerpts_and_oracle_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "cart.py").write_text("def subtotal(): return 5")
            rubric = {"rating": "unavailable", "reason": "No completed refactor.", "citations": []}
            review = "Group thresholds have multiple owners."
            claim = {"id": "group-size", "quote": review, "reason": "Multiple dispatches handle the same type.",
                     "citations": [{"path": "cart.py", "snippet": "def subtotal()"}]}
            grade = {"review": {"matches": [claim], "misses": ["printing"], "novel": [], "pending": [], "false_positives": []},
                     "architecture": {key: rubric for key in ("locality", "concepts", "state_dependencies", "verification")},
                     "explanation": rubric, "report_usability": rubric}

            def validate():
                return reporting.validated_grade(json.dumps(grade), review, work, work / "absent", {"group-size", "printing"}, False)

            self.assertEqual(validate(), grade)
            grade["review"]["misses"] = []
            with self.assertRaisesRegex(ValueError, "oracle misses"):
                validate()
            grade["review"]["misses"] = ["printing"]
            claim["citations"][0]["snippet"] = "invented"
            with self.assertRaisesRegex(ValueError, "absent from source"):
                validate()

    def test_real_capture_grading_and_redacted_publication_with_offline_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "series"
            protocol_sha = self.protocol(out)
            # The host only is doubled. Capture, patch replay, eligibility, grading and publication run normally.
            def phase_double(work, resources, scratch, output, prompt, phase, deadline):
                self.assertEqual(phase in ("review", "refactor", "grade"), True)
                (output / "prompt.txt").write_text(prompt, encoding="utf8")
                response = "ACCOUNT_MARKER did not find actionable changes."
                if phase == "refactor":
                    (work / "private-account-name.py").write_text("VALUE = 4\n")
                if phase == "grade":
                    self.assertFalse((work / "oracle.json").exists())
                    self.assertTrue((resources / "change.patch").is_file())
                    # The real Codex profile installs a Git wrapper beside the staged materials.
                    (resources / "bin").mkdir()
                    (resources / "bin/git").write_text("#!/bin/sh\n")
                    rubric = {"rating": "unavailable", "reason": "No completed refactor.", "citations": []}
                    verdicts = {v: [] for v in reporting.VERDICTS}
                    verdicts["misses"] = [x["id"] for x in reporting.load(resources / "oracle.json")["findings"]]
                    response = json.dumps({"review": verdicts, "explanation": rubric, "report_usability": rubric,
                                "architecture": {k: rubric for k in ("locality", "state_dependencies", "concepts", "verification")}})
                (output / "response.txt").write_text(response, encoding="utf8")
                return {"status": "failed" if phase == "refactor" else "captured",
                        "error": "ACCOUNT_MARKER timeout" if phase == "refactor" else None, "model_observed": host.MODEL,
                        "effective_effort": host.EFFORT, "usage": [], "model_seconds": 1, "cost_usd": None}
            with patch.object(host, "invoke", side_effect=phase_double):
                run.trajectory(out, "block-01-A", "A")
                for i, order in enumerate(run.ORDERS, 1):
                    for condition in order:
                        name = f"block-{i:02d}-{condition}"
                        if name == "block-01-A":
                            continue
                        for phase in reporting.PHASES:
                            folder = out / name / phase
                            folder.mkdir(parents=True)
                            capture.seal(folder, dict(run_id=name, condition=condition, phase=phase, status="skipped",
                                         accepted=None, usage=[], protocol_sha256=protocol_sha, error="offline test"))
                with patch.object(run, "check_freeze"):
                    self.assertEqual(reporting.grade(out), 0)
            dest = root / "share"
            reporting.publish(out, dest)
            for path in dest.rglob("*"):
                if path.is_file():
                    self.assertNotIn(b"ACCOUNT_MARKER", path.read_bytes())
                    self.assertNotIn(b"private-account-name", path.read_bytes())
                    self.assertNotIn(str(root).encode(), path.read_bytes())
            public = reporting.load(dest / "summary.json")
            self.assertEqual(public["conditions"]["A"]["reviews_graded"], 1)
            self.assertEqual(public["conditions"]["A"]["refactor_passed"], 0)
            self.assertEqual(public["conditions"]["A"]["followup_eligible"], 0)
            self.assertEqual(public["trajectories"][0]["grading"]["review_counts"]["misses"], 2)
            sealed = reporting.load(dest / "SHA256SUMS.json")
            self.assertEqual(sealed["raw-index.json"], reporting.digest(dest / "raw-index.json"))
            (out / "block-01-A/refactor/after/private-account-name.py").write_text("tampered")
            with self.assertRaisesRegex(ValueError, "changed captured artifacts"):
                reporting.aggregate(out)
