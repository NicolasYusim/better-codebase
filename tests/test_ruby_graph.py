import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

RUNTIME = Path(__file__).resolve().parents[1] / "skills/better-codebase/runtime"
sys.path.insert(0, str(RUNTIME))
import bc_ruby
import bc_graph
from bc_core import snapshot


class RubyTooling(unittest.TestCase):
    def test_missing_ruby_is_explicit(self):
        with patch.object(bc_ruby.shutil, "which", return_value=None):
            self.assertEqual(bc_ruby.runtime_versions()["available"], False)
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "Ruby interpreter unavailable"):
                    bc_ruby.extract(tmp, [], 5)


    def test_repository_program_on_path_is_not_used_for_probe_or_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bindir = root / "bin"
            bindir.mkdir()
            candidate = bindir / ("ruby.exe" if os.name == "nt" else "ruby")
            candidate.write_text("This fixture program is not a Ruby interpreter.")
            candidate.chmod(0o755)
            with patch.dict(os.environ, PATH=str(bindir)), patch.object(bc_ruby.subprocess, "run") as run:
                self.assertFalse(bc_ruby.runtime_versions(source_root=root)["available"])
                with self.assertRaisesRegex(ValueError, "interpreter unavailable"):
                    bc_ruby.extract(root, [], 5, source_root=root)
                run.assert_not_called()


class RubyGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        versions = bc_ruby.runtime_versions()
        if not versions["available"]:
            if os.environ.get("BETTER_CODEBASE_REQUIRE_RUBY") == "1":
                raise RuntimeError(str(versions))
            raise unittest.SkipTest(versions.get("reason", "Ruby Ripper unavailable"))

    def test_real_ripper_import_calls_alias_and_unresolved_receiver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root path ✓"
            root.mkdir()
            (root / "billing.rb").write_text(
                'raise "must never run fixture"\nmodule Billing\n'
                '  def self.total(q)\n    q * 2\n  end\nend\n', encoding="utf8")
            (root / "other.rb").write_text('module Other\n  def self.total(q); q; end\nend\n', encoding="utf8")
            (root / "app.rb").write_text(
                "require_relative('billing')\nrequire 'vendor'\nclass App\n"
                "  def quote(q)\n    Billing.total(q)\n  end\n"
                "  alias amount quote\n  def dynamic(billing, q); billing.total(q); end\nend\n", encoding="utf8")
            # If Ruby loaded startup flags or target code this invocation would fail.
            with patch.dict(os.environ, RUBYOPT="-rfile-that-does-not-exist"):
                graph = bc_ruby.extract(root, ["app.rb", "billing.rb", "other.rb"], 8)
            self.assertEqual(graph["diagnostics"], [])
            self.assertEqual(set(graph["inputs"]), {"app.rb", "billing.rb", "other.rb"})
            nodes = {n["id"]: n for n in graph["nodes"]}
            def edges(relation):
                return [(nodes[e["source"]]["label"], nodes[e["target"]]["label"], e)
                        for e in graph["edges"] if e["relation"] == relation]
            self.assertEqual([(s, t, e["resolution"]) for s, t, e in edges("imports")],
                             [("app.rb", "billing.rb", "resolved"), ("app.rb", "vendor", "unresolved")])
            self.assertEqual([(s, t) for s, t, _ in edges("aliases")], [("App#amount", "App#quote")])
            calls = [(s, t, e["resolution"], e["evidence"]["line"]) for s, t, e in edges("calls")]
            self.assertIn(("App#quote", "Billing.total", "possible", 5), calls)
            self.assertIn(("App#dynamic", "total", "unresolved", 8), calls)
            self.assertFalse(any(t == "Other.total" for _, t, _, _ in calls))

    def test_pipeline_binds_ruby_evidence_and_traces_reverse_impact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "pricing.rb").write_text("module Pricing\n  def self.total(q); q * 2; end\nend\n", encoding="utf8")
            (root / "checkout.rb").write_text("require_relative 'pricing'\nclass Checkout\n"
                                             "  def charge(q); Pricing.total(q); end\nend\n", encoding="utf8")
            snap = snapshot(root, scope=["pricing.rb"], diff=True)
            graph = bc_graph.build(root, snap, mode="build", timeout=10)
            self.assertEqual(graph["status"], "ready", graph["limitations"])
            self.assertEqual(graph["versions"]["Ruby"]["ripper"], bc_ruby.runtime_versions()["ripper"])
            hit = bc_graph.query(graph, "impact", "pricing.rb")
            self.assertIn("checkout.rb", {n["path"] for n in hit["nodes"]})
            call = next(e for e in hit["edges"] if e["relation"] == "calls")
            self.assertEqual(call["evidence"]["fingerprint"], snap["files"]["checkout.rb"])
            self.assertEqual(call["snapshot"], snap["id"])
            self.assertIn("Pricing.total", call["evidence"]["snippet"])
            self.assertEqual(call["producer"], "Better Codebase Ruby")

    def test_parse_failures_do_not_hide_usable_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.rb").write_text("def invalid(\n", encoding="utf8")
            (root / "bytes.rb").write_bytes(b"\xff")
            (root / "good.rb").write_text("def ok; end\n", encoding="utf8")
            graph = bc_ruby.extract(root, ["bad.rb", "bytes.rb", "good.rb"], 8)
            self.assertEqual(graph["inputs"], ["good.rb"])
            self.assertTrue(any("bad.rb:1" in d for d in graph["diagnostics"]))
            self.assertTrue(any("bytes.rb" in d for d in graph["diagnostics"]))
            self.assertTrue(any(n["label"] == "Object#ok" for n in graph["nodes"]))
