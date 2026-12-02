"""Exercise Diff Diet through its shipped CLI parser against real Git objects."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples" / "diff-diet"))
import replay
from replay import bc_diet


class DietTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "проверка diff"
        self.path.mkdir()
        self.repo = replay.setup(self.path)
        self.session = self.path / "session"
        self.contract_file = self.path / "contract.json"
        self.contract = json.loads(self.contract_file.read_text())
        self.cli = argparse.ArgumentParser()
        bc_diet.add_parser(self.cli.add_subparsers(required=True))

    def run_diet(self, *args):
        options = self.cli.parse_args(["diet", *map(str, args), "--session", str(self.session)])
        return options.func(options)

    def capture(self, *args):
        replay.write_json(self.contract_file, self.contract)
        return self.run_diet("capture", "--repo", self.repo, "--contract", self.contract_file, *args)

    def propose(self, old=replay.ORIGINAL, new=replay.REDUCED, path="pricing.py", verdict="try", extra=""):
        patch = replay.patch(self.path, "delta.patch", old, new, path)
        if extra:
            with patch.open("ab") as stream:
                stream.write(extra.encode())
        replay.write_json(self.path / "proposal.json", {
            "purpose": "Keep the public pricing behavior.", "reduction": "Inline the private wrapper.",
            "challenger": "Preserve the invalid-quantity error through the real public caller.",
            "requirements": ["invalid", "public"], "verdict": verdict,
            "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
        })
        result = self.run_diet("propose", "--proposal", self.path / "proposal.json", "--patch", patch)
        self.assertEqual(result, self.run_diet("show"))
        return result

    def test_capture_dirty_original_reject_regression_apply_scoped_and_restore(self):
        tracked = self.repo / "checkout.py"
        tracked.write_text(tracked.read_text() + "# staged unrelated edit\n")
        bc_diet._git(self.repo, "add", "--", tracked.name)
        tracked.write_text(tracked.read_text() + "# unstaged unrelated edit\n")
        untracked = self.repo / "платёж note.bin"
        untracked.write_bytes(b"\x00\x01\xff")
        index = bc_diet._index(self.repo)
        original = self.capture()
        self.assertEqual(original["baseline_unverified"], [])
        self.assertEqual(original["impact"]["status"], "direct-inspection")
        accepted = self.propose()
        self.assertEqual(accepted["decisions"][-1]["status"], "accepted")
        selected = accepted["selected_snapshot"]
        self.assertEqual({c["snapshot"] for c in accepted["decisions"][-1]["checks"]}, {selected})
        rejected = self.propose(replay.REDUCED, replay.BASE)
        decision = rejected["decisions"][-1]
        self.assertEqual(decision["status"], "rejected")
        self.assertEqual(rejected["selected_snapshot"], selected)
        self.assertEqual(next(r for r in decision["checks"] if r["id"] == "invalid")["status"], "failed")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)
        for variant, expected in (("original", replay.ORIGINAL), ("reduced", replay.REDUCED)):
            dest = self.path / variant
            self.run_diet("restore", "--out", dest, "--variant", variant)
            self.assertEqual((dest / "pricing.py").read_text(), expected)
            self.assertEqual((dest / untracked.name).read_bytes(), untracked.read_bytes())
            self.assertEqual((dest / tracked.name).read_text(), tracked.read_text())
        staged = self.path / "staged"
        self.run_diet("restore", "--out", staged, "--variant", "index")
        self.assertIn("# staged unrelated edit", (staged / tracked.name).read_text())
        self.assertNotIn("# unstaged unrelated edit", (staged / tracked.name).read_text())
        self.assertFalse((staged / untracked.name).exists())
        self.assertEqual(self.run_diet("apply")["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)
        self.assertEqual(bc_diet._index(self.repo), index)
        self.assertEqual(self.run_diet("apply")["status"], "already-selected")
        self.assertNotIn("checkout.py", rejected["reduced_patch"])

    def test_public_consumer_outside_diff_and_bundled_test_edits(self):
        self.contract["scope"].append("tests/test_pricing.py")
        self.capture()
        broken = self.propose(new=replay.REDUCED.replace("def total", "def price"))
        self.assertEqual(broken["decisions"][-1]["status"], "rejected")
        self.assertTrue(all(r["status"] == "failed" for r in broken["decisions"][-1]["checks"]))
        test_file = "tests/test_pricing.py"
        old = (self.repo / test_file).read_text()
        for change in ["", old.replace("assert total(3) == 6", "assert True")]:
            test_delta = replay.patch(self.path, "weaken.patch", old, change, test_file).read_text()
            result = self.propose(new="", extra=test_delta)
            decision = result["decisions"][-1]
            self.assertEqual(decision["status"], "rejected")
            self.assertIn("protected", decision["reason"])
            self.assertEqual(result["selected_snapshot"], result["original_snapshot"])

    def test_incomplete_scope_budget_and_known_baseline_failures(self):
        self.contract["checks"].append({"id": "missing-runtime", "covers": ["invalid"],
                                        "argv": ["missing-better-codebase-test-executable"]})
        self.contract["contracts"]["external"] = "A published client is not available locally."
        original = self.capture("--max-attempts", 1, "--max-checks", 4)
        self.assertEqual(original["baseline"][-1]["status"], "blocked")
        self.assertIn("external", original["baseline_unverified"])
        result = self.propose()
        self.assertEqual(result["decisions"][-1]["status"], "unverified")
        self.assertEqual(result["checks_used"], 4)
        self.assertEqual(result["original_patch"], result["reduced_patch"])
        with self.assertRaisesRegex(ValueError, "attempt budget"):
            self.propose()

    def test_crlf_candidate_preserves_exact_bytes(self):
        crlf_original = replay.ORIGINAL.replace("\n", "\r\n")
        crlf_reduced = replay.REDUCED.replace("\n", "\r\n")
        (self.repo / "pricing.py").write_bytes(crlf_original.encode())
        self.capture()
        preview = self.propose(crlf_original, crlf_reduced)
        self.assertEqual(preview["decisions"][-1]["status"], "accepted")
        self.run_diet("apply")
        self.assertEqual((self.repo / "pricing.py").read_bytes(), crlf_reduced.encode())

    def test_structural_comparison_reads_retained_trees(self):
        self.capture()
        self.propose()
        # Inspection must remain reproducible even after unrelated source drift.
        (self.repo / "pricing.py").write_text("raise RuntimeError('later edit')\n")
        result = self.run_diet("show", "--compare-structure")
        delta = result["structural_comparison"]
        self.assertIn(delta["status"], ("ready", "partial"))
        self.assertEqual(result["original_snapshot"], delta["original_snapshot"])
        self.assertEqual(result["selected_snapshot"], delta["selected_snapshot"])
        removed = delta["removed"]
        self.assertTrue(any("_validated_total" in node["label"] for node in removed["nodes"]))
        self.assertTrue(any(e["relation"] == "calls" and e["evidence"]["path"] == "pricing.py"
                            for e in removed["edges"]))

    def test_candidate_rejected_by_challenger_and_already_minimal_patch(self):
        (self.repo / "pricing.py").write_text(replay.REDUCED, newline="\n")
        orig = self.capture()
        self.assertEqual(orig["decisions"], [])
        self.assertEqual(orig["original_patch"], orig["reduced_patch"])
        result = self.propose(replay.REDUCED, replay.BASE, verdict="reject")
        self.assertEqual(result["decisions"][-1]["status"], "rejected")
        self.assertEqual(result["checks_used"], len(result["baseline"]))

    def test_apply_refuses_worktree_or_index_drift(self):
        self.capture()
        self.propose()
        (self.repo / "note").write_text("other work")
        with self.assertRaisesRegex(ValueError, "working bytes"):
            self.run_diet("apply")
        bc_diet._git(self.repo, "add", "note")
        with self.assertRaisesRegex(ValueError, "index changed"):
            self.run_diet("apply")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)

    def test_checks_frozen_and_immune_to_candidate_patch_and_modified_runner(self):
        self.contract["checks"].append({"id": "mutation", "covers": ["public"],
            "argv": ["{python}", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('pass')",
                     "{checks}/check.py"]})
        baseline = self.capture()
        self.assertEqual(baseline["baseline"][-1]["status"], "blocked")
        self.assertIn("asset changed", baseline["baseline"][-1]["output"])
        # Changing the original fixture's check cannot make the frozen runner pass.
        (self.path / "check.py").write_text("pass")
        broken = self.propose(new=replay.BASE)
        self.assertEqual(broken["decisions"][-1]["status"], "rejected")
        check = next(c for c in broken["decisions"][-1]["checks"] if c["id"] == "invalid")
        self.assertEqual(check["status"], "failed")
        external = self.propose(old=replay.CHECK, new="pass\n", path="check.py")
        self.assertEqual(external["decisions"][-1]["status"], "rejected")

    def test_readonly_checkout_and_safe_external_locations(self):
        with self.assertRaisesRegex(ValueError, "outside the source"):
            bc_diet.capture(argparse.Namespace(repo=self.repo, session=self.repo / "out"))
        self.contract["scope"] = ["../secret"]
        with self.assertRaisesRegex(ValueError, "relative file path"):
            self.capture()
        self.assertFalse(self.session.exists())
        self.assertFalse((self.repo / "out").exists())


if __name__ == "__main__":
    unittest.main()
