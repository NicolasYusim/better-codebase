import copy
import json
import shutil
import tempfile
import unittest
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import patch

from scripts import check_repo as v
from scripts.build_plugin import build


class PackageTests(unittest.TestCase):
    def test_codex_listing_and_distribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plugin.zip"
            build(path)
            with ZipFile(path) as package:
                self.assertIsNone(package.testzip())
                names = package.namelist()
                self.assertEqual(len([name for name in names if name.endswith("/SKILL.md")]), 8)
                self.assertIn("skills/better-codebase/runtime/bc.py", names)
                self.assertIn("LICENSE", names)
                self.assertTrue(all(n in (".codex-plugin/plugin.json", "LICENSE") or
                                    n.startswith(("skills/", "assets/brand/")) for n in names))
                listing = json.loads(package.read(".codex-plugin/plugin.json"))["interface"]
                for key in ("composerIcon", "composerIconDark", "logo", "logoDark"):
                    self.assertIn(listing[key][2:], names)
            for key, value in (("shortDescription", "x"*31), ("composerIcon", "./assets/brand/missing.svg"),
                               ("logo", "./assets/brand/../logo.svg"), ("defaultPrompt", ["a", "a"])):
                errors = []
                v.validate_listing({**listing, key:value}, errors)
                self.assertTrue(errors, key)


