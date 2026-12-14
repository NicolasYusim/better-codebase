"""Exercise Diff Diet through its shipped CLI parser against real Git objects."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples" / "diff-diet"))
import replay
from replay import bc_diet


class DietTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "diff check ✓"
        self.path.mkdir()
        self.repo = replay.setup(self.path, negative=False)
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

    def apply_preview(self, preview=None):
        preview = preview or json.loads((self.session / "comparison.json").read_bytes())
        return self.run_diet("apply", "--expect-repo", self.repo, "--expect-snapshot", preview["selected_snapshot"],
                             "--expect-revision", preview["journal_revision"],
                             "--expect-approval", preview.get("approval_sha256", "unavailable"))

    def propose(self, old=replay.ORIGINAL, new=replay.REDUCED, path="pricing.py", verdict="try", extra="",
                resolution=None, **fields):
        patch = replay.patch(self.path, "delta.patch", old, new, path)
        if extra:
            with patch.open("ab") as stream:
                stream.write(extra.encode())
        replay.write_json(self.path / "proposal.json", {
            "purpose": "Keep the public pricing behavior.", "reduction": "Inline the private wrapper.",
            "challenger": "Preserve the invalid-quantity error through the real public caller.",
            "requirements": ["invalid", "public"], "verdict": verdict,
            "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
            **fields,
        })
        args = []
        if resolution is not None:
            preview = self.run_diet("show")
            path = self.path / "resolution.json"
            replay.write_json(path, dict(parent_snapshot=preview["selected_snapshot"],
                                         journal_revision=preview["journal_revision"],
                                         patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),
                                         review_context_sha256=preview["review_context_sha256"],
                                         evidence={preview["review_gaps"][int(n)-1]["id"]: note
                                                   for n, note in resolution.items()}))
            args = ["--resolution", path]
        result = self.run_diet("propose", "--proposal", self.path / "proposal.json", "--patch", patch, *args)
        self.assertEqual(result, self.run_diet("show"))
        return result

    def flag(self, snapshot, reason="Negative quantities remain untested"):
        return self.run_diet("flag", "--snapshot", snapshot, "--reason", reason)

    def test_proposal_gaps_follow_comment_and_requirement_changes(self):
        self.capture("--max-attempts", 4)
        weak = replay.REDUCED.replace("< 1", "== 0")
        first = self.propose(new=weak, verdict="reject", limitations=["Inspect charge(-1)."])
        self.assertFalse(first["decisions"][0]["checks"])
        for new in (weak + "# comment\n", weak.replace("== 0", "==0")):
            retry = self.propose(new=new, requirements=["public"])
            self.assertEqual(retry["review_gaps"], first["review_gaps"])
            self.assertEqual(retry["review_gaps"][0]["requirements"], ["invalid", "public"])
            self.assertTrue(retry["decisions"][-1]["awaiting_review"])
            self.assertEqual(retry["selected_snapshot"], first["original_snapshot"])
        fixed = self.propose(resolution={"1": "The original range guard rejects all negatives."})
        self.assertEqual(self.apply_preview(fixed)["status"], "applied")

    def test_approval_cannot_cross_originals_with_same_final_patch(self):
        self.capture()
        initial = self.propose()
        new = replay.ORIGINAL.replace("return quantity * 2", "return 10 if quantity == 6 else quantity * 2")
        (self.repo / "pricing.py").write_bytes(new.encode())
        self.session = self.path / "another"
        self.capture()
        updated = self.propose(new, replay.REDUCED)
        for field in ("selected_snapshot", "journal_revision", "reduced_patch"):
            self.assertEqual(initial[field], updated[field])
        for field in ("original_snapshot", "approval_sha256", "application_patch", "application_patch_sha256"):
            self.assertNotEqual(initial[field], updated[field])
        self.assertIn("-    return 10 if", updated["application_patch"])
        self.assertEqual((self.session / "application.patch").read_bytes(), updated["application_patch"].encode())
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.apply_preview(initial)
        self.assertEqual((self.repo / "pricing.py").read_bytes(), new.encode())
        with self.assertRaisesRegex(ValueError, "approval"):
            bc_diet.validate_journal(dict(updated, application_patch=initial["application_patch"]))

    def test_review_binds_gap_contract_and_assets(self):
        self.capture()
        weak = replay.REDUCED.replace("< 1", "== 0")
        first = self.flag(self.propose(new=weak)["selected_snapshot"], "Check -1")
        self.propose(weak, replay.REDUCED, resolution={"1": "The guard covers -1."})
        criteria = self.contract["criteria"].copy()
        for change in ("reason", "contract", "asset"):
            self.contract["criteria"] = criteria.copy()
            self.session = self.path / change
            if change == "contract":
                self.contract["criteria"]["invalid"] += " Also reject negatives."
            if change == "asset":
                with (self.path / "check.py").open("a") as file:
                    file.write("# changed\n")
            self.capture()
            second = self.flag(self.propose(new=weak)["selected_snapshot"], "Check -2" if change == "reason" else "Check -1")
            self.assertEqual(first["journal_revision"], second["journal_revision"])
            self.assertNotEqual(first["flags"][0]["id"], second["flags"][0]["id"])
            self.assertNotEqual(first["review_context_sha256"], second["review_context_sha256"])
            delta = replay.patch(self.path, "repair.patch", weak, replay.REDUCED)
            proposal = json.loads((self.path / "proposal.json").read_bytes())
            proposal["patch_sha256"] = hashlib.sha256(delta.read_bytes()).hexdigest()
            replay.write_json(self.path / "repair.json", proposal)
            with self.assertRaisesRegex(ValueError, "stale"):
                self.run_diet("propose", "--proposal", self.path / "repair.json", "--patch", delta,
                              "--resolution", self.path / "resolution.json")
            self.assertEqual(self.run_diet("show"), second)

    def confirm(self, preview, index=-1, **overrides):
        row = preview["decisions"][index]
        evidence = dict(review_context_sha256=preview["review_context_sha256"],
                        journal_revision=preview["journal_revision"], parent_snapshot=row["parent_snapshot"],
                        patch_sha256=row["proposal"]["patch_sha256"],
                        evidence={item["id"]: "The restored range guard covers -1." for item in preview["review_gaps"]})
        evidence.update(overrides)
        path = self.path / "late.json"
        replay.write_json(path, evidence)
        return self.run_diet("resolve", "--resolution", path, "--candidate", row["id"],
                             "--expect-revision", preview["journal_revision"])

    def changing_inputs(self):
        source = self.path / "quantity"
        source.write_text("-1")
        self.contract["checks"].append(dict(id="range", covers=["invalid"], argv=[
            "{python}", "-B", "-c", "from checkout import charge\nimport sys,pathlib\n"
            "try: charge(int(pathlib.Path(sys.argv[1]).read_text()))\n"
            "except ValueError: pass\nelse: raise SystemExit(1)", str(source)]))
        self.capture()
        return source, replay.REDUCED.replace("< 1", "in (-1, 0)")

    def test_conflict_survives_passing_retries_but_not_a_different_tree(self):
        source, weak = self.changing_inputs()
        source.write_text("-2")
        self.assertEqual(self.propose(new=weak)["decisions"][0]["status"], "rejected")
        source.write_text("-1")
        retry = self.propose(new=weak)
        row = retry["decisions"][-1]
        self.assertEqual(row["status"], "unverified")
        self.assertEqual(retry["check_conflicts"], {row["snapshot"]: ["range"]})
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        source.write_text("-2")
        fixed = self.propose()
        self.assertEqual(self.apply_preview(fixed)["status"], "applied")
        self.assertEqual(fixed["check_conflicts"], retry["check_conflicts"])

    def test_new_tree_does_not_erase_a_changed_external_failure(self):
        source, weak = self.changing_inputs()
        source.write_text("-2")
        self.propose(new=weak)
        source.write_text("-1")
        cosmetic = self.propose(new=weak + "# same rule\n")
        self.assertEqual(cosmetic["decisions"][-1]["status"], "unverified")
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        source.write_text("-2")
        self.assertEqual(self.propose()["selection_status"], "accepted")

    def test_late_confirmation_does_not_skip_new_failed_input(self):
        source, weak = self.changing_inputs()
        self.flag(self.run_diet("show")["selected_snapshot"])
        self.propose(new=weak)
        source.write_text("-2")
        failed = self.propose(new=weak + "# another variant\n")
        with self.assertRaisesRegex(ValueError, "later failing input"):
            self.confirm(failed, 0)

    def retained_input(self, first="-1", **options):
        source, weak = self.changing_inputs()
        source.write_text(first)
        check = self.contract["checks"][-1]
        check["case_file"] = str(source)
        check["argv"][-1] = "{case}"
        self.session = self.path / "retained"
        self.capture(*(arg for key, value in options.items() for arg in ("--"+key.replace("_", "-"), value)))
        return source, weak

    def refresh_selection(self, preview):
        return self.run_diet("recheck", "--snapshot", preview["selected_snapshot"],
                             "--expect-revision", preview["journal_revision"])

    def test_a_baseline_replays_and_correct_repair_passes(self):
        source, weak = self.retained_input("-2")
        source.write_text("-1")
        broken = self.propose(new=weak)
        self.assertEqual(broken["decisions"][0]["status"], "rejected")
        self.assertEqual(broken["decisions"][0]["checks"][-1]["replay_of"],
                         broken["baseline"][-1]["case_sha256"])
        self.assertEqual(self.apply_preview(self.propose())["status"], "applied")

    def test_b_successful_recheck_stays_required_for_replacements(self):
        source, weak = self.retained_input()
        first = self.propose()
        source.write_text("-2")
        passed = self.refresh_selection(first)
        self.assertEqual(passed["selection_status"], "accepted")
        source.write_text("-1")
        result = self.propose(replay.REDUCED, weak)
        self.assertEqual(result["decisions"][-1]["status"], "rejected")
        self.assertEqual(result["decisions"][-1]["checks"][-1]["replay_of"],
                         passed["rechecks"][-1]["checks"][2]["case_sha256"])
        self.assertEqual(result["selected_snapshot"], first["selected_snapshot"])
        self.assertEqual(self.apply_preview(result)["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)

    def test_c_failure_across_distinct_cases_is_not_instability(self):
        source, weak = self.retained_input()
        first = self.propose(new=weak)
        source.write_text("-2")
        failed = self.refresh_selection(first)
        source.write_text("-1")
        result = self.refresh_selection(failed)
        self.assertEqual(result["selection_status"], "unverified")
        self.assertFalse(result.get("check_conflicts"))
        self.assertEqual(self.apply_preview(self.propose(weak, replay.REDUCED))["status"], "applied")

    def test_d_timeout_on_declared_input_survives_switch(self):
        source, weak = self.retained_input()
        first = self.propose(new=weak)
        source.write_text("-2")
        runner = bc_diet.run_managed

        def delay_case(argv, **kwargs):
            if argv[-1].endswith("case") and Path(argv[-1]).read_text() == "-2":
                raise subprocess.TimeoutExpired(argv, 1)
            return runner(argv, **kwargs)

        with patch.object(bc_diet, "run_managed", delay_case):
            slow = self.refresh_selection(first)
        self.assertEqual(slow["rechecks"][-1]["checks"][2]["status"], "timeout")
        source.write_text("-1")
        result = self.refresh_selection(slow)
        self.assertEqual(result["rechecks"][-1]["checks"][-1]["status"], "failed")
        self.assertEqual(result["selection_status"], "unverified")
        with self.assertRaisesRegex(ValueError, "unresolved"):
            self.apply_preview(result)
        self.assertEqual(self.propose(weak, replay.REDUCED)["selection_status"], "accepted")

    def test_e_changed_live_input_blocks_apply_and_report(self):
        source, weak = self.retained_input()
        first = self.propose()
        source.write_text("-2")
        self.assertEqual(self.run_diet("show")["selection_status"], "unverified")
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.apply_preview(first)
        with self.assertRaises(ValueError), bc_diet.checked_comparison(self.session, None):
            self.fail("stale inputs")
        self.assertEqual(self.apply_preview(self.refresh_selection(first))["status"], "applied")

    def test_f_preflight_refuses_partial_recheck_without_spending_checks(self):
        for budget in (6, 7, 10):
            with self.subTest(budget=budget):
                source, weak = self.retained_input(max_checks=budget)
                first = self.propose()
                source.write_text("-2")
                stale = self.run_diet("show")
                self.assertEqual(stale["recheck_cost"], 4)
                if budget == 10:
                    self.assertEqual(self.refresh_selection(first)["selection_status"], "accepted")
                else:
                    with self.assertRaisesRegex(ValueError, "need 4"):
                        self.refresh_selection(first)
                    self.assertEqual(self.run_diet("show"), stale)
                    self.assertEqual(stale["selection_status"], "unverified")
                self.doCleanups()
                self.setUp()

    def test_selection_requires_late_counterexample_even_after_last_attempt(self):
        source, weak = self.retained_input(max_attempts=2)
        self.propose(new=weak)
        source.write_text("-2")
        result = self.propose(weak, weak + "# unchanged rule\n")
        self.assertEqual(result["selection_status"], "unverified")
        for check in (lambda: self.apply_preview(result), lambda: bc_diet.validate_journal(result)):
            with self.assertRaisesRegex(ValueError, "required input"):
                check()
        verified = self.run_diet("recheck", "--snapshot", result["selected_snapshot"], "--expect-revision", 2)
        self.assertEqual(verified["selection_status"], "unverified")
        self.assertEqual(verified["rechecks"][0]["checks"][2]["status"], "failed")
        with self.assertRaisesRegex(ValueError, "unresolved"):
            self.apply_preview(verified)
        self.assertEqual((self.repo/"pricing.py").read_text(), replay.ORIGINAL)

    def test_valid_selection_rechecked_without_spending_an_attempt(self):
        source, weak = self.retained_input(max_attempts=2)
        first = self.propose()
        source.write_text("-2")
        pending = self.propose(replay.REDUCED, weak)
        self.assertEqual(pending["selection_status"], "unverified")
        args = ["recheck", "--snapshot", first["selected_snapshot"], "--expect-revision"]
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_diet(*args, 1)
        verified = self.run_diet(*args, 2)
        self.assertEqual(verified["selection_status"], "accepted")
        self.assertEqual(len(verified["decisions"]), 2)
        self.assertEqual(verified["journal_revision"], 3)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.apply_preview(pending)
        self.assertEqual(self.apply_preview(verified)["status"], "applied")
        verified["rechecks"][0]["checks"].pop()
        with self.assertRaises(ValueError):
            bc_diet.validate_journal(verified)

    def test_passed_and_failed_baseline_cases_stay_required(self):
        for original in (replay.ORIGINAL, replay.ORIGINAL.replace("< 1", "in (-1, 0)")):
            (self.repo/"pricing.py").write_text(original, encoding="utf-8", newline="\n")
            source, weak = self.retained_input("-2")
            source.write_text("-1")
            result = self.propose(original, weak)
            self.assertEqual(result["decisions"][0]["status"], "rejected")
            checks = result["decisions"][0]["checks"]
            self.assertTrue(checks, "The patch must reach the verifier before rejection")
            self.assertEqual(checks[-1]["replay_of"], result["baseline"][-1]["case_sha256"])
            self.assertEqual(self.propose(original, replay.REDUCED)["selection_status"], "accepted")
            self.session = self.path / "second-session"
            self.contract["checks"].pop()
            if original == replay.ORIGINAL:
                (self.path / "retained").rename(self.path / "first-retained")

    def test_identical_current_case_only_spends_one_check(self):
        source, weak = self.retained_input("-2", max_checks=9)
        self.propose(new=weak)
        result = self.propose()
        self.assertEqual(result["checks_used"], 9)
        self.assertEqual(result["selection_status"], "accepted")
        self.assertEqual(len(result["decisions"][-1]["checks"]), 3)

    def test_replay_counterexample_on_comment_and_repair(self):
        source, weak = self.changing_inputs()
        check = self.contract["checks"][-1]
        check["case_file"] = str(source)
        check["argv"][-1] = "{case}"
        self.session = self.path / "replay"
        self.capture()
        source.write_text("-2")
        first = self.propose(new=weak)
        case = first["decisions"][0]["checks"][2]["case_sha256"]
        self.assertEqual(first["decisions"][0]["checks"][3]["replay_of"], first["baseline"][2]["case_sha256"])
        source.write_text("-1")
        cosmetic = self.propose(new=weak + "# same rule\n")
        self.assertEqual(cosmetic["decisions"][-1]["status"], "rejected")
        checks = cosmetic["decisions"][-1]["checks"]
        self.assertEqual((checks[-2]["status"], checks[-1]["status"]), ("passed", "failed"))
        self.assertEqual(checks[-1]["replay_of"], case)
        fixed = self.propose()
        self.assertEqual(fixed["checks_used"], 15)
        self.assertEqual(self.apply_preview()["status"], "applied")
        fixed["decisions"][-1]["checks"].pop()
        with self.assertRaisesRegex(ValueError, "previous failing input"):
            bc_diet.validate_journal(fixed)

    def test_replay_requires_a_budget_and_the_original_input(self):
        source, weak = self.changing_inputs()
        check = self.contract["checks"][-1]
        check["case_file"] = str(source)
        check["argv"][-1] = "{case}"
        for name, budget in (("budget", 9), ("modified", 10)):
            self.session = self.path / name
            source.write_text("-2")
            self.capture("--max-checks", budget)
            first = self.propose(new=weak)
            case = first["decisions"][0]["checks"][-1]["case_sha256"]
            if name == "modified":
                (self.session / "cases" / case).write_bytes(b"0")
            source.write_text("-1")
            result = self.propose()["decisions"][-1]
            self.assertEqual(result["status"], "unverified")
            self.assertEqual(result["checks"][-1]["status"], "blocked")
            self.assertEqual(self.apply_preview()["status"], "already-selected")

    def test_latest_failure_blocks_earlier_success_and_legacy_confirmation(self):
        source, weak = self.changing_inputs()
        self.flag(self.run_diet("show")["selected_snapshot"])
        waiting = self.propose(new=weak)
        source.write_text("-2")
        failed = self.propose(new=weak)
        self.assertEqual(failed["decisions"][-1]["status"], "rejected")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.confirm(failed, 0)
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.confirm(waiting)
        state_path = self.session / "state.json"
        legacy = json.loads(state_path.read_bytes())
        legacy["schema_version"] = 4
        legacy["journal"].pop("rechecks")
        journal = legacy["journal"]
        journal["decisions"][-1].update(status="accepted")
        journal["selected_snapshot"] = journal["decisions"][-1]["snapshot"]
        replay.write_json(state_path, legacy)
        self.assertEqual(self.run_diet("show")["selection_status"], "unverified")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.apply_preview()

    def test_flag_pending_after_budget_and_refuse_stale_review(self):
        start = self.capture("--max-attempts", 1, "--max-checks", 4)
        self.flag(start["selected_snapshot"])
        waiting = self.propose(new=replay.REDUCED.replace("< 1", "in (-1, 0)"))
        row = waiting["decisions"][0]

        def mark(candidate, tree):
            return self.run_diet("flag", "--candidate", candidate, "--snapshot", tree,
                                 "--reason", "Also check -2", "--requirement", "invalid")

        for candidate, tree in (("candidate-2", row["snapshot"]), (row["id"], row["parent_snapshot"])):
            with self.assertRaisesRegex(ValueError, "pending"):
                mark(candidate, tree)
        result = mark(row["id"], row["snapshot"])
        self.assertEqual(mark(row["id"], row["snapshot"]), result)
        self.assertEqual(result["journal_revision"], waiting["journal_revision"] + 1)
        self.assertEqual(result["flags"][-1]["candidate"], row["id"])
        self.assertEqual(result["selection_gaps"], waiting["selection_gaps"])
        self.assertEqual(result["checks_used"], 4)
        self.assertEqual(result["decisions"], waiting["decisions"])
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.confirm(waiting)
        with self.assertRaisesRegex(ValueError, "awaiting review"):
            self.confirm(result)

    def test_apply_requires_correct_local_target_even_when_preview_matches(self):
        first = self.repo
        self.capture()
        preview = self.propose()
        other = self.path / "other"
        other.mkdir()
        self.repo = replay.setup(other, negative=False)
        self.session = other / "session"
        self.capture()
        twin = self.propose()
        self.assertEqual(twin["approval_sha256"], preview["approval_sha256"])
        self.repo = first
        with self.assertRaisesRegex(ValueError, "expected repository"):
            self.apply_preview(preview)
        for root in (first, other / "repo"):
            self.assertEqual((root / "pricing.py").read_text(), replay.ORIGINAL)

    def test_late_confirmation_preserves_history_and_budgets(self):
        self.capture("--max-attempts", 2, "--max-checks", 6)
        weak = replay.REDUCED.replace("< 1", "== 0")
        self.flag(self.propose(new=weak)["selected_snapshot"])
        pending = self.propose(weak, replay.REDUCED)
        self.assertEqual(pending["checks_used"], pending["max_checks"])
        self.assertEqual(pending["decisions"][-1]["status"], "unverified")
        with self.assertRaisesRegex(ValueError, "stale"):
            self.confirm(pending, review_context_sha256="0"*64)
        with patch.object(bc_diet, "_run_checks", side_effect=AssertionError("reran checks")):
            final = self.confirm(pending)
        self.assertEqual(final, self.run_diet("show"))
        self.assertEqual(final["decisions"], pending["decisions"])
        self.assertEqual(final["checks_used"], pending["checks_used"])
        self.assertEqual(final["journal_revision"], pending["journal_revision"] + 1)
        self.assertEqual(final["selected_snapshot"], pending["decisions"][-1]["snapshot"])
        self.assertEqual(final["selection_status"], "accepted")
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.confirm(pending)
        self.assertEqual(self.apply_preview(final)["status"], "applied")
        flagged = self.flag(final["selected_snapshot"], "Check fractional inputs")
        self.assertEqual(flagged["selection_status"], "unverified")
        self.assertEqual(self.run_diet("show"), flagged)

    def test_late_review_cannot_waive_failure_gap_or_budget(self):
        self.capture("--max-checks", 8, "--max-attempts", 4)
        weak = replay.REDUCED.replace("< 1", "== 0")
        self.propose(new=weak, limitations=["Negative quantities untested"])
        self.propose(new=weak)
        self.propose(new=replay.BASE)
        pending = self.propose()
        self.assertEqual(pending["decisions"][-1]["checks"][0]["status"], "blocked")
        for index in range(4):
            with self.assertRaisesRegex(ValueError, "only a passing"):
                self.confirm(pending, index)
        self.assertEqual(self.run_diet("show"), pending)

    def test_late_review_requires_current_parent(self):
        self.capture()
        self.flag(self.run_diet("show")["selected_snapshot"])
        pending = self.propose()
        newer = self.propose(new=replay.REDUCED+"# reviewed\n", resolution={"1": "Guard retained."})
        self.assertNotEqual(newer["selected_snapshot"], pending["selected_snapshot"])
        with self.assertRaisesRegex(ValueError, "only a passing"):
            self.confirm(newer, 0)

    def test_apply_requires_the_reviewed_selection_and_revision_under_lock(self):
        self.capture()
        first = self.propose()
        second = self.propose(replay.REDUCED, replay.REDUCED.replace("< 1", "== 0"))
        for stale in (first, dict(second, selected_snapshot=first["selected_snapshot"]),
                      dict(second, journal_revision=first["journal_revision"])):
            with self.assertRaisesRegex(ValueError, "changed after review"):
                self.apply_preview(stale)
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            self.run_diet("apply")
        self.propose(replay.REDUCED.replace("< 1", "== 0"), replay.BASE)
        with self.assertRaisesRegex(ValueError, "changed after review"):
            self.apply_preview(second)

    def test_flags_follow_cosmetic_edits_and_require_separate_patch_review(self):
        self.capture("--max-attempts", "6")
        weak = replay.REDUCED.replace("< 1", "== 0")
        selected = self.propose(new=weak)["selected_snapshot"]
        with self.assertRaisesRegex(ValueError, "unknown flagged"):
            self.run_diet("flag", "--snapshot", selected, "--reason", "Check range", "--requirement", "unknown")
        self.run_diet("flag", "--snapshot", selected, "--reason", "Check range", "--requirement", "invalid")
        for new in (weak+"# note\n", weak.replace("== 0", "==0")):
            result = self.propose(weak, new, resolution_ignored="a claim")
            self.assertEqual(result["decisions"][-1]["status"], "unverified")
            self.assert_selection_blocked(result)
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            self.propose(weak, replay.REDUCED, resolution={})
        fixed = self.propose(weak, replay.REDUCED, resolution={"1": "The original comparison excludes all negatives."})
        self.assertEqual(fixed["selection_status"], "accepted")
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_diet("propose", "--proposal", self.path / "proposal.json", "--patch", self.path / "delta.patch",
                          "--resolution", self.path / "resolution.json")
        self.assertEqual(self.apply_preview(fixed)["status"], "applied")

    def test_missing_or_altered_evidence_cannot_validate_or_apply(self):
        self.capture()
        preview = self.propose()
        state_path = self.session / "state.json"
        original = state_path.read_bytes()
        for edit in ("drop", "duplicate", "argv", "covers", "counter", "code", "baseline"):
            state = json.loads(original)
            checks = state["journal"]["decisions"][0]["checks"]
            if edit == "drop":
                checks.pop()
            elif edit == "duplicate":
                checks[-1] = checks[0]
            elif edit == "counter":
                state["checks_used"] -= 1
            elif edit == "baseline":
                state["baseline"].pop()
            elif edit == "code":
                checks[0]["exit_code"] = 1
            else:
                checks[0][edit] = ["altered"]
            replay.write_json(state_path, state)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.apply_preview(preview)
            with self.assertRaises(ValueError), bc_diet.checked_comparison(self.session, None):
                self.fail("partial history was trusted")
        self.run_diet("restore", "--variant", "original", "--out", self.path / "recovered")

    def test_capture_honors_custom_global_excludes(self):
        home = self.path / "home"
        home.mkdir()
        (home / ".gitconfig").write_text("[core]\n    excludesFile = ~/rules\n")
        (home / "rules").write_text("private-note.txt\n")
        note = self.repo / "private-note.txt"
        note.write_text("fixture")
        with patch.dict("os.environ", {"HOME": str(home), "USERPROFILE": str(home)}):
            self.capture()
            self.run_diet("restore", "--variant", "original", "--out", self.path / "copy")
            self.assertFalse((self.path / "copy" / note.name).exists())
            preview = self.propose()
            note.write_text("changed")
            self.assertEqual(self.apply_preview(preview)["status"], "applied")
            self.assertEqual(note.read_text(), "changed")

    def test_recheck_records_link_identity_without_disclosing_destination(self):
        link = self.repo / "alias.py"
        try:
            link.symlink_to("checkout.py")
        except OSError:
            self.skipTest("local symlink creation unavailable")
        self.capture()
        review = ["review", "--repo", self.repo, "--graph", "off", "--diet-session", self.session]
        saved = self.path / "report.json"
        report = replay.run_cli(*review)
        replay.write_json(saved, report)
        check = ["recheck", "--repo", self.repo, "--report", saved, "--diet-session", self.session]
        self.assertFalse(replay.run_cli(*check)["requires_reinspection"])
        link.unlink()
        link.symlink_to("pricing.py")
        result = replay.run_cli(*check)
        self.assertEqual(result["diet_source_freshness"], "changed")
        self.assertTrue(result["requires_reinspection"])
        args = replay.runtime_parser().parse_args(list(map(str, review)))
        with self.assertRaisesRegex(ValueError, "Diff Diet capture differs"):
            args.func(args)
        link.unlink()
        link.symlink_to("unlisted-target.py")
        from bc_core import snapshot, identity
        snap = snapshot(self.repo)
        self.assertNotIn("unlisted-target", json.dumps(snap))
        self.assertEqual(len(snap["link_digests"]["alias.py"]), 64)
        # A legacy report omitted the link without recording its target.
        legacy = report["snapshot"]
        legacy.pop("link_digests")
        legacy.pop("id")
        legacy["id"] = report["graph"]["snapshot"] = identity(legacy)
        replay.write_json(saved, report)
        result = replay.run_cli(*check[:-2])
        self.assertTrue(result["requires_reinspection"])
        self.assertEqual(result["source_freshness"], "unknown")

    def test_exclusions_and_derived_structure_do_not_mask_source_drift(self):
        self.capture()
        preview = self.propose()
        export = self.path / "export.json"
        replay.write_json(export, preview)
        live = ["--diet-session", str(self.session)]
        args = ["review", "--repo", str(self.repo), "--graph", "off"]
        for inputs in (live, ["--diet-result", str(export)]):
            opts = replay.runtime_parser().parse_args([*args, *inputs, "--exclude", "pricing.py"])
            with self.assertRaisesRegex(ValueError, "exclude"):
                opts.func(opts)
        report = replay.run_cli(*args, *live)
        saved = self.path / "saved.json"
        replay.write_json(saved, report)
        self.run_diet("show", "--compare-structure")
        self.assertIn("structural_comparison", replay.run_cli(*args, *live, "--diet-result", export)["diet"])
        check = ["recheck", "--repo", self.repo, "--report", saved, *live]
        refreshed = replay.run_cli(*check)
        self.assertEqual(refreshed["structure_freshness"], "changed")
        self.assertFalse(refreshed["requires_reinspection"])
        # Reproduce a pre-0.2.7 report with a narrower inventory.
        narrow = replay.run_cli(*args, "--exclude", "pricing.py")
        narrow["diet"] = report["diet"]
        replay.write_json(saved, narrow)
        (self.repo / "pricing.py").write_text(replay.BASE)
        result = replay.run_cli(*check)
        self.assertEqual(result["review_snapshot"], "same_snapshot")
        self.assertEqual(result["diet_source_freshness"], "changed")
        self.assertTrue(result["requires_reinspection"])
        self.assertEqual(result["freshness"], "changed_snapshot")

    def test_flag_after_last_attempt_and_check_preserves_choices_and_budgets(self):
        self.capture("--max-checks", 8)
        self.propose(new=replay.BASE)
        self.propose(new=replay.REDUCED.replace("* 2", "* 3"))
        accepted = self.propose(new=replay.REDUCED.replace("< 1", "== 0"))
        self.assertEqual([d["status"] for d in accepted["decisions"]], ["rejected", "rejected", "accepted"])
        selected = accepted["selected_snapshot"]
        self.assertEqual(accepted["checks_used"], 8)
        with patch.object(bc_diet, "_run_checks", side_effect=AssertionError("flag ran checks")):
            flagged = self.flag(selected)
            self.assertEqual(self.flag(selected, "  Negative quantities remain untested  "), flagged)
            more = self.flag(selected, "Fractional amounts untested")
        self.assertEqual([f["after_attempt"] for f in more["flags"]], [3, 3])
        self.assertEqual(more["selection_gaps"], [f["reason"] for f in more["flags"]])
        self.assertEqual(more["selection_status"], "unverified")
        self.assertEqual(more["journal_revision"], 5)
        for key in ("checks_used", "selected_snapshot", "decisions", "original_patch", "reduced_patch"):
            self.assertEqual(more[key], accepted[key])
        self.assertEqual(len(list(self.session.glob("candidate-*.patch"))), 3)
        self.assertEqual(json.loads((self.session / "comparison.json").read_bytes()), more)
        self.assertEqual(self.run_diet("show"), more)
        self.assert_selection_blocked(more)
        with self.assertRaisesRegex(ValueError, "attempt budget"):
            self.propose()
        dest = self.path / "recovered"
        self.run_diet("restore", "--variant", "original", "--out", dest)
        self.assertEqual((dest / "pricing.py").read_text(), replay.ORIGINAL)

    def test_flag_is_bound_to_the_reviewed_selection_and_follows_its_tree(self):
        initial = self.capture()
        weak = replay.REDUCED.replace("< 1", "== 0")
        accepted = self.propose(new=weak)
        selected = accepted["selected_snapshot"]
        for tree, reason in ((initial["selected_snapshot"], "stale"), ("f"*40, "unknown"),
                             (selected[:8], "short"), (selected, "   ")):
            with self.assertRaises(ValueError):
                self.flag(tree, reason)
        self.assertEqual(self.run_diet("show"), accepted)
        self.flag(selected)
        fixed = self.propose(weak, replay.REDUCED, resolution={"1": "Restored the full range guard."})
        self.assertEqual(fixed["selection_status"], "accepted")
        self.assertEqual(fixed["selection_gaps"], [])
        retry = self.propose(replay.REDUCED, weak)
        self.assertEqual(retry["decisions"][-1]["status"], "unverified")
        self.assertIn(retry["flags"][0]["reason"], retry["decisions"][-1]["reason"])
        self.assertEqual(self.apply_preview()["snapshot"], fixed["selected_snapshot"])

    def test_flag_and_apply_serialize_and_never_undo_applied_files(self):
        self.capture("--max-attempts", 1)
        selected = self.propose()["selected_snapshot"]
        with bc_diet._locked(self.session):
            for command in (lambda: self.flag(selected), lambda: self.apply_preview()):
                with self.assertRaisesRegex(ValueError, "busy"):
                    command()
        index = bc_diet._index(self.repo)
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.flag(selected)
        with self.assertRaisesRegex(ValueError, "unresolved limitations"):
            self.apply_preview()
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)
        self.assertEqual(bc_diet._index(self.repo), index)

    def test_flag_history_fails_closed_across_schema_versions(self):
        self.capture()
        selected = self.propose()["selected_snapshot"]
        self.flag(selected)
        path = self.session / "state.json"
        saved = path.read_bytes()
        # 0.2.5 reads these fields at the top level and ignores unknown flags.
        self.assertNotIn("selected_snapshot", json.loads(saved))
        for key, value in (("reason", ""), ("after_attempt", 0), ("after_attempt", 2),
                           ("snapshot", "f"*40), ("unknown", True)):
            state = json.loads(saved)
            state["journal"]["flags"][0][key] = value
            replay.write_json(path, state)
            with self.assertRaisesRegex(ValueError, "flag"):
                self.apply_preview()
        for value in (None, 1, 3, 9):
            replay.write_json(path, dict(json.loads(saved), schema_version=value))
            with self.assertRaises(ValueError):
                self.apply_preview()
        state = json.loads(saved)
        state["journal"]["flags"].clear()
        replay.write_json(path, state)
        with self.assertRaises(ValueError):
            self.apply_preview()
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)

    def test_flag_export_freshness_and_historical_review(self):
        def review(*args):
            return replay.run_cli("review", "--repo", self.repo, "--graph", "off", *args)
        self.capture()
        weak = replay.REDUCED.replace("< 1", "== 0")
        accepted = self.propose(new=weak)
        old = self.path / "old.json"
        replay.write_json(old, accepted)
        live = ["--diet-session", self.session]
        exported = ["--diet-result", old]
        saved = self.path / "review.json"
        replay.write_json(saved, review(*live, *exported))
        recheck = ["recheck", "--repo", self.repo, "--report", saved]
        self.assertEqual(replay.run_cli(*recheck, *live)["diet_source"], "session")
        self.flag(accepted["selected_snapshot"])
        historical = replay.run_cli(*recheck)
        self.assertEqual((historical["freshness"], historical["diet_source"]), ("same_snapshot", "export"))
        self.assertEqual(review(*exported)["conditions"]["diet_source"], "export")
        parser = replay.runtime_parser()
        stale = parser.parse_args(list(map(str, recheck + live)))
        with self.assertRaisesRegex(ValueError, "stale"):
            stale.func(stale)
        for inputs, message in ((live + exported, "stale"), (live, "unresolved limitations"),
                                (["--diet-result", str(self.session / "comparison.json")], "unresolved limitations")):
            args = parser.parse_args(["review", "--repo", str(self.repo), "--graph", "off", *map(str, inputs)])
            with self.assertRaisesRegex(ValueError, message):
                args.func(args)
        fixed = self.propose(weak, replay.REDUCED, resolution={"1": "Restored the full range guard."})
        report = review(*live)
        self.assertEqual(report["diet"]["journal_revision"], 3)
        self.assertEqual(report["diet"]["flags"], fixed["flags"])
        self.assertEqual(report["conditions"]["diet_source"], "session")
        replay.write_json(old, dict(fixed, reduced_patch="different bytes"))
        with self.assertRaisesRegex(ValueError, "stale"):
            with bc_diet.checked_comparison(self.session, json.loads(old.read_bytes())):
                self.fail("same revision accepted an unrelated export")

    def test_new_gap_blocks_only_the_candidate_and_failure_still_rejects(self):
        self.capture()
        gap = ["No negative quantity has been checked."]
        weak = replay.REDUCED.replace("< 1", "== 0")
        with self.assertRaisesRegex(ValueError, "proposal"):
            self.propose(new=weak, limitations=[""])
        result = self.propose(new=weak, limitations=gap)
        row = result["decisions"][-1]
        self.assertTrue(all(c["status"] == "passed" for c in row["checks"]))
        self.assertEqual(row["status"], "unverified")
        self.assertIn(gap[0], row["reason"])
        self.assertEqual(result["selected_snapshot"], result["original_snapshot"])
        self.assertEqual(self.propose(new=replay.BASE, limitations=gap)["decisions"][-1]["status"], "rejected")
        fixed = self.propose(resolution={"1": "Range guard preserved.", "2": "Guard deletion reversed."})
        self.assertEqual(fixed["decisions"][-1]["status"], "accepted")

    def test_identical_tree_keeps_the_gap_after_retry_and_changed_parent(self):
        self.capture("--max-attempts", 4)
        weak = replay.REDUCED.replace("< 1", "== 0")
        gap = "No negative quantity has been checked."
        first = self.propose(new=weak, limitations=[gap])["decisions"][-1]
        retry = self.propose(new=weak)["decisions"][-1]
        self.assertEqual(first["proposal"]["patch_sha256"], retry["proposal"]["patch_sha256"])
        self.assertNotIn("limitations", retry["proposal"])
        self.assertEqual(retry["status"], "unverified")
        self.assertIn(gap, retry["reason"])
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        selected = self.propose(resolution={"1": "Restored the full range guard."})
        self.assertEqual(selected["decisions"][-1]["status"], "accepted")
        result = self.propose(replay.REDUCED, weak, limitations=["Another gap."])
        last = result["decisions"][-1]
        self.assertEqual(first["snapshot"], last["snapshot"])
        self.assertNotEqual(first["parent_snapshot"], last["parent_snapshot"])
        self.assertEqual(last["status"], "unverified")
        self.assertIn(gap, last["reason"])
        self.assertIn("Another gap.", last["reason"])
        self.assertEqual(result["selected_snapshot"], selected["selected_snapshot"])
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)

    def assert_selection_blocked(self, state):
        index = bc_diet._index(self.repo)
        with self.assertRaisesRegex(ValueError, "unresolved limitations"):
            self.apply_preview()
        self.assertEqual(bc_diet._index(self.repo), index)
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)
        report = json.loads((ROOT / "examples/review/report.json").read_bytes())
        report["diet"] = self.run_diet("show")
        self.assertEqual(report["diet"]["selection_status"], "unverified")
        self.assertEqual(report["diet"]["decisions"], state["decisions"])
        from bc_review import validate_report
        with self.assertRaisesRegex(ValueError, "unresolved limitations"):
            validate_report(report)

    def test_reviewer_gap_before_checks_survives_retry_and_different_delta(self):
        original = self.capture("--max-attempts", 4)
        weak = replay.REDUCED.replace("< 1", "== 0")
        gap = "Negative inputs untested."
        rejected = self.propose(new=weak, verdict="reject", limitations=[gap])
        first = rejected["decisions"][-1]
        self.assertEqual(first["status"], "rejected")
        self.assertEqual(first["checks"], [])
        self.assertEqual(rejected["checks_used"], original["checks_used"])
        retry = self.propose(new=weak)["decisions"][-1]
        self.assertEqual(first["proposal"]["patch_sha256"], retry["proposal"]["patch_sha256"])
        self.assertTrue(all(c["status"] == "passed" for c in retry["checks"]))
        self.assertEqual(retry["status"], "unverified")
        self.assertIn(gap, retry["reason"])
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        good = self.propose(resolution={"1": "Restored the full range guard."})
        self.assertEqual(good["decisions"][-1]["status"], "accepted")
        last = self.propose(replay.REDUCED, weak)["decisions"][-1]
        self.assertNotEqual(first["proposal"]["patch_sha256"], last["proposal"]["patch_sha256"])
        self.assertEqual(first["snapshot"], last["snapshot"])
        self.assertEqual(last["status"], "unverified")
        self.assertIn(gap, last["reason"])
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)

    def test_gap_declared_after_acceptance_blocks_selection_but_allows_recovery(self):
        self.capture()
        weak = replay.REDUCED.replace("< 1", "== 0")
        accepted = self.propose(new=weak)
        self.assertEqual(accepted["decisions"][-1]["status"], "accepted")
        # The reviewer challenges the current tree without changing its bytes.
        noop = """--- a/pricing.py
