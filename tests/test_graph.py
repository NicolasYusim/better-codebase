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
        self.repo = self.area / "source path ✓"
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

    def test_impact_reports_seed_depth_and_edge_limits(self):
        self.write("many.py", "def first(): pass\n" + "".join(f"def f{i}(): pass\n" for i in range(48)))
        self.write("client.py", "from many import first\ndef use(): first()\n")
        self.write("next.py", "from client import use\ndef run(): use()\n")
        data = self.build()
        limited = graph.query(data, "impact", "many.py")
        self.assertEqual(50, limited["seed_count"])
        self.assertTrue(limited["truncated"])
        self.assertIn("seeds", limited["bounds_hit"])
        self.assertEqual(40, len(limited["nodes"]))
        self.assertIn("client.py", {n["path"] for n in limited["nodes"]})
        self.assertEqual(limited["path_coverage"], dict(indexed=1, represented=1, consumers=1))
        self.assertIn("next.py", {n["path"] for n in graph.query(data, "impact", "many.py", limit=100)["nodes"]})
        self.write("last.py", "from next import run\ndef entry(): run()\n")
        deep = graph.query(self.build(), "impact", "many.py", limit=100)
        self.assertIn("depth", deep["bounds_hit"])
        self.assertIn("2 hops", " ".join(deep["limitations"]))
        self.write("many.py", "def first(): pass\n")
        self.write("client.py", "from many import first\ndef use():\n" + "    first()\n" * 40)
        dense = graph.query(self.build(), "impact", "many.py", limit=6)
        self.assertIn("edges", dense["bounds_hit"])
        self.assertEqual(24, len(dense["edges"]))
        self.assertIn("24-edge", " ".join(dense["limitations"]))

    def test_impact_balances_large_files_and_prioritizes_changed_declarations(self):
        source = "".join(f"def f{i}(): return {i}\n" for i in range(60))
        self.write("large.py", source)
        self.write("other.py", source)
        self.write("consumer.py", "from large import f55\nf55()\n")
        self.git("add", ".")
        self.git("commit", "-qm", "many functions")
        for name in ("large.py", "other.py"):
            self.write(name, source.replace("return 55", "return 155"))
        data = graph.build(self.repo, snapshot(self.repo, diff=True))
        result = graph.query(data, "impact", limit=6)
        self.assertEqual(result["path_coverage"], dict(indexed=2, represented=2, consumers=1))
        self.assertTrue({"large_f55", "other_f55"} <= {n["id"] for n in result["nodes"]})
        self.assertIn("seeds", result["bounds_hit"])

    def test_single_declaration_is_in_pre_limit_inventory(self):
        self.write("pkg/value.py", "def value():\n    return 3\n")
        result = graph.query(self.build(), "impact", limit=1)
        self.assertEqual(result["indexed_candidates"]["changed_symbols"], 1)
        self.assertEqual(result["nodes"][0]["id"], "pkg_value_value")
        self.assertGreater(result["indexed_candidates"]["direct_consumer_paths"], 0)
        self.assertEqual(result["path_coverage"]["consumers"], 0)

    def test_large_impact_reserves_distinct_consumer_paths(self):
        source = "def total(): return 1\n" + "".join(f"def f{i}(): pass\n" for i in range(40))
        for i in range(41):
            self.write(f"m{i}.py", source)
            self.write(f"c{i}.py", f"from m{i} import total\ndef use(): total()\n")
        self.git("add", ".")
        self.git("commit", "-qm", "many files")
        for i in range(41):
            self.write(f"m{i}.py", source.replace("return 1", "return 2"))
        data = graph.build(self.repo, snapshot(self.repo, diff=True))
        for count, shown in ((16, 16), (41, 20)):
            result = graph.query(data, "impact", [f"m{i}.py" for i in range(count)])
            self.assertEqual(result["indexed_candidates"], dict(changed_symbols=count, direct_consumer_paths=count))
            self.assertEqual(result["path_coverage"], dict(indexed=count, represented=shown, consumers=shown))
            self.assertEqual(len(result["nodes"]), 40)
            self.assertIn("seeds", result["bounds_hit"])
            self.assertEqual(sum(n["id"].endswith("_total") for n in result["nodes"]), shown)
        self.assertEqual(graph.query(data, "impact", limit=500)["path_coverage"]["consumers"], 41)

    def test_budget_includes_real_helper_api_consumer_chains(self):
        for i in range(41):
            self.write(f"m{i}.py", "def adjust(): return 1\ndef total(): return adjust()\n")
            self.write(f"c{i}.py", f"from m{i} import total\ndef use(): return total()\n")
        self.git("add", ".")
        self.git("commit", "-qm", "indirect consumers")
        for i in range(41):
            self.write(f"m{i}.py", "def adjust(): return 2\ndef total(): return adjust()\n")
        data = graph.build(self.repo, snapshot(self.repo, diff=True))
        for limit in (1, 2, 3, 40, 80, 500):
            result = graph.query(data, "impact", limit=limit)
            self.assertLessEqual(len(result["nodes"]), limit)
            self.assertEqual(result["indexed_candidates"]["direct_consumer_paths"], 41)
            calls = {(e["source"], e["target"]) for e in result["edges"] if e["relation"] == "calls"}
            complete = sum((f"c{i}_use", f"m{i}_total") in calls and
                           (f"m{i}_total", f"m{i}_adjust") in calls for i in range(41))
            self.assertEqual(complete, min(41, limit // 3))
            self.assertEqual(result["direct_consumers_shown"], complete)

    def test_dotted_namespace_import_preserves_both_call_targets(self):
        self.write("apps/cli.py", "import unitcost.ops\nprint(unitcost.ops.total())\n")
        self.write("apps/unitcost/ops.py", "def total(): return 11\n")
        self.write("unitcost/ops.py", "def total(): return 88\n")
        data = self.build()
        edges = [e for e in data["edges"] if e["source"] == "apps_cli" and e["relation"] == "calls"
                 and e["target"].endswith("_total")]
        self.assertEqual({e["target"] for e in edges}, {"unitcost_ops_total", "apps_unitcost_ops_total"})
        self.assertEqual({e["resolution"] for e in edges}, {"possible"})

    def test_entry_point_imports_preserve_both_possible_dependencies(self):
        self.write("apps/cli.py", "from pricing import total\nprint(total())\n")
        self.write("apps/pricing.py", "def total(): return 11\n")
        self.write("pricing.py", "def total(): return 88\n")
        for args, expected in ((["apps/cli.py"], b"11"), (["-m", "apps.cli"], b"88")):
            self.assertEqual(subprocess.check_output([sys.executable, "-E", "-B", *args],
                                                     cwd=self.repo).strip(), expected)
        data = self.build()
        self.assertEqual(data["status"], "partial")
        self.assertIn("entry point", " ".join(data["limitations"]))
        for relation in ("imports", "calls"):
            edges = [e for e in data["edges"] if e["source"] == "apps_cli"
                     and e["relation"] == relation and not e["target"].endswith(":calls:print")]
            self.assertEqual({e["target"] for e in edges}, {"pricing_total", "apps_pricing_total"})
            self.assertEqual({e["resolution"] for e in edges}, {"possible"})
        self.assertGreater(graph.query(data, "impact", "apps/pricing.py")["direct_consumers_shown"], 0)

    def test_impact_retains_touched_symbol_and_later_consumer_before_duplicate_calls(self):
        body = "def unused(): return 1\n" + "".join(f"def f{i}(): pass\n" for i in range(50))
        self.write("many.py", body)
        self.write("a.py", "from many import f0\ndef run():\n" + "    f0()\n"*80)
        self.write("z.py", "from many import f0\ndef run(): f0()\n")
        self.git("add", ".")
        self.git("commit", "-qm", "calls")
        self.write("many.py", body.replace("return 1", "return 2"))
        result = graph.query(graph.build(self.repo, snapshot(self.repo, diff=True)), "impact", limit=6)
        self.assertIn("many_unused", {n["id"] for n in result["nodes"]})
        self.assertEqual(result["path_coverage"]["consumers"], 2)
        self.assertIn("edges", result["bounds_hit"])
        self.assertEqual(len(result["edges"]), 24)

    def test_incomplete_cache_rebuilds_instead_of_losing_consumers(self):
        first = self.build()
        cache = self.output / "graph-cache.json"
        data = json.loads(cache.read_bytes())
        data["edges"] = []
        cache.write_text(json.dumps(data))
        rebuilt = self.build()
        self.assertEqual(rebuilt["metrics"]["mode"], "full rebuild")
        self.assertEqual(first["edges"], rebuilt["edges"])
        self.assertEqual(self.build()["metrics"]["mode"], "cache")

    def test_package_attribute_can_shadow_an_unloaded_module(self):
        self.write("plans/__init__.py", "from .fees import price\n")
        self.write("plans/price.py", "def helper(): return 22\n")
        self.write("plans/fees.py", "def price(): return 12\n")
        self.write("customer.py", "import plans\nplans.price()\n")
        edges = [e for e in self.build()["edges"] if e["source"] == "customer" and e["relation"] == "calls"]
        self.assertEqual([e["target"] for e in edges], ["plans_fees_price"])

    def test_named_import_and_explicit_module_path(self):
        self.write("pkg/service.py", "def operation(): pass\n")
        self.write("pkg/impl.py", "def service(): pass\n")
        self.write("app.py", "from pkg import service as perform\nperform()\n")
        self.write("pkg/relative.py", "from . import service\nservice()\n")
        for init, target in [
            ("__all__ = []\ndef service(): pass\n", "pkg_init_service"),
            ("from .impl import service\n", "pkg_impl_service"),
        ]:
            with self.subTest(init=init):
                self.write("pkg/__init__.py", init)
                data = self.build()
                for source in ("app", "pkg_relative"):
                    edges = [e for e in data["edges"] if e["source"] == source]
                    self.assertEqual([(target, "resolved")],
                                     [(e["target"], e["resolution"]) for e in edges if e["relation"] == "imports"])
                    self.assertEqual([(target, "possible")],
                                     [(e["target"], e["resolution"]) for e in edges if e["relation"] == "calls"])
        self.write("explicit.py", "import pkg.service\nfrom pkg.service import operation\n"
                   "pkg.service.operation()\noperation()\n")
        data = self.build()
        explicit = [e for e in data["edges"] if e["source"] == "explicit"]
        self.assertEqual({"pkg_service", "pkg_service_operation"}, {e["target"] for e in explicit
                                                                    if e["relation"] == "imports"})
        self.assertEqual(["pkg_service_operation"] * 2, [e["target"] for e in explicit if e["relation"] == "calls"])
        self.assertEqual(["unresolved"], [e["resolution"] for e in data["edges"]
                                          if e["source"] == "app" and e["relation"] == "imports"])
        self.write("app.py", "from pkg import service\nservice.operation()\n")
        for namespace in (False, True):
            if namespace:
                (self.repo / "pkg/__init__.py").unlink()
            else:
                self.write("pkg/__init__.py", "")
            edges = [e for e in self.build()["edges"] if e["source"] == "app"]
            self.assertEqual(["pkg_service"], [e["target"] for e in edges if e["relation"] == "imports"])
            self.assertEqual(["pkg_service_operation"], [e["target"] for e in edges if e["relation"] == "calls"])

    def test_unknown_package_bindings_and_cycles_remain_unresolved(self):
        self.write("pkg/service.py", "def unrelated(): pass\n")
        self.write("pkg/cycle.py", "from pkg import service\n")
        self.write("app.py", "from pkg import service\nservice()\n")
        for init in ("service = factory()\n", "if enabled:\n    def service(): pass\n",
                     "def service(): pass\ndef service(): pass\n", "from .cycle import service\n"):
            with self.subTest(init=init):
                self.write("pkg/__init__.py", init)
                data = self.build()
                imports = [e for e in data["edges"] if e["source"] == "app" and e["relation"] == "imports"]
                self.assertEqual(["unresolved"], [e["resolution"] for e in imports])
                self.assertIn("Named import pkg.service", " ".join(data["limitations"]))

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
