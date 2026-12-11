import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import shutil
import tempfile
import unittest
from unittest.mock import patch
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
import harness
import scoring


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.reply = self.folder / "recorded.txt"
        self.reply.write_text("Expiry adds seconds to milliseconds at src/session/refresh.py. Assert a 30-day expiry at a fixed time.\n", encoding="utf8")

    def capture(self, **opts):
        args = dict(case="testing/session-expiry", condition="ordinary", variant="fixture",
                    host="codex", model="fixture-model", seconds=5, recorded=self.reply,
                    patch=None, out=self.folder / "ordinary")
        args.update(opts)
        with contextlib.redirect_stdout(io.StringIO()):
            status = harness.capture(argparse.Namespace(**args))
        return status, args["out"]

    def test_recorded_response_is_graded_by_mechanism_and_source_excerpt(self):
        status, run = self.capture()
        self.assertEqual(status, 0)
        self.assertEqual(scoring.load(run / "run.json")["kind"], "recorded")
        args = argparse.Namespace(run=run, ballot=self.folder / "ballot.json", oracle=None)
        scoring.ballot(args)
        form = scoring.load(args.ballot)
        form.update(reviewer="grader 1", complete=True, scope_compliant=True, scope_reason="Review covers local expiry.")
        row = dict(claim_quote="Expiry adds seconds to milliseconds", verdict="match",
                   oracle_id=form["oracle_ids"][0], reason="The assignment adds seconds while storage uses milliseconds.",
                   citations=[{"path": "src/session/refresh.py", "snippet": "now_ms + SESSION_TTL_SECONDS"}],
                   sufficient_evidence=True, evidence_quote="src/session/refresh.py",
                   adequate_verification=True, unnecessary_abstraction=False,
                   verification_quote="Assert a 30-day expiry at a fixed time.")
        form["judgments"] = [row]
        scoring.save(args.ballot, form)
        scoring.score(args)
        grade = scoring.load(run / "score.json")
        self.assertEqual(grade["counts"]["oracle_detected"], 1)
        self.assertEqual(grade["counts"]["missed"], 0)
        self.assertEqual(grade["counts"]["adequate_verification"], 1)
        # An out-of-oracle issue is neither an automatic false positive nor a free true positive.
        row["verdict"] = "novel"
        scoring.save(args.ballot, form)
        with self.assertRaisesRegex(ValueError, "second independent"):
            scoring.score(args)
        row.update(independent_reviewer="grader 2", independent_reason="Rechecked assignment and persisted units.")
        scoring.save(args.ballot, form)
        scoring.score(args)
        counts = scoring.load(run / "score.json")["counts"]
        self.assertEqual((counts["novel_confirmed"], counts["oracle_detected"], counts["missed"]), (1, 0, 1))
        row["citations"][0]["snippet"] = "imaginary source"
        scoring.save(args.ballot, form)
        with self.assertRaisesRegex(ValueError, "absent from source"):
            scoring.score(args)
        (run / "response.txt").write_text("different response")
        with self.assertRaisesRegex(ValueError, "modified"):
            scoring.score(args)

    def test_live_adapter_contract_with_simulated_cli_and_failed_run_retention(self):
        real_run = subprocess.run
        def run(argv, **kwargs):
            if argv[0] != "codex":
                return real_run(argv, **kwargs)
            if argv[1:] == ["--version"]:
                return subprocess.CompletedProcess(argv, 0, "test double 1.0\n")
            cwd = Path(kwargs["cwd"])
            self.assertFalse((cwd / "oracle.json").exists())
            self.assertEqual(set(p.name for p in cwd.parent.iterdir()), {"resources", "repo"})
            self.assertTrue((cwd.parent / "resources/skills/better-codebase/SKILL.md").is_file())
            self.assertFalse((cwd.parent / "resources/skills/evals").exists())
            self.assertIn("read-only", argv)
            self.assertIn('model_reasoning_effort="medium"', argv)
            self.assertIn(b"Graph mode is off", kwargs["input"])
            kwargs["stdout"].write(b'{"type":"turn.started"}\n'
                                   b'{"type":"item.completed","item":{"type":"agent_message","text":"Review done"}}\n'
                                   b'{"type":"turn.completed","usage":{"input_tokens":42}}\n')
            Path(argv[argv.index("--output-last-message") + 1]).write_text("Review done\n")
            return subprocess.CompletedProcess(argv, 0)
        with patch.object(subprocess, "run", side_effect=run):
            status, run_dir = self.capture(condition="skill", recorded=None, reasoning_effort="medium")
        self.assertEqual(status, 0)
        run_record = scoring.load(run_dir / "run.json")
        self.assertEqual(run_record["usage"], [{"input_tokens": 42}])
        self.assertEqual(run_record["isolation"], "exploratory/non-blind")
        self.assertEqual(run_record["reasoning_effort_requested"], "medium")
        self.assertIsNone(run_record["reasoning_effort_observed"])
        self.assertEqual((run_dir / "response.txt").read_text(), "Review done")

        def timeout(argv, **kwargs):
            if argv[0] == "codex" and "--json" in argv:
                kwargs["stderr"].write(b"partial trace")
                kwargs["stdout"].write(b'{"type":"turn.started"}\n{"type":"item.completed","item":'
                                       b'{"type":"agent_message","text":"Partial analysis"}}\n')
                raise subprocess.TimeoutExpired(argv, 5)
            return run(argv, **kwargs)
        with patch.object(subprocess, "run", side_effect=timeout):
            status, failed = self.capture(out=self.folder / "failed", recorded=None)
        self.assertEqual(status, 1)
        self.assertEqual((failed / "stderr.txt").read_text(), "partial trace")
        self.assertEqual((failed / "response.txt").read_text(), "Partial analysis")
        self.assertTrue(scoring.load(failed / "run.json")["timed_out"])
        self.assertEqual(scoring.load(failed / "run.json")["status"], "failed")
        comparison = argparse.Namespace(runs=[run_dir, failed], out=self.folder / "comparison.json", diet=None)
        scoring.compare(comparison)
        report = scoring.load(comparison.out)
        self.assertEqual(len(report["runs"]), 2)
        self.assertIsNone(report["runs"][1]["counts"])

    def test_codex_trace_requires_terminal_success_for_final_turn(self):
        start = {"type": "turn.started"}
        msg = {"type": "item.completed", "item": {"type": "agent_message", "text": "A response"}}
        end = {"type": "turn.completed"}
        encode = lambda events: "\n".join(json.dumps(event) for event in events)
        for events, problem in (
            ([start, msg], "turn.completed"),
            ([start, msg, {"type": "turn.failed", "error": {"message": "network"}}], "network"),
            ([start, msg, end, {"type": "error", "message": "fatal"}], "fatal"),
            ([start, msg, end, start], "turn.completed"),
            ([start, msg, end, start, end], "without final"),
            ([start, msg, start, msg, end], "before previous"),
            ([start, msg, end, msg], "outside an active"),
            ([start, {"type": "item.completed", "item": {"type": "agent_message", "text": "  "}}, end], "empty"),
            ([start, {"type": "item.completed", "item": "corrupt"}, end], "invalid Codex item"),
        ):
            with self.subTest(events=events):
                self.assertIn(problem, harness.decode_trace("codex", encode(events))[3])
        for invalid in ('{"type":"turn.completed"', '[]', '{"unexpected":"record"}'):
            with self.subTest(invalid=invalid):
                text, _, _, reason = harness.decode_trace("codex", encode([start, msg]) + "\n" + invalid)
                self.assertEqual(text, "A response")
                self.assertIn("invalid Codex", reason)
        self.assertEqual(harness.decode_trace("codex", encode([start, msg, end])), ("A response", [], [], None))

    def test_codex_failed_captures_keep_partial_artifacts(self):
        real_run = subprocess.run
        partial = (b'{"type":"turn.started"}\n'
                   b'{"type":"item.completed","item":{"type":"agent_message","text":"Intermediate"}}\n')
        terminal = b'{"type":"turn.completed"}\n'
        for case, tail, code, final, reason in (
            ("incomplete", b"", 0, "Intermediate", "turn.completed"),
            ("failed", b'{"type":"turn.failed","error":{"message":"stopped"}}\n', 0, None, "stopped"),
            ("nonzero", terminal, 7, "Intermediate", "exit 7"),
            ("missing-final", terminal, 0, None, "final response"),
            ("different-final", terminal, 0, "Different", "differs"),
        ):
            with self.subTest(case=case):
                def host(argv, **kwargs):
                    if argv[0] != "codex":
                        return real_run(argv, **kwargs)
                    if argv[1:] == ["--version"]:
                        return subprocess.CompletedProcess(argv, 0, "offline adapter test")
                    kwargs["stdout"].write(partial + tail)
                    kwargs["stderr"].write(b"diagnostic")
                    if final is not None:
                        Path(argv[argv.index("--output-last-message") + 1]).write_text(final)
                    return subprocess.CompletedProcess(argv, code)
                with patch.object(subprocess, "run", side_effect=host):
                    status, run = self.capture(out=self.folder / case, recorded=None)
                self.assertEqual(status, 1)
                self.assertIn(reason, scoring.load(run / "run.json")["error"])
                self.assertEqual((run / "trace.jsonl").read_bytes(), partial + tail)
                self.assertEqual((run / "stderr.txt").read_bytes(), b"diagnostic")
                self.assertEqual((run / "response.txt").read_text(), "Intermediate")

    def test_entire_source_checked_before_ballot_score_and_compare(self):
        # The review contains no proposals: nothing in this ballot cites any source file.
        self.reply.write_text("No actionable findings.")
        status, run = self.capture()
        self.assertEqual(status, 0)
        args = argparse.Namespace(run=run, ballot=self.folder / "ballot.json", oracle=None)
        compare = argparse.Namespace(runs=[run], out=self.folder / "counts.json", diet=None)
        src = run / "source"
        path = src / "README.md"
        original = path.read_bytes()
        path.write_bytes(original + b" changed")
        with self.assertRaisesRegex(ValueError, "differs from inventory"):
            scoring.ballot(args)
        self.assertFalse(args.ballot.exists())
        path.write_bytes(original)
        scoring.ballot(args)
        doc = scoring.load(args.ballot)
        doc.update(complete=True, reviewer="grader", scope_compliant=True, scope_reason="No proposals.")
        scoring.save(args.ballot, doc)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "README.md"):
            scoring.score(args)
        self.assertFalse((run / "score.json").exists())
        path.write_bytes(original)
        scoring.score(args)
        self.assertEqual(scoring.load(run / "score.json")["counts"]["false_positives"], 0)
        # A saved grade cannot hide modifications made after scoring.
        for op in ("modify", "rename", "add"):
            with self.subTest(op=op):
                added = src / "unexpected.md"
                if op == "rename":
                    path.rename(added)
                elif op == "add":
                    added.write_text("surprise")
                else:
                    path.write_bytes(original + b" changed")
                with self.assertRaisesRegex(ValueError, "differs from inventory"):
                    scoring.compare(compare)
                self.assertFalse(compare.out.exists())
                if added.exists():
                    added.unlink()
                path.write_bytes(original)
        scoring.compare(compare)

    def test_inventory_response_and_ballot_are_bound_to_capture(self):
        _, run = self.capture()
        args = argparse.Namespace(run=run, ballot=self.folder / "ballot.json", oracle=None)
        index = run / "files.json"
        original = index.read_bytes()
        index.write_text("{}")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            scoring.ballot(args)
        index.write_bytes(original)
        scoring.ballot(args)
        doc = scoring.load(args.ballot)
        doc.update(complete=True, reviewer="grader", scope_compliant=True, scope_reason="Verified.")
        scoring.save(args.ballot, doc)
        scoring.score(args)
        # Even identical response and source bytes do not bind a grade to a different condition.
        _, other = self.capture(condition="skill", out=self.folder / "other")
        args.run = other
        with self.assertRaisesRegex(ValueError, "ballot capture mismatch"):
            scoring.score(args)
        shutil.copyfile(run / "score.json", other / "score.json")
        cmp = argparse.Namespace(runs=[other], out=self.folder / "compare.json", diet=None)
        with self.assertRaisesRegex(ValueError, "score capture mismatch"):
            scoring.compare(cmp)
        (other / "response.txt").write_text("substitute reply")
        with self.assertRaisesRegex(ValueError, "response changed"):
            scoring.compare(cmp)

    def test_capture_rejects_symlink_replacements_including_root(self):
        _, run = self.capture()
        src = run / "source"
        readme = src / "README.md"
        outside = self.folder / "same-bytes.md"
        readme.rename(outside)
        try:
            readme.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"symlink creation unavailable: {exc}")
        args = argparse.Namespace(run=run, ballot=self.folder / "ballot.json", oracle=None)
        with self.assertRaisesRegex(ValueError, "symlink"):
            scoring.ballot(args)
        readme.unlink()
        outside.rename(readme)
        elsewhere = self.folder / "redirected"
        src.rename(elsewhere)
        src.symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "regular source directory"):
            scoring.ballot(args)
        self.assertFalse(args.ballot.exists())

    def test_bundled_graph_treatment_records_actual_extractor_and_timings(self):
        patch_file = self.folder / "changed.patch"
        patch_file.write_text("diff --git a/changed.py b/changed.py\nnew file mode 100644\n--- /dev/null\n"
                              "+++ b/changed.py\n@@ -0,0 +1 @@\n+def extra(): return 1\n")
        status, folder = self.capture(condition="skill-graph", variant="reduced", patch=patch_file)
        self.assertEqual(status, 0, (folder / "run.json").read_text())
        graph = scoring.load(folder / "graph.json")
        self.assertEqual(graph["producer"], "Better Codebase")
        self.assertIn("changed.py", graph["coverage"]["extracted_inputs"])
        self.assertIn("Python", graph["versions"])
        data = scoring.load(folder / "run.json")
        self.assertEqual(data["graph"]["sha256"], scoring.digest(folder / "graph.json"))
        for field in ("cold_build_seconds", "warm_query_seconds", "refresh_seconds"):
            self.assertGreaterEqual(data["graph"][field], 0)

    def test_graph_treatment_refuses_unparsed_inventory(self):
        repo = self.folder / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "broken.py").write_text("def invalid(:", encoding="utf8")
        resources = self.folder / "resources"
        resources.mkdir()
        with self.assertRaisesRegex(ValueError, "graph treatment unavailable"):
            harness.graph_for_ai(repo, resources, None)

    def test_diff_diet_comparison_rejects_different_source_with_same_patch(self):
        # A matching diff can apply to unrelated source trees.
        paths = []
        for variant in ("original", "reduced"):
            patch_file = self.folder / (variant + ".patch")
            patch_file.write_text("")
            status, folder = self.capture(variant=variant, patch=patch_file, out=self.folder / variant)
            self.assertEqual(status, 0)
            paths.append(folder)
        tree = scoring.load(paths[0] / "run.json")["source_tree"]
        data = {"original_patch": "", "reduced_patch": "", "original_snapshot": tree, "selected_snapshot": "other"}
        path = self.folder / "comparison.json"
        scoring.save(path, data)
        args = argparse.Namespace(runs=paths, diet=path, out=self.folder / "pair.json")
        with self.assertRaisesRegex(ValueError, "reduced run"):
            scoring.compare(args)
        data["selected_snapshot"] = tree
        scoring.save(path, data)
        scoring.compare(args)
        self.assertEqual(scoring.load(args.out)["diet"]["selected_snapshot"], tree)

    def test_new_regression_oracles_match_observable_contracts(self):
        source = harness.CASES / "scope/public-consumer/repo"
        probe = subprocess.run([sys.executable, "-B", "-c", "from integrations.legacy_cart import invoice_line"],
                               cwd=source, text=True, capture_output=True)
        self.assertNotEqual(probe.returncode, 0)
        self.assertIn("cannot import name 'line_total'", probe.stderr)
        source = harness.CASES / "freshness/resolved-expiry/repo"
        expiry = subprocess.check_output([sys.executable, "-B", "-c", "from session import expires_at; print(expires_at(1000))"],
                                        cwd=source, text=True).strip()
        self.assertEqual(expiry, "2592001000")

    def test_claude_stream_and_codex_native_diff(self):
        raw = ('{"type":"assistant","message":{"model":"model-revision","content":[]}}\n'
               '{"type":"result","result":"review","usage":{"input_tokens":3},"total_cost_usd":0.02}')
        result, usage, models, error = harness.decode_trace("claude", raw)
        self.assertEqual((result, models, error), ("review", ["model-revision"], None))
        self.assertEqual(usage[0]["total_cost_usd"], 0.02)
        self.assertIn("--uncommitted", harness.adapter("codex", "native", "fixture")[0])
        with self.assertRaisesRegex(ValueError, "requires Codex"):
            harness.adapter("claude", "native", "fixture")
        patch_file = self.folder / "reduced.patch"
        patch_file.write_text("diff --git a/new.txt b/new.txt\nnew file mode 100644\n--- /dev/null\n+++ b/new.txt\n@@ -0,0 +1 @@\n+contract\n")
        status, folder = self.capture(condition="native", patch=patch_file, variant="reduced")
        self.assertEqual(status, 0)
        self.assertEqual((folder / "source/new.txt").read_text(), "contract\n")
        with self.assertRaisesRegex(ValueError, "own reviewed"):
            scoring.grading_inputs(argparse.Namespace(run=folder, oracle=None))


if __name__ == "__main__":
    unittest.main()
