import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RUNTIME = Path(__file__).resolve().parents[1] / "skills/better-codebase/runtime"
sys.path.insert(0, str(RUNTIME))
import bc_graph as graph
from bc_core import snapshot


class StructuralGraph(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.area = Path(self.tmp.name).resolve()
        self.repo = self.area / "source путь"
        self.output = self.area / "graph output"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "initial")
        self.write("pkg/value.py", "def value():\n    return 1\n")
        self.write("other.py", "def value():\n    return 2\n")
        self.write("pkg/__init__.py", "from .value import value as read\n")
        self.write("src/app.py", "from pkg import read as aliased\nimport pkg.value as impl\n"
                   "def call():\n    return aliased() + aliased()\n"
                   "def scoped(aliased):\n    return aliased()\n"
                   "def indirect(obj):\n    return obj.unknown()\n"
                   "def attr():\n    return impl.value()\n")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def write(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), "-c", "core.hooksPath=" + os.devnull,
                                        "-c", "core.autocrlf=false", "-c", "commit.gpgSign=false",
                                        "-c", "user.name=fixture", "-c", "user.email=fixture@invalid", *args])

    def build(self, mode="auto"):
        return graph.build(self.repo, snapshot(self.repo, scope=["pkg/value.py"]), self.output, mode=mode)

    def test_callsites_direction_and_parallel_relations(self):
        original = self.git("status", "--porcelain=v2")
        data = self.build()
        self.assertEqual("ready", data["status"], data["limitations"])
        outgoing = graph.query(data, "dependencies", "src_app_call")
        calls = [e for e in outgoing["edges"] if e["relation"] == "calls"]
        self.assertEqual(["pkg_value_value"] * 2, [e["target"] for e in calls])
        self.assertEqual(2, len({e["evidence"]["column"] for e in calls}))
        for edge in calls:
            self.assertEqual("static_resolution", edge["origin"])
            self.assertEqual("possible", edge["resolution"])
            self.assertEqual("    return aliased() + aliased()", edge["evidence"]["snippet"])
        related = graph.query(data, "references", "pkg_value_value")
        self.assertEqual({"imports", "re_exports"},
                         {e["relation"] for e in related["edges"] if e["source"] == "pkg_init"})
        callers = graph.query(data, "callers", "pkg_value_value")
        self.assertEqual({"src_app_call", "src_app_attr"}, {e["source"] for e in callers["edges"]})
        self.assertFalse(graph.query(data, "callers", "src_app_call")["edges"])
        self.assertEqual("unresolved", graph.query(data, "dependencies", "src_app_scoped")["edges"][0]["resolution"])
        self.assertEqual("unresolved", graph.query(data, "dependencies", "src_app_indirect")["edges"][0]["resolution"])
        self.assertEqual(["src_app_call", "pkg_value_value"],
                         [n["id"] for n in graph.query(data, "path", "src_app_call", "pkg_value_value")["nodes"]])
        self.assertFalse(graph.query(data, "path", "pkg_value_value", "src_app_call")["edges"])
        self.assertTrue(graph.query(data, "dependencies", "src_app_call", limit=1)["truncated"])
        self.assertEqual({"pkg/value.py", "src/app.py", "pkg/__init__.py"},
                         {n["path"] for n in graph.query(data, "impact", ["pkg/value.py"])["nodes"]})
        self.assertTrue(graph.query(data, "dependencies", "value()")["limitations"][-1].startswith("Ambiguous"))
        self.assertEqual(original, self.git("status", "--porcelain=v2"))

    def test_external_inputs_never_execute_and_python_survives_missing_optional_parser(self):
        self.write("pkg/__init__.py", "open('danger-marker', 'w').write('ran')\n")
        self.write("script.ts", "export const answer = 1;\n")
        self.write("image.xyz", "data")
        with patch.dict(os.environ, BETTER_CODEBASE_TYPESCRIPT=str(self.area / "absent")):
            data = self.build()
        self.assertEqual("partial", data["status"])
        self.assertIn("pkg/__init__.py", data["coverage"]["extracted_inputs"])
        self.assertIn("script.ts", data["coverage"]["unparsed"])
        self.assertIn("image.xyz", data["coverage"]["inventory_only"])
        self.assertFalse((self.repo / "danger-marker").exists())

    def test_explicit_build_off_timeout_and_malformed_rows(self):
        snap = snapshot(self.repo)
        with patch.object(graph, "python_extract", side_effect=subprocess.TimeoutExpired("Python AST", 1)):
            data = graph.build(self.repo, snap)
            self.assertEqual("unavailable", data["status"])
            self.assertIn("timed out", " ".join(data["limitations"]))
            self.assertEqual("disabled", graph.build(self.repo, snap, mode="off")["status"])
        with patch.object(graph, "python_extract", return_value={"inputs": list(snap["files"]), "nodes": [],
                                                               "edges": {}, "diagnostics": []}):
            self.assertIn("edges array", " ".join(graph.build(self.repo, snap)["limitations"]))
        empty = dict(snap, files={})
        self.assertEqual("disabled", graph.build(self.repo, empty)["status"])
        self.assertEqual("partial", graph.build(self.repo, empty, mode="build")["status"])

    def test_refresh_invalidates_callers_index_edits_deleted_renamed_config_worktree(self):
        first = self.build()
        self.assertEqual("cache", self.build()["metrics"]["mode"])
        # A foreign producer cannot reuse our cache even with copied IDs.
        cache = self.output / "graph-cache.json"
        forged = json.loads(cache.read_text(encoding="utf-8"))
        forged["producer"] = "foreign backend"
        cache.write_text(json.dumps(forged), encoding="utf-8")
        self.assertEqual("full rebuild", self.build()["metrics"]["mode"])
        self.write("pkg/value.py", "def renamed():\n    return 3\n")
        dirty = self.build()
        self.assertNotEqual(first["graph_id"], dirty["graph_id"])
        self.assertFalse(any(e["target"] == "pkg_value_value" for e in dirty["edges"]))
        self.assertEqual("unresolved", graph.query(dirty, "dependencies", "src_app_call")["edges"][0]["resolution"])
        self.git("add", "pkg/value.py")
        staged = self.build()
        self.assertNotEqual(dirty["graph_id"], staged["graph_id"])
        self.write("pkg/value.py", "def value():\n    return 4\n")
        self.assertNotEqual(staged["graph_id"], self.build()["graph_id"])
        self.write("new.py", "def new_symbol():\n    pass\n")
        self.assertTrue(any(n["path"] == "new.py" for n in self.build()["nodes"]))
        (self.repo / "other.py").rename(self.repo / "moved.py")
        (self.repo / "new.py").unlink()
        moved = self.build()
        paths = {n["path"] for n in moved["nodes"]}
        self.assertIn("moved.py", paths)
        self.assertTrue(paths.isdisjoint({"new.py", "other.py"}))
        self.write("pyproject.toml", "[project]\nname = 'changed'\n")
        configured = self.build()
        self.assertNotEqual(configured["graph_id"], moved["graph_id"])
        self.git("switch", "-qc", "comparison")
        branch = self.build()
        self.assertNotEqual(configured["graph_id"], branch["graph_id"])
        sibling = self.area / "sibling"
        self.git("worktree", "add", "-q", "--detach", str(sibling), "HEAD")
        data = graph.build(sibling, snapshot(sibling, scope=["pkg/value.py"]), self.output)
        self.assertNotEqual(data["graph_id"], first["graph_id"])
        self.assertEqual("full rebuild", data["metrics"]["mode"])

    def test_parse_failure_recovery_and_source_changed_between_snapshot_and_copy(self):
        self.write("broken.py", "def (:\n")
        data = self.build()
        self.assertEqual("partial", data["status"])
        self.assertIn("broken.py", data["coverage"]["unparsed"])
        self.assertIn("Python parse failure in broken.py", " ".join(data["limitations"]))
        old = snapshot(self.repo)
        self.write("broken.py", "def fixed():\n    return 1\n")
        failed = graph.build(self.repo, old, self.output, mode="refresh")
        self.assertEqual("unavailable", failed["status"])
        self.assertFalse(failed["nodes"])
        self.assertIn("source changed", failed["limitations"][-1])
        self.assertEqual("ready", self.build()["status"])


if __name__ == "__main__":
    unittest.main()
