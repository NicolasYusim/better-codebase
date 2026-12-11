"""Actual compiler-backed JavaScript/TypeScript extraction, plus optional-tool fallback."""
import os
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

RUNTIME = Path(__file__).resolve().parents[1] / "skills" / "better-codebase" / "runtime"
sys.path.insert(0, str(RUNTIME))
import bc_graph_js as js


class JSToolTest(unittest.TestCase):
    def test_no_installed_compiler_is_an_explicit_limitation(self):
        with patch.dict(os.environ, {"BETTER_CODEBASE_TYPESCRIPT": ""}):
            result = js.extract(RUNTIME, ["entry.js"], 1)
        self.assertFalse(result["nodes"])
        self.assertTrue(result["diagnostics"])

    def test_wrong_compiler_cannot_be_loaded(self):
        with tempfile.TemporaryDirectory() as temp:
            compiler = Path(temp).resolve() / "typescript.js"
            compiler.write_text("throw Error('unexpected execution')")
            with patch.dict(os.environ, {"BETTER_CODEBASE_TYPESCRIPT": str(compiler)}):
                self.assertIn("incompatible", js.runtime_versions()["reason"])


class JSGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        info = js.runtime_versions()
        if not info["available"]:
            if os.environ.get("BETTER_CODEBASE_REQUIRE_TYPESCRIPT") == "1":
                raise AssertionError(info["reason"])
            raise unittest.SkipTest(info["reason"])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / "project ✓ with spaces"
        self.root.mkdir()

    def put(self, name, code):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(code, encoding="utf-8", newline="\n")

    def extract(self, timeout=10):
        names = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]
        raw = js.extract(self.root, names, timeout)
        self.nodes = {n["id"]: n for n in raw["nodes"]}
        self.rows = [(self.nodes[e["source"]], e, self.nodes[e["target"]]) for e in raw["edges"]]
        return raw

    def test_discover_verified_compiler_via_external_tsc_without_executing_it(self):
        _, compiler = js._tools()
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            lib = parent / "lib" / "typescript.js"
            lib.parent.mkdir()
            shutil.copyfile(compiler, lib)
            launcher = parent / "bin" / ("tsc.cmd" if os.name == "nt" else "tsc")
            launcher.parent.mkdir()
            launcher.write_bytes(b"never executed")
            launcher.chmod(0o755)
            env = dict(os.environ, PATH=str(launcher.parent) + os.pathsep + os.environ["PATH"])
            env.pop("BETTER_CODEBASE_TYPESCRIPT", None)
            with patch.dict(os.environ, env, clear=True):
                self.assertTrue(js.runtime_versions(source_root=self.root)["available"])
                self.assertFalse(js.runtime_versions(source_root=parent)["available"])

    def test_alias_reexport_lexical_scope_and_resolver_changes(self):
        self.put("tsconfig.base.json", '{"compilerOptions":{"baseUrl":".","paths":{"@pkg/*":["one/*"]}}}')
        self.put("tsconfig.json", '{"extends":"./tsconfig.base.json"}')
        self.put("one/barrel.ts", 'export { perform as run } from "./lib";\n')
        self.put("one/lib.ts", "export function perform() { return 1; }\n")
        self.put("two/barrel.ts", 'export { perform as run } from "./lib";\n')
        self.put("two/lib.ts", "export function perform() { return 2; }\n")
        self.put("main.ts", 'import { run as act } from "@pkg/barrel";\n'
                            'export function work() { const value = act(); return value; }\n'
                            'export function local(act: () => number) { return act(); }\n'
                            'export function nested() { const act = () => 7; return act(); }\n'
                            'export function reassigned() { let cb = () => 1; cb = () => 2; return cb(); }\n')
        for package in ("one", "two"):
            self.put("tsconfig.base.json", '{"compilerOptions":{"baseUrl":".","paths":{"@pkg/*":["'+package+'/*"]}}}')
            raw = self.extract()
            self.assertEqual(raw["diagnostics"], [])
            self.assertTrue(any(s["label"] == "work" and e["relation"] == "calls" and t["path"] == package+"/lib.ts"
                                and t["label"] == "perform" and e["evidence"]["line"] == 2
                                for s, e, t in self.rows))
            self.assertTrue(any(s["label"] == "local" and e["relation"] == "calls"
                                and t["kind"] == "unresolved" for s, e, t in self.rows))
            self.assertTrue(any(s["label"] == "nested" and e["relation"] == "calls"
                                and t["path"] == "main.ts" and t["label"] == "act" for s, e, t in self.rows))
            self.assertTrue(any(s["label"] == "reassigned" and t["label"] == "cb" and e["relation"] == "calls"
                                and e["resolution"] == "possible" for s, e, t in self.rows))
            self.assertTrue(any(e["relation"] == "re_exports" and t["label"] == "perform" for _, e, t in self.rows))
            self.assertTrue(any(e["relation"] == "imports" and t["path"] == package+"/barrel.ts"
                                for _, e, t in self.rows))

    def test_javascript_commonjs_external_dynamic_and_never_execute_project(self):
        self.put("lib.cjs", "exports.greet = function greet() { return 'hi' };\n")
        self.put("main.cjs", 'const { greet } = require("./lib.cjs");\n'
                             'require("node:fs").writeFileSync("should-never-be-created", "x");\n'
                             'function execute() { return greet(); }\n'
                             'function local(require) { return require("./lib.cjs"); }\n'
                             'function dynamic(name) { return import(name); }\n')
        raw = self.extract()
        self.assertEqual(raw["diagnostics"], [])
        self.assertEqual(set(raw["inputs"]), {"lib.cjs", "main.cjs"})
        self.assertFalse((self.root / "should-never-be-created").exists())
        self.assertTrue(any(e["relation"] == "imports" and t["path"] == "lib.cjs" for _, e, t in self.rows))
        self.assertTrue(any(e["relation"] == "imports" and t["label"] == "node:fs"
                            and e["resolution"] == "unresolved" for _, e, t in self.rows))
        self.assertTrue(any(s["label"] == "execute" and e["relation"] == "calls"
                            and t["path"] == "lib.cjs" and t["label"] == "greet" for s, e, t in self.rows))
        self.assertFalse(any(s["label"] == "local" and e["relation"] == "imports" for s, e, _ in self.rows))
        self.assertTrue(any(s["label"] == "dynamic" and e["resolution"] == "unresolved" for s, e, _ in self.rows))

    def test_syntax_failure_preserves_valid_files_and_timeout_is_explicit(self):
        self.put("ok.ts", "export function ok() { return 1; }\n")
        self.put("bad.ts", "export function invalid( {\n")
        result = self.extract()
        self.assertEqual(result["inputs"], ["ok.ts"])
        self.assertTrue(any(row.startswith("bad.ts:") for row in result["diagnostics"]))
        self.assertFalse(any(n["label"] == "invalid" for n in result["nodes"]))
        self.assertTrue(self.extract(timeout=0.00001)["diagnostics"])


if __name__ == "__main__":
    unittest.main()