+++ b/pricing.py
@@ -1,4 +1,4 @@
 def total(quantity):
-    if quantity == 0:
+    if quantity == 0:
         raise ValueError("quantity must be positive")
     return quantity * 2
"""
        state = self.propose(weak, weak, extra=noop, verdict="reject", limitations=["Negative inputs untested."])
        last = state["decisions"][-1]
        self.assertEqual(last["status"], "rejected")
        self.assertEqual(last["checks"], [])
        self.assertEqual(last["snapshot"], accepted["selected_snapshot"])
        self.assert_selection_blocked(state)
        dest = self.path / "recovered"
        self.run_diet("restore", "--variant", "original", "--out", dest)
        self.assertEqual((dest / "pricing.py").read_text(), replay.ORIGINAL)
        corrected = self.propose(weak, replay.REDUCED, resolution={"1": "Restored the range guard."})
        self.assertEqual(corrected["decisions"][-1]["status"], "accepted")
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)

    def test_rejection_without_gap_or_without_tree_does_not_block_valid_retry(self):
        self.capture()
        invalid = self.propose(old="missing preimage\n", limitations=["No matching source."])["decisions"][-1]
        self.assertEqual(invalid["status"], "rejected")
        self.assertIsNone(invalid["snapshot"])
        rejected = self.propose(verdict="reject")["decisions"][-1]
        retry = self.propose()["decisions"][-1]
        self.assertEqual(rejected["snapshot"], retry["snapshot"])
        self.assertEqual(retry["status"], "accepted")

    def test_agreed_failure_overrides_a_prior_reviewer_gap(self):
        self.capture()
        self.propose(new=replay.BASE, verdict="reject", limitations=["Negative inputs untested."])
        retry = self.propose(new=replay.BASE)["decisions"][-1]
        self.assertEqual(retry["status"], "rejected")
        self.assertTrue(any(c["status"] == "failed" for c in retry["checks"]))

    def test_legacy_acceptance_after_gap_cannot_be_applied_or_reported(self):
        self.capture()
        weak = replay.REDUCED.replace("< 1", "== 0")
        self.propose(new=weak, limitations=["Negative inputs untested."])
        self.propose(new=weak)
        path = self.session / "state.json"
        state = json.loads(path.read_bytes())
        journal = state.pop("journal")
        state.update(schema_version=1, decisions=journal["decisions"], selected_snapshot=journal["selected_snapshot"])
        first, last = state["decisions"]
        last.update(status="accepted", reason="Legacy retry")
        state["selected_snapshot"] = last["snapshot"]
        replay.write_json(path, state)
        self.assert_selection_blocked(state)
        # In 0.2.3 a reviewer rejection left no check rows before the invalid retry.
        first["proposal"]["verdict"] = "reject"
        first.update(status="rejected", checks=[], reason=first["proposal"]["challenger"])
        first.pop("unverified")
        replay.write_json(path, state)
        self.assert_selection_blocked(state)

    def test_capture_dirty_original_reject_regression_apply_scoped_and_restore(self):
        tracked = self.repo / "checkout.py"
        tracked.write_text(tracked.read_text() + "# staged unrelated edit\n")
        bc_diet._git(self.repo, "add", "--", tracked.name)
        tracked.write_text(tracked.read_text() + "# unstaged unrelated edit\n")
        untracked = self.repo / "payment ✓ note.bin"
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
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.REDUCED)
        self.assertEqual(bc_diet._index(self.repo), index)
        self.assertEqual(self.apply_preview()["status"], "already-selected")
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
        self.apply_preview()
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
            self.apply_preview()
        bc_diet._git(self.repo, "add", "note")
        with self.assertRaisesRegex(ValueError, "index changed"):
            self.apply_preview()
        self.assertEqual((self.repo / "pricing.py").read_text(), replay.ORIGINAL)

    def ignore_candidate(self, path, original, selected):
        ignore = self.repo / path
        ignore.parent.mkdir(parents=True, exist_ok=True)
        ignore.write_bytes(selected.encode())
        bc_diet._git(self.repo, "add", "-f", "--", path)
        bc_diet._git(self.repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "commit", "-qm", "Base ignore rules")
        ignore.write_bytes(original.encode())
        self.contract["scope"].append(path)
        state = self.capture()
        decision = self.propose(original, selected, path)["decisions"][-1]
        self.assertEqual(decision["status"], "accepted", decision)
        return state

    def test_apply_hides_captured_untracked_file_but_keeps_bytes_and_index(self):
        note = self.repo / "scratch-note.txt"
        note.write_bytes(b"\x00original\xff")
        ignore = ".gitignore"
        selected = "scratch-note.txt\n"
        original = selected + "!scratch-note.txt\n"
        state = self.ignore_candidate(ignore, original, selected)
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        self.assertEqual(note.read_bytes(), b"\x00original\xff")
        self.assertNotIn(note.name, bc_diet._names(bc_diet._git(
            self.repo, "ls-files", "--others", "--exclude-standard", "-z")))
        self.assertEqual(state["source"]["index"], bc_diet._index(self.repo))
        self.assertEqual(state["source"]["head"], bc_diet._git(self.repo, "rev-parse", "HEAD").decode().strip())
        self.assertEqual(state["source"]["branch"], bc_diet._git(self.repo, "branch", "--show-current").decode().strip())
        for variant, rules in [("original", original), ("reduced", selected)]:
            out = self.path / variant
            self.run_diet("restore", "--out", out, "--variant", variant)
            self.assertEqual((out / ignore).read_bytes(), rules.encode())
            self.assertEqual((out / note.name).read_bytes(), note.read_bytes())
        note.write_bytes(b"concurrent edit while ignored")
        with self.assertRaisesRegex(ValueError, "working bytes"):
            self.apply_preview()

    def test_nested_ignore_preflight_refuses_newly_exposed_untracked_directory(self):
        subdir = self.repo / "sub"
        note = subdir / "notes" / "deep" / "user.txt"
        note.parent.mkdir(parents=True)
        note.write_bytes(b"private")
        original, selected = "notes/\n", "# keep notes visible\n"
        self.ignore_candidate("sub/.gitignore", original, selected)
        with self.assertRaisesRegex(ValueError, "sub/notes/deep/user.txt"):
            self.apply_preview()
        self.assertEqual((subdir / ".gitignore").read_bytes(), original.encode())
        self.assertEqual(note.read_bytes(), b"private")

    def test_ignore_preflight_respects_nested_and_info_excludes(self):
        (self.repo / ".git" / "info" / "exclude").write_text("*.local\n")
        subdir = self.repo / "tmp"
        subdir.mkdir()
        (subdir / ".gitignore").write_text("*.bin\n")
        for name in ("saved.bin", "private.local"):
            (subdir / name).write_bytes(b"untouched")
        self.ignore_candidate(".gitignore", "tmp/*.bin\n*.local\n", "# local excludes remain\n")
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual(self.apply_preview()["status"], "already-selected")
        self.assertEqual((subdir / "saved.bin").read_bytes(), b"untouched")

    def test_missing_or_modified_captured_file_blocks_before_ignore_write(self):
        note = self.repo / "scratch-note.txt"
        note.write_bytes(b"captured")
        original, selected = "scratch-note.txt\n!scratch-note.txt\n", "scratch-note.txt\n"
        self.ignore_candidate(".gitignore", original, selected)
        note.unlink()
        with self.assertRaisesRegex(ValueError, "working bytes"):
            self.apply_preview()
        note.write_bytes(b"other user edit")
        with self.assertRaisesRegex(ValueError, "working bytes"):
            self.apply_preview()
        self.assertEqual((self.repo / ".gitignore").read_bytes(), original.encode())
        self.assertEqual(note.read_bytes(), b"other user edit")

    def test_capture_before_minor_upgrade_still_detects_real_drift(self):
        import bc
        from bc_core import identity, snapshot
        state = self.capture()
        snap = snapshot(self.repo, base=state["base"])
        snap.pop("id")
        for version in ("0.2.8", "0.2.9"):
            state["review_snapshot_id"] = identity(dict(snap, runtime_version=version))
            self.assertTrue(bc.matches_capture(self.repo, state))
        (self.repo / "pricing.py").write_bytes(b"# drift\n")
        self.assertFalse(bc.matches_capture(self.repo, state))

    def test_git_conversion_refuses_before_checkout_write(self):
        path = self.repo / "pricing.py"
        (self.repo / ".gitattributes").write_bytes(b"pricing.py text eol=crlf\n")
        before, index = path.read_bytes(), bc_diet._index(self.repo)
        self.capture()
        preview = self.propose()
        self.assertEqual(preview["selection_status"], "accepted")
        with self.assertRaisesRegex(ValueError, "conversion"):
            self.apply_preview(preview)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(bc_diet._index(self.repo), index)

    def test_write_error_rolls_back_only_our_writes(self):
        self.capture()
        preview = self.propose()
        real = bc_diet._git
        file = self.repo / "pricing.py"
        for concurrent in (False, True):
            def interrupt(cwd, *args, **kwargs):
                value = real(cwd, *args, **kwargs)
                if cwd == self.repo and args[:2] == ("apply", "--binary"):
                    if concurrent:
                        file.write_bytes(b"concurrent edit\n")
                    raise OSError("write error")
                return value
            with patch.object(bc_diet, "_git", interrupt), self.assertRaisesRegex(ValueError, "write error"):
                self.apply_preview(preview)
            self.assertEqual(file.read_bytes(), b"concurrent edit\n" if concurrent else replay.ORIGINAL.encode())

    def test_retained_file_becomes_candidate_directory(self):
        note = self.repo / "note"
        note.write_bytes(b"old\n")
        self.contract["scope"] += ["note", "note/item"]
        self.capture()
        delta = ("diff --git a/note b/note\ndeleted file mode 100644\n--- a/note\n+++ /dev/null\n"
                 "@@ -1 +0,0 @@\n-old\ndiff --git a/note/item b/note/item\nnew file mode 100644\n"
                 "--- /dev/null\n+++ b/note/item\n@@ -0,0 +1 @@\n+new\n")
        decision = self.propose(extra=delta)["decisions"][-1]
        self.assertEqual(decision["status"], "accepted", decision)
        self.assertEqual(self.apply_preview()["status"], "applied")
        self.assertEqual((note / "item").read_text(), "new\n")
        self.assertEqual(self.apply_preview()["status"], "already-selected")

    def test_timeout_reaps_descendants_and_preserves_selection_and_diagnostics(self):
        # Run quickly on the original. Only the proposed pricing bytes start
        # the process tree, so an incomplete check cannot select the candidate.
        script = self.path / "processes.py"
        script.write_text("""import os, signal, subprocess, sys, time
