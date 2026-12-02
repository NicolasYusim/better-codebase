"""Exercise base-side findings through the actual CLI and the Git object database."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RUNTIME = Path(__file__).resolve().parents[1] / "skills/better-codebase/runtime"
sys.path.insert(0, str(RUNTIME))
from bc_core import snapshot
from bc_review import evidence, validate_report


class BaseEvidence(unittest.TestCase):
    name = "café [v1].py"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.area = Path(tmp.name).resolve()
        self.repo = self.area / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.original = b"def amount(v):\n    assert v > 0\n    return v\n"
        (self.repo / self.name).write_bytes(self.original)
        (self.repo / "caller.py").write_text("pass\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        (self.repo / self.name).unlink()

    def git(self, *args, data=None):
        return subprocess.check_output(["git", "-C", str(self.repo), "-c", "core.autocrlf=false",
                                        "-c", "core.hooksPath=" + os.devnull, "-c", "commit.gpgSign=false",
                                        "-c", "user.name=fixture", "-c", "user.email=fixture@invalid", *args],
                                       input=data)

    def cli(self, command, *args):
        result = subprocess.run([sys.executable, str(RUNTIME / "bc.py"), command, "--repo", str(self.repo), *args],
                                capture_output=True, text=True, cwd=self.area)
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout)

    def observed(self, *args):
        args = ("--diff", "--graph", "off", *args)
        first = self.cli("review", *args)
        location = dict(side="base", path=self.name, line=1, end_line=2)
        finding = dict(key="pricing/required-precondition", owner="testing", strength="SUPPORTED",
                       mechanism="The change removes amount and its positive-amount guard.",
                       consequence="The exported validation contract is missing.", impact="HIGH", reach="MODULE",
                       confidence="HIGH", change_risk="LOW", smallest_change="Restore the validated entry point.",
                       challenge="Keep the documented contract.", verification="Call amount(0) and inspect the exception.",
                       evidence=[location])
        (self.area / "observations.json").write_text(json.dumps({
            "snapshot": first["snapshot"]["id"], "findings": [finding],
            "coverage": {"testing": {"status": "reviewed", "reason": "Read the removed validation contract."}},
        }), encoding="utf-8")
        self.cli("review", *args, "--observations", str(self.area / "observations.json"), "--out", str(self.area))
        return json.loads((self.area / "report.json").read_bytes())

    def recheck(self):
        return self.cli("recheck", "--report", str(self.area / "report.json"))["findings"][0]["state"]

    def test_deleted_only_review_and_restored_path(self):
        report = self.observed()
        self.assertEqual([self.name], report["snapshot"]["changed"])
        self.assertIn("testing", report["routing"])
        ev = report["findings"][0]["evidence"][0]
        self.assertEqual(self.original.decode().splitlines()[:2], ev["snippet"].splitlines())
        self.assertEqual(hashlib.sha256(self.original).hexdigest(), ev["fingerprint"])
        self.assertEqual(report["snapshot"]["base"], ev["revision"])
        self.assertEqual(self.git("rev-parse", "HEAD:" + self.name).decode().strip(), ev["blob"])
        self.assertIn("Base " + ev["revision"][:12] + " · ", (self.area / "report.md").read_text(encoding="utf-8"))
        self.assertEqual("confirm_mechanism", self.recheck())
        (self.repo / self.name).write_bytes(self.original)
        self.assertEqual("reinspect_changed_evidence", self.recheck())
        (self.repo / self.name).write_bytes(b"def amount(v): return 0\n")
        self.assertEqual("reinspect_changed_evidence", self.recheck())

    def test_commit_preimage_and_tampered_record(self):
        self.git("add", "-u")
        self.git("commit", "-qm", "remove fixture API")
        report = self.observed("--commit", "HEAD")
        self.assertEqual("confirm_mechanism", self.recheck())
        found = report["findings"][0]["evidence"][0]
        found["fingerprint"] = "e" * 64
        (self.area / "report.json").write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual("reinspect_changed_evidence", self.recheck())
        found["revision"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "snapshot"):
            validate_report(report)

    def test_regular_base_blob_only_and_confined_literal_paths(self):
        # Git plumbing makes a real symlink and gitlink entry without relying
        # on filesystem symlink permissions (including Windows runners).
        target = self.git("hash-object", "-w", "--stdin", data=b"../outside").decode().strip()
        head = self.git("rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{target},alias")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},submodule")
        self.git("commit", "-qm", "nonregular entries")
        self.git("update-index", "--force-remove", "alias", "submodule")
        snap = snapshot(self.repo, diff=True)
        for name in ("alias", "submodule", "../outside", "/outside", "caller.py"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                evidence(self.repo, snap, dict(side="base", path=name, line=1))
        for side in ("unknown", "current"):
            with self.subTest(side=side), self.assertRaises(ValueError):
                evidence(self.repo, snap, dict(side=side, path=self.name, line=1))


if __name__ == "__main__":
    unittest.main()
