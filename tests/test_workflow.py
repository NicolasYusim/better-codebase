"""Run the installed CLI from a foreign working directory against real Git bytes."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReviewWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.repo = self.work / "project ✓ A"
        self.repo.mkdir()
        installed = self.work / "installed skill"
        shutil.copytree(ROOT / "skills" / "better-codebase", installed,
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.script = installed / "runtime" / "bc.py"
        self.out = self.work / "résumé"
        self.git("init", "-q")
        self.file = self.repo / "billing.py"
        self.file.write_bytes(b"def calculate(amount):\n    return amount\n")
        self.git("add", "billing.py")
        self.git("commit", "-qm", "fixture")
        self.file.write_bytes(b"def calculate(amount):\n    raise ValueError(amount)\n")

    def git(self, *args):
        env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.check_output(["git","-c","core.autocrlf=false","-c","commit.gpgSign=false",
                                        "-c","user.name=fixture","-c","user.email=fixture@invalid",
                                        "-c","core.hooksPath=" + os.devnull,"-C",str(self.repo),*args], env=env)

    def cli(self, *args, ok=True, env=None):
        result = subprocess.run([sys.executable, str(self.script), *map(str,args)], cwd=self.work,
                                capture_output=True, encoding="utf-8", env=env)
        if ok:
            self.assertEqual(0,result.returncode,result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(0,result.returncode)
        return result.stderr

    def review(self, *args, **kw):
        return self.cli("review","--repo",self.repo,"--graph","off",*args,**kw)

    def test_brief_matches_review_without_writing_or_claiming_graph_coverage(self):
        quick = self.cli("review", "--repo", self.repo, "--brief", "--diff")
        full = self.review("--diff")
        self.assertEqual(quick["snapshot"], full["snapshot"]["id"])
        self.assertEqual(quick["routing"], full["routing"])
        self.assertEqual(quick["paths"], ["billing.py"])
        self.assertEqual(quick["graph"], "disabled")
        self.assertEqual(quick["traversal"], "not_run")
        self.assertIn("consumers", " ".join(quick["limitations"]))
        self.assertNotIn("files", quick)
        for i in range(14):
            (self.repo / f"{i}.txt").write_text("changed")
        many = self.review("--brief", "--diff")
        self.assertNotEqual(quick["snapshot"], many["snapshot"])
        self.assertEqual(many["selected"], 15)
        self.assertEqual(len(many["paths"]), 12)
        self.assertTrue(any("12 of 15" in s for s in many["limitations"]))
        for flags in (["--graph", "build"], ["--graph", "auto"], ["--depth", "full"],
                      ["--action", "plan"], ["--out", self.out], ["--observations", "missing"],
                      ["--diet-result", "missing"], ["--diet-session", "missing"]):
            self.assertIn("--brief", self.cli("review", "--repo", self.repo, "--brief", *flags, ok=False))
        self.assertFalse(self.out.exists())

    def test_worktree_brief_needs_no_writable_temp_directory(self):
        # Deny temporary storage inside the installed process even on privileged CI runners.
        script = (
            "import runpy, sys, tempfile\n"
            "def deny(*args, **kwargs): raise PermissionError('no scratch space')\n"
            "tempfile.mkdtemp = deny\n"
            "sys.argv = sys.argv[1:]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')"
        )
        process = subprocess.run(
            [sys.executable, "-I", "-c", script, str(self.script),
             "review", "--repo", str(self.repo), "--brief", "--diff"],
            cwd=self.work, capture_output=True, encoding="utf-8")
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout)
        self.assertEqual(summary["paths"], ["billing.py"])
        self.assertEqual(summary["snapshot"], self.review("--diff")["snapshot"]["id"])

    def test_diff_summary_and_query_keep_one_snapshot(self):
        summary = self.cli("review", "--repo", self.repo, "--base", "HEAD", "--diff", "--graph", "build",
                           "--out", self.out)
        saved = json.loads(Path(summary["report"]).read_bytes())
        self.assertEqual(summary["snapshot"], saved["snapshot"]["id"])
        self.assertTrue(saved["snapshot"]["diff"])
        self.assertEqual(summary["routing"], saved["routing"])
        self.assertEqual(summary["changed"], 1)
        self.assertEqual(summary["selected"], 1)
        self.assertEqual(summary["traversal"], "exhausted_index")
        self.assertNotIn("nodes", summary)
        result = self.cli("query", "--report", summary["report"], "--operation", "impact")
        self.assertTrue(result["nodes"])
        check = self.cli("recheck", "--repo", self.repo, "--report", summary["report"])
        self.assertEqual(check["freshness"], "same_snapshot")
        self.assertEqual(check["previous"], summary["snapshot"])

    def observations(self, report, **overrides):
        item = dict(key="calculate/positive-amount",owner="testing",strength="SUPPORTED",
                    mechanism="calculate unconditionally raises for a positive amount.",
                    consequence="Valid amounts fail.",impact="HIGH",reach="LOCAL",confidence="HIGH",
                    change_risk="LOW",smallest_change="Restore the return value for valid amounts.",
                    verification="Assert calculate(5) returns 5.",challenge="Preserve the existing public entry point.",
                    evidence=[dict(path="billing.py",line=2)])
        spec = dict(snapshot=report["snapshot"]["id"],findings=[item],recommendation="Plan first",
                    coverage={"testing":{"status":"reviewed","reason":"Inspected calculate and its contract."}})
        spec.update(overrides)
        path=self.work / "observation.json"
        path.write_text(json.dumps(spec),encoding="utf-8")
        return path

    def test_readonly_package_quick_routes_and_output_contract(self):
        index=(self.repo / ".git" / "index").read_bytes()
        head=self.git("rev-parse","HEAD")
        config=(self.repo / ".git" / "config").read_bytes()
        raw=self.file.read_bytes()
        report=self.review("--diff","--owner","simplicity=check the proposed new entry point")
        self.assertEqual({"testing","simplicity"},set(report["routing"]))
        self.assertEqual(set(report["coverage"][owner]["status"] for owner in report["coverage"]),{"not_reviewed"})
        self.assertEqual("Review pending",report["recommendation"])
        path=self.observations(report)
        result=self.review("--diff","--observations",path,"--out",self.out)
        report=json.loads(Path(result["report"]).read_bytes())
        record=report["findings"][0]
        self.assertEqual(hashlib.sha256(raw).hexdigest(),record["evidence"][0]["fingerprint"])
        self.assertIn("raise ValueError",record["evidence"][0]["snippet"])
        self.assertIn(record["verification"],(self.out / "report.md").read_text(encoding="utf-8"))
        self.assertIn("Content-Security-Policy",(self.out / "report.html").read_text(encoding="utf-8"))
        self.assertEqual(self.git("rev-parse","HEAD"),head)
        self.assertEqual((self.repo / ".git" / "config").read_bytes(),config)
        self.assertEqual((self.repo / ".git" / "index").read_bytes(),index)
        self.assertEqual(self.file.read_bytes(),raw)
        self.assertFalse(list(self.repo.glob("report.*")))
        self.assertIn("outside",self.review("--out",self.repo / "results",ok=False))

    def test_stale_observations_require_reinspection_and_ids_survive_moved_code(self):
        initial=self.review()
        original=self.review("--observations",self.observations(initial),"--out",self.out)
        report_path=Path(original["report"])
        first=json.loads(report_path.read_bytes())["findings"][0]
        same=self.cli("recheck","--repo",self.repo,"--report",report_path)
        self.assertEqual(same["findings"][0]["state"],"confirm_mechanism")
        self.file.write_bytes(b"\n"+self.file.read_bytes())
        obs=self.observations(initial)
        self.assertIn("current snapshot",self.review("--observations",obs,ok=False))
        stale=self.cli("recheck","--repo",self.repo,"--report",report_path)
        self.assertEqual("reinspect_changed_evidence",stale["findings"][0]["state"])
        data=json.loads(obs.read_bytes())
        data["snapshot"]=self.review()["snapshot"]["id"]
        data["findings"][0]["evidence"][0]["line"]=3
        obs.write_text(json.dumps(data))
        new=self.review("--observations",obs)["findings"][0]
        self.assertEqual(first["id"],new["id"])
        self.assertNotEqual(first["snapshot"],new["snapshot"])
        data["findings"][0]["status"]="resolved"
        obs.write_text(json.dumps(data))
        self.review("--observations",obs,"--out",self.out)
        self.assertEqual("closed",self.cli("recheck","--repo",self.repo,"--report",report_path)["findings"][0]["state"])

    def test_runtime_change_is_distinct_from_source_drift(self):
        core = self.script.with_name("bc_core.py")
        current = core.read_bytes()
        release = next(line for line in current.splitlines() if line.startswith(b"VERSION = "))
        for version in ("0.2.6", "0.2.7"):
            core.write_bytes(current.replace(release, f'VERSION = "{version}"'.encode()))
            saved = self.review("--out", self.out)
            core.write_bytes(current)
            result = self.cli("recheck", "--repo", self.repo, "--report", saved["report"])
            self.assertTrue(result["runtime_changed"])
            self.assertEqual(result["freshness"], "runtime_changed")
            self.assertEqual(result["source_freshness"], "unchanged")
            self.assertFalse(result["requires_reinspection"])
        self.file.write_bytes(b"# drift\n")
        changed = self.cli("recheck", "--repo", self.repo, "--report", saved["report"])
        self.assertTrue(changed["runtime_changed"])
        self.assertEqual(changed["source_freshness"], "changed")
        self.assertTrue(changed["requires_reinspection"])

    def test_bind_observations_to_import_roots_only_when_requested(self):
        for folder in ("nested", "other"):
            (self.repo / folder).mkdir()
            (self.repo / folder / "price.py").write_text("def fee(): return 1\n")
        (self.repo / "caller.py").write_text("from price import fee\nfee()\n")
        args = ("review", "--repo", self.repo, "--graph", "build", "--python-root")
        report = self.cli(*args, "nested")
        obs = self.observations(report, graph_id=report["graph"]["graph_id"])
        self.assertIn("graph id", self.cli(*args, "other", "--observations", obs, ok=False))
        saved = self.cli(*args, "nested", "--observations", obs, "--out", self.out)
        check = ("recheck", "--repo", self.repo, "--report", saved["report"])
        self.assertEqual(self.cli(*check)["graph_freshness"], "unchanged")
        new = self.cli(*check, "--python-root", "other")
        self.assertEqual(new["graph_freshness"], "changed")
        self.assertEqual(new["source_freshness"], "unchanged")
        self.assertTrue(new["requires_reinspection"])
        self.assertIn("graph id", self.cli(*args, "other", "--observations", self.observations(report), ok=False))
        self.cli(*args, "other", "--observations", self.observations(report, graph_id=None))

    def test_partial_graph_cannot_validate_previous_observations(self):
        sys.path.insert(0, str(ROOT / "skills/better-codebase/runtime"))
        self.addCleanup(sys.path.pop, 0)
        import bc_review
        import bc_graph
        (self.repo / "example.rb").write_text("def call; true; end\n")
        args = ("review", "--repo", self.repo, "--graph", "build")
        first = self.cli(*args)
        if not first["graph"]["versions"]["Ruby"]["available"]:
            self.skipTest("Ruby unavailable")
        obs = self.observations(first, graph_id=first["graph"]["graph_id"])
        report = self.cli(*args, "--observations", obs)
        graph = report["graph"]
        self.assertEqual(graph["graph_id"], graph["graph_result_id"])
        with patch("bc_ruby.extract", side_effect=subprocess.TimeoutExpired("fixture", 1)):
            partial = bc_graph.build(self.repo, report["snapshot"], mode="build")
            self.assertEqual(partial["status"], "partial")
            self.assertEqual(graph["graph_input_id"], partial["graph_input_id"])
            self.assertNotEqual(graph["graph_id"], partial["graph_id"])
            result = bc_review.recheck(report, self.repo)
            self.assertTrue(result["requires_reinspection"])
            self.assertEqual(result["graph_freshness"], "unknown")

    def test_inference_cannot_authorize_immediate_change(self):
        path = self.observations(self.review(), recommendation="Implement now")
        obs = json.loads(path.read_bytes())
        obs["findings"][0].update(strength="INFERRED", change_risk="HIGH")
        path.write_text(json.dumps(obs))
        self.assertIn("lower confidence", self.review("--depth", "full", "--observations", path, ok=False))
        obs["findings"][0].update(confidence="MEDIUM")
        path.write_text(json.dumps(obs))
        self.assertIn("Implement now", self.review("--depth", "full", "--observations", path, ok=False))

    def test_report_install_failure_restores_all_output_files(self):
        sys.path.insert(0, str(self.script.parent))
        try:
            import bc
        finally:
            sys.path.pop(0)
        self.cli("review", "--repo", self.repo, "--graph", "build", "--out", self.out)
        prior = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.file.write_text("def changed(): return 3\n")
        replacement = self.cli("review", "--repo", self.repo, "--graph", "build")
        replace = Path.replace

        def interrupt(path, target):
            if path.name == "graph-cache.json" and path.parent.name == ".bc-publish":
                raise OSError("simulated write failure")
            return replace(path, target)

        with patch.object(Path, "replace", interrupt), self.assertRaisesRegex(OSError, "simulated"):
            bc.publish(self.out, replacement, lambda: None)
        self.assertEqual(prior, {p.name: p.read_bytes() for p in self.out.iterdir()})

    def test_failed_review_never_mixes_filtered_reports_and_unfiltered_caches(self):
        (self.repo / "extra.py").write_text("def excluded_symbol(): return 1\n")
        args = ("review", "--repo", self.repo, "--graph", "build", "--out", self.out)
        filtered = ("--exclude", "extra.py")
        for first, second in ((filtered, ()), ((), filtered)):
            result = self.cli(*args, *first)
            prior = {p.name: p.read_bytes() for p in self.out.iterdir()}
            self.assertEqual(b"excluded_symbol" in prior["graph-cache.json"], not first)
            observations = self.work / "stale.json"
            observations.write_text(json.dumps({"snapshot": result["snapshot"]}))
            error = self.cli(*args, *second, "--observations", observations, ok=False)
            self.assertIn("snapshot", error)
            self.assertEqual(prior, {p.name: p.read_bytes() for p in self.out.iterdir()})
        self.cli(*args, *filtered)
        self.assertFalse(any(b"excluded_symbol" in p.read_bytes() for p in self.out.iterdir()))

    def test_graph_off_does_not_leave_a_stale_cache_beside_filtered_reports(self):
        self.cli("review", "--repo", self.repo, "--graph", "build", "--out", self.out)
        prior = {p: p.read_bytes() for p in self.out.iterdir()}
        self.assertIn(b"billing.py", prior[self.out / "graph-cache.json"])
        self.assertIn("fresh --out", self.review("--exclude", "billing.py", "--out", self.out, ok=False))
        self.assertEqual({p: p.read_bytes() for p in self.out.iterdir()}, prior)
        clean = self.work / "filtered"
        self.review("--exclude", "billing.py", "--out", clean)
        self.assertFalse(any(b"raise ValueError(amount)" in p.read_bytes() for p in clean.iterdir()))
        self.assertNotIn("billing.py", json.loads((clean / "report.json").read_bytes())["snapshot"]["files"])
        self.assertFalse((clean / "graph-cache.json").exists())

    def test_graph_modes_preserve_direct_evidence_and_recheck(self):
        index = (self.repo / ".git/index").read_bytes()
        head = self.git("rev-parse", "HEAD")
        snap = self.review("--depth", "full")
        observations = self.observations(snap)
        reports = []
        for mode in ("off", "build"):
            output = self.work / mode
            result = self.cli("review", "--repo", self.repo, "--depth", "full", "--graph", mode,
                              "--out", output, "--observations", observations)
            reports.append(json.loads(Path(result["report"]).read_bytes()))
            self.assertEqual(mode == "build", (output / "graph-cache.json").exists())
            self.assertTrue((output / "report.md").is_file() and (output / "report.html").is_file())
            check = self.cli("recheck", "--repo", self.repo, "--report", output / "report.json")
            self.assertEqual("confirm_mechanism", check["findings"][0]["state"])
        off, built = reports
        for key in ("snapshot", "coverage", "findings", "recommendation", "checks", "rejected"):
            self.assertEqual(off[key], built[key], key)
        self.assertEqual(snap["snapshot"], built["snapshot"])
        self.assertEqual(index, (self.repo / ".git/index").read_bytes())
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertEqual("not_run", off["impact"]["traversal"])
        self.assertFalse(off["graph"]["edges"])
        self.assertEqual(["billing.py"], built["graph"]["coverage"]["extracted_inputs"])
        self.assertTrue(built["graph"]["edges"])

    def test_diff_impact_deleted_mixed_small_and_empty_diff(self):
        self.file.unlink()
        def captured():
            result = self.cli("review", "--repo", self.repo, "--diff", "--graph", "build", "--out", self.out)
            report = json.loads(Path(result["report"]).read_bytes())
            return report["impact"], (self.out / "report.md").read_text(encoding="utf-8")
        deleted, md = captured()
        self.assertEqual([], deleted["nodes"])
        self.assertEqual("partial", deleted["traversal"])
        self.assertIn("No current node for billing.py", md)
        self.assertIn("Affected code may still exist", md)
        (self.repo / "existing.py").write_text("def existing(): pass\n", encoding="utf-8")
        self.git("add", "existing.py")
        self.git("commit", "-qm", "add existing module", "--", "existing.py")
        (self.repo / "existing.py").write_text("def existing(): return 1\n", encoding="utf-8")
        mixed, md = captured()
        self.assertIn("existing.py", {n["path"] for n in mixed["nodes"]})
        self.assertIn("No current node for billing.py", md)
        self.git("restore", "billing.py")
        small, md = captured()
        self.assertFalse(small["truncated"])
        self.assertEqual("exhausted_index", small["traversal"])
        self.assertIn("All reachable nodes in the extracted graph", md)
        self.git("restore", "existing.py")
        empty, md = captured()
        self.assertEqual("no_changes", empty["traversal"])
        self.assertFalse(empty["truncated"])
        self.assertIn("No changed paths", md)

    def test_explicit_python_roots_are_local_and_part_of_cache_identity(self):
        for name in ("one", "two"):
            directory = self.repo / "libs" / name
            directory.mkdir(parents=True)
            (directory / "prices.py").write_text("def total(): return 1\n")
        self.file.write_text("from prices import total\ntotal()\n")

        def graph(*args):
            self.cli("review", "--repo", self.repo, "--out", self.out, *args)
            return json.loads((self.out / "report.json").read_bytes())["graph"]

        root = ("--python-root", "libs/one")
        other = ("--python-root", "libs/two")
        default = graph()
        one = graph(*root)
        self.assertNotEqual(one["graph_id"], default["graph_id"])
        self.assertEqual(graph(*root)["metrics"]["mode"], "cache")
        self.assertEqual(["libs_one_prices_total"], [e["target"] for e in one["edges"] if e["relation"] == "imports"])
        both = graph(*root, *other)
        self.assertEqual(both["status"], "partial")
        self.assertEqual(both["python_roots"], ["libs/one", "libs/two"])
        self.assertEqual(graph(*other, *root)["metrics"]["mode"], "cache")
        self.assertEqual({"libs_one_prices_total", "libs_two_prices_total"},
                         {e["target"] for e in both["edges"] if e["relation"] == "imports"
                          and e["resolution"] == "possible"})
        for bad in ("../elsewhere", str(self.repo), "missing", "billing.py"):
            self.assertIn("--python-root", self.cli("map", "--repo", self.repo, "--python-root", bad, ok=False))

    def test_python_extractor_byte_change_invalidates_cached_graph(self):
        def auto():
            self.cli("review", "--repo", self.repo, "--out", self.out)
            return json.loads((self.out / "report.json").read_bytes())["graph"]
        old = auto()
        self.assertEqual("cache", auto()["metrics"]["mode"])
        with self.script.with_name("bc_graph_python.py").open("a", encoding="utf-8") as copy:
            copy.write("\n# Different installed Python resolver revision.\n")
        rebuilt = auto()
        self.assertEqual("full rebuild", rebuilt["metrics"]["mode"])
        self.assertNotEqual(old["engine_revision"], rebuilt["engine_revision"])

    def test_immutable_commit_and_worktree_overlay_are_distinct(self):
        (self.repo/"local.py").write_text("new=True\n")
        live=self.review("--diff")
        commit=self.review("--diff","--commit","HEAD")
        self.assertEqual({"billing.py","local.py"},set(live["snapshot"]["selected"]))
        self.assertEqual(["billing.py"],commit["snapshot"]["selected"])
        self.assertEqual("commit",commit["snapshot"]["overlay"])
        self.assertEqual("",commit["snapshot"]["base"])
        self.assertNotEqual(live["snapshot"]["files"]["billing.py"],commit["snapshot"]["files"]["billing.py"])
        result=self.review("--diff","--commit","HEAD","--observations",self.observations(commit))
        self.assertIn("return amount",result["findings"][0]["evidence"][0]["snippet"])
        scoped=self.review("--depth","full","--scope","billing.py","--exclude","local.py")
        self.assertEqual(7,len(scoped["routing"]))
        self.assertNotIn("local.py",scoped["snapshot"]["files"])

    def test_git_override_cannot_redirect_repository_or_index(self):
        other=self.work / "other"
        other.mkdir()
        self.git("init","-q",str(other))
        env=dict(os.environ,GIT_DIR=str(other / ".git"),GIT_WORK_TREE=str(other),
                 GIT_INDEX_FILE=str(other/"index"))
        self.assertEqual(self.review()["snapshot"],self.review(env=env)["snapshot"])
        self.assertIn("billing.py",self.review("--commit","HEAD",env=env)["snapshot"]["files"])

    def test_missing_backend_and_out_of_scope_or_unbound_observations(self):
        (self.repo/"client.ts").write_text("export const value = 1;\n")
        result=self.cli("map","--repo",self.repo,env=dict(os.environ,BETTER_CODEBASE_TYPESCRIPT=str(self.work/"absent")))
        self.assertEqual("partial",result["graph"]["status"])
        self.assertIn("billing.py", result["graph"]["coverage"]["extracted_inputs"])
        self.assertIn("client.ts", result["graph"]["coverage"]["unparsed"])
        self.assertIn("billing.py",result["snapshot"]["selected"])
        (self.repo/"other.py").write_text("v=1\n")
        scoped=self.review("--scope","other.py")
        obs=self.observations(scoped)
        self.assertIn("scope",self.review("--scope","other.py","--observations",obs,ok=False))
        source=self.review()
        for changes in [
            {"coverage":{}},
            {"baseline":[{"command":"test","status":"passed","result":"0","snapshot":"a"*64}]},
            {"recommendation":"No change"},
        ]:
            with self.subTest(changes=changes):
                self.review("--observations",self.observations(source,**changes),ok=False)