from pathlib import Path
role, output_dir, stubborn = sys.argv[1:]
output = Path(output_dir)
if role == 'parent' and '_validated_total' in Path('pricing.py').read_text():
    sys.exit(0)
if stubborn == 'yes' and role != 'parent':
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if hasattr(signal, 'SIGBREAK'):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
(output / (role + stubborn)).write_text(str(os.getpid()))
if role != 'grandchild':
    child = 'child' if role == 'parent' else 'grandchild'
    subprocess.Popen([sys.executable, __file__, child, output_dir, stubborn])
    while not (output / ('grandchild' + stubborn)).exists():
        time.sleep(.01)
if role == 'parent':
    print('tree started ' + 'x' * 34000, flush=True)
time.sleep(2.2)
(output / ('late-' + role + stubborn)).write_text('still alive')
""")
        self.contract["assets"].append("processes.py")
        for stubborn in ("no", "yes"):
            self.contract["checks"].append({"id": "lifecycle-" + stubborn, "covers": ["public"],
                "argv": ["{python}", "-I", "{checks}/processes.py", "parent", str(self.path), stubborn]})
        sentinel = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            state = self.capture("--timeout", 1)
            result = self.propose()
            self.assertEqual(result["selected_snapshot"], state["selected_snapshot"])
            decision = result["decisions"][-1]
            self.assertEqual(decision["status"], "unverified")
            rows = [r for r in decision["checks"] if r["id"].startswith("lifecycle-")]
            self.assertEqual([r["status"] for r in rows], ["timeout", "timeout"],
                             [(r["status"], r["output"][:120]) for r in rows])
            for stubborn in ("no", "yes"):
                for role in ("parent", "child", "grandchild"):
                    self.assertGreater(int((self.path / (role + stubborn)).read_text()), 0)
            time.sleep(2.3)
            self.assertEqual(list(self.path.glob("late-*")), [])
            for row in rows:
                self.assertTrue(row["truncated"])
                self.assertTrue(row["output"].startswith("tree started"))
                self.assertLessEqual(len(row["output"]), 32768)
            self.assertIsNone(sentinel.poll())
        finally:
            sentinel.terminate()
            sentinel.wait(timeout=5)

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