class AgentMetadataTests(unittest.TestCase):
    valid = """
interface:
  display_name: Better Codebase
  short_description: 'Review a project'
  default_prompt: >-
    Use $better-codebase for review.
policy: {allow_implicit_invocation: false}
"""

    def test_valid_yaml_and_json_equivalent(self):
        v.validate_agent("better-codebase", self.valid)
        v.validate_agent("better-codebase", json.dumps(v.yaml_object(self.valid)))

    def test_wrong_section_comments_and_non_boolean_policy_fail(self):
        for value in ("# allow_implicit_invocation: false", "policy: {allow_implicit_invocation: 'false'}",
                      "policy: false", "elsewhere: {allow_implicit_invocation: false}"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_agent("better-codebase", self.valid.split("policy:")[0] + value)
        for value in ("[]", "interface: []", self.valid.replace("default_prompt:", "description:"),
                      self.valid.replace("$better-codebase", "$better-codebase-other"),
                      self.valid.replace("display_name: Better Codebase", "display_name: [text]")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_agent("better-codebase", value)

    def test_duplicate_yaml_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            v.validate_agent("better-codebase", self.valid + "policy: {allow_implicit_invocation: false}\n")


class RepositoryDocsTests(unittest.TestCase):
    def test_claude_imports_contributor_rules_outside_the_plugin_root(self):
        with tempfile.TemporaryDirectory() as name, patch.object(v, "ROOT", Path(name)):
            instructions = v.ROOT / ".claude" / "CLAUDE.md"
            instructions.parent.mkdir()
            (v.ROOT / "AGENTS.md").write_text("Shared rules\n", encoding="utf-8")

            def claude_errors():
                errors = []
                v.validate_repository_docs(errors)
                return [error for error in errors if "CLAUDE.md" in error]

            self.assertTrue(claude_errors())
            for invalid in ("@AGENTS.md", "[Read the rules](../AGENTS.md)", "`@../AGENTS.md`"):
                with self.subTest(invalid=invalid):
                    instructions.write_text(invalid, encoding="utf-8")
                    self.assertTrue(claude_errors())
            instructions.write_text("@../AGENTS.md\n", encoding="utf-8")
            self.assertEqual(claude_errors(), [])
            (v.ROOT / "CLAUDE.md").touch()
            self.assertTrue(claude_errors())

    def test_links_in_private_run_captures_are_outside_repository_docs(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            for directory in (root / ".local-evals" / "capture", root / "evals" / "results"):
                directory.mkdir(parents=True)
                (directory / "report.md").write_text("[Source](missing.md)", encoding="utf-8")
            with patch.object(v, "ROOT", root):
                errors = []
                v.validate_repository_docs(errors)
            broken = [error for error in errors if "broken relative link" in error]
            self.assertEqual(broken, ["evals/results/report.md: broken relative link: missing.md"])


class SkillLicenseTests(unittest.TestCase):
    def test_each_standalone_skill_ships_the_full_notice(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            license_path = root / "LICENSE"
            shutil.copyfile(v.ROOT / "LICENSE", license_path)
            for skill in v.SKILLS:
                folder = root / "skills" / skill
                folder.mkdir(parents=True)
                shutil.copyfile(license_path, folder / "LICENSE")
            missing = root / "skills/better-testing/LICENSE"
            shortened = root / "skills/better-simplicity/LICENSE"
            missing.unlink()
            shortened.write_text("MIT License\n", encoding="utf-8")
            expected = {missing.relative_to(root).as_posix(), shortened.relative_to(root).as_posix()}
            link = root / "skills/better-performance/LICENSE"
            link.unlink()
            try:
                link.symlink_to(license_path)
                expected.add(link.relative_to(root).as_posix())
            except OSError:  # Some Windows accounts cannot create symlinks.
                shutil.copyfile(license_path, link)
            with patch.object(v, "ROOT", root):
                errors = []
                v.validate_repository_docs(errors)
            self.assertEqual({e.split(":")[0] for e in errors if e.startswith("skills/")}, expected)


class ManifestTests(unittest.TestCase):
    def test_missing_types_and_historical_version_fail(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for directory in (".agents", ".claude-plugin", ".codex-plugin"):
                shutil.copytree(v.ROOT / directory, root / directory)
            shutil.copyfile(v.ROOT / "plugin.json", root / "plugin.json")
            version = json.loads((root / ".claude-plugin/plugin.json").read_text())["version"]
            (root / "CHANGELOG.md").write_text(f"## [9.9.9]\n\n## [{version}]\n")
            path = root / ".codex-plugin/plugin.json"
            codex = json.loads(path.read_text())
            codex["interface"]["defaultPrompt"] = "quoted instead of a list"
            path.write_text(json.dumps(codex))
            path = root / ".agents/plugins/marketplace.json"
            market = json.loads(path.read_text())
            market["plugins"][0]["policy"]["installation"] = []
            path.write_text(json.dumps(market))
            path = root / "plugin.json"
            shared = json.loads(path.read_text())
            shared["$schema"] = "other-format"
            shared["version"] = "0.0.1"
            path.write_text(json.dumps(shared))
            with patch.object(v, "ROOT", root):
                errors = []
                v.validate_manifests(errors)
            self.assertTrue(any("latest release" in msg for msg in errors))
            self.assertTrue(any("defaultPrompt" in msg for msg in errors))
            self.assertTrue(any("incomplete policy" in msg for msg in errors))
            self.assertIn("Vibe/Antigravity manifest: expected Agent Plugins 1.0 schema", errors)
            self.assertTrue(any("versions differ" in msg and "0.0.1" in msg for msg in errors))


class OracleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        original = v.ROOT / "evals/cases/testing/session-expiry"
        self.repo = self.tmp / "repo"
        shutil.copytree(original / "repo", self.repo)
        self.original = json.loads((original / "oracle.json").read_bytes())

    def errors(self, oracle):
        return list(v.oracle_errors(oracle, self.repo, "session-expiry"))

    def test_correct_oracle_passes_wrong_types_and_duplicate_ids_fail(self):
        self.assertEqual(self.errors(self.original), [])
        for field, value in (("evidence", "src/session/model.py:1"), ("evidence", []),
                             ("evidence", [4]), ("evidence", ["src/session/model.py:0"]),
                             ("evidence", ["src/session/model.py:2"]), ("evidence", ["src/session/model.py:999"]),
                             ("impact", ["HIGH"]), ("id", {}), ("mechanism", 7), ("verification", "")):
            oracle = copy.deepcopy(self.original)
            oracle["findings"][0][field] = value
            with self.subTest(field=field, value=value):
                self.assertTrue(self.errors(oracle))
        self.original["findings"] *= 2
        self.assertIn("duplicate finding id", " ".join(self.errors(self.original)))

    def test_parent_absolute_and_symlink_escapes_fail_even_when_target_exists(self):
        outside = self.tmp / "outside.py"
        outside.write_text("outside\n")
        locations = ["../outside.py", str(outside.absolute()), r"C:\secrets.py"]
        try:
            (self.repo / "link").symlink_to(self.tmp, target_is_directory=True)
        except OSError:
            pass  # Windows hosts can disable symlink creation; traversal checks still run.
        else:
            locations.append("link/outside.py")
        for location in locations:
            self.original["findings"][0]["evidence"] = [location + ":1"]
            with self.subTest(location=location):
                self.assertTrue(self.errors(self.original))

    def test_six_cases_are_discovered_and_all_six_are_validated(self):
        for relative in v.EVAL_CASES:
            shutil.copytree(v.ROOT / "evals/cases" / relative, self.tmp / "evals/cases" / relative)
        for name in ("one", "two"):
            dst = self.tmp / "evals/cases/more" / name
            shutil.copytree(self.tmp / "evals/cases/testing/session-expiry", dst)
            key = copy.deepcopy(self.original)
            key["case"] = name
            (dst / "oracle.json").write_text(json.dumps(key))
        for path in ("README.md", "prompt.md", "results/template.md"):
            target = self.tmp / "evals" / path
            target.parent.mkdir(exist_ok=True)
            target.touch()
        with patch.object(v, "ROOT", self.tmp):
            errors = []
            v.validate_evals(errors)
            self.assertEqual(errors, [])
            (dst / "oracle.json").write_text("[]")
            v.validate_evals(errors)
            self.assertTrue(any("more" in msg and "JSON object" in msg for msg in errors))
