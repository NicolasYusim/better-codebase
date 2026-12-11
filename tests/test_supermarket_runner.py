"""Offline experiment wiring. No model credentials or CLI calls in these tests."""

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1] / "evals/experiments/supermarket-receipt"
sys.path.insert(0, str(HERE))
import capture
import run as study


class ReceiptRunnerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.series = self.base / "offline"
        self.series.mkdir()
        self.protocol = self.series / "protocol.json"
        self.protocol.write_text(json.dumps({
            "source": {"source_sha256": capture.harness.fingerprint(capture.harness.file_map(capture.FIXTURE))},
            "host_version": "offline-test",
        }))

    def transcript(self, output, phase, prompt, status="captured"):
        (output / "prompt.txt").write_text(prompt)
        (output / "response.txt").write_text(f"offline {phase} response")
        (output / "trace.jsonl").write_text("")
        return dict(kind="offline-test", status=status, error=None if status == "captured" else "phase timeout")

    def run_trajectory(self, condition, invoke):
        label = "block-01-" + condition
        with patch.object(study.host, "invoke", side_effect=invoke), contextlib.redirect_stdout(io.StringIO()):
            study.trajectory(self.series, label, condition)
        root = self.series / label
        return root, {phase: capture.verify(root / phase) for phase in study.PHASES}

    def test_treatments_capture_refactor_own_review_and_neutral_handoff(self):
        # Public goldens use an optional third-party dependency. The runner's
        # integration test executes the stdlib independent gates on real trees.
        def acceptance(source, out, phase):
            args = [sys.executable, "-I", "-B", str(HERE / "checks.py"), str(source)]
            if phase == "followup":
                args += ["--html"]
            checked = subprocess.run(args, capture_output=True)
            result = {"passed": checked.returncode == 0}
            capture.harness.write_json(out / "acceptance.json", result)
            return result

        prep = {}
        for arm in "ABC":
            with self.subTest(arm=arm):
                def invoke(work, resources, scratch, output, prompt, phase, deadline):
                    if phase == "followup":
                        self.assertEqual(list(resources.iterdir()), [])
                        self.assertFalse((scratch / "report.json").exists())
                        self.assertTrue((work / "edit.py").exists())
                        self.assertNotIn("offline review response", prompt)
                    elif arm == "A":
                        self.assertFalse((resources / "skills").exists())
                    else:
                        report = capture.read(scratch / "report.json")
                        self.assertTrue((resources / "skills/better-codebase/SKILL.md").is_file())
                        prep[arm] = report["graph"]["status"]
                        self.assertEqual(report["graph"]["status"] == "disabled", arm == "B")
                        if arm == "C":
                            self.assertTrue(report["graph"]["nodes"] and report["graph"]["edges"])
                    if phase == "refactor":
                        self.assertIn("offline review response", prompt)
                        (work / "edit.py").write_text("# offline wiring check\n")
                        cache = work / ".approval_tests_temp"
                        cache.mkdir()
                        (cache / ".approved_files.log").write_text("private test scratch")
                    return self.transcript(output, phase, prompt)

                with patch.object(capture, "acceptance", side_effect=acceptance):
                    folder, records = self.run_trajectory(arm, invoke)
                self.assertTrue(records["review"]["accepted"])
                self.assertTrue(records["refactor"]["accepted"])
                self.assertFalse(records["followup"]["accepted"])  # mock didn't implement HTML
                self.assertEqual(records["refactor"]["after_tree"], records["followup"]["before_tree"])
                self.assertIn("edit.py", (folder / "refactor/change.patch").read_text())
                self.assertFalse((folder / "refactor/after/.approval_tests_temp").exists())
        self.assertEqual(prep["B"], "disabled")
        self.assertIn(prep["C"], ("ready", "partial"))

    def test_timed_out_partial_patch_and_snapshot_integrity(self):
        def invoke(work, resources, scratch, output, prompt, phase, deadline):
            if phase == "review":
                return self.transcript(output, phase, prompt)
            (work / "catalog.py").unlink()
            added = work / "tool"
            added.write_bytes(b"\x00new executable\xff")
            added.chmod(0o755)
            return self.transcript(output, phase, prompt, status="failed")

        folder, records = self.run_trajectory("A", invoke)
        refactor = folder / "refactor"
        self.assertEqual(records["review"]["status"], "captured")
        self.assertTrue(records["refactor"]["patch_replayed"])
        self.assertEqual(records["refactor"]["status"], "failed")
        self.assertIsNone(records["refactor"]["accepted"])
        self.assertEqual(records["followup"]["status"], "skipped")
        delta = (refactor / "change.patch").read_bytes()
        for marker in (b"deleted file mode", b"new file mode", b"GIT binary patch"):
            self.assertIn(marker, delta)
        if os.name == "posix":
            self.assertIn(b"new file mode 100755", delta)
            tool = refactor / "after/tool"
            tool.chmod(0o644)
            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                capture.verify(refactor)
            tool.chmod(0o755)
        for filename in ["source/teller.py", "after/tool", "change.patch", "files.json", "after-files.json", "response.txt"]:
            path = refactor / filename
            old = path.read_bytes()
            path.write_bytes(old + b"tampering")
            with self.subTest(filename=filename), self.assertRaisesRegex(ValueError, "changed captured"):
                capture.verify(refactor)
            path.write_bytes(old)
        cache = refactor / "source/.pytest_cache"
        cache.mkdir()
        (cache / "artifact").write_text("not present at capture")
        with self.assertRaisesRegex(ValueError, "changed captured"):
            capture.verify(refactor)

    def test_read_only_review_rejects_source_or_index_change_and_skips(self):
        for arm, mutate in (("A", "source"), ("B", "index")):
            def invoke(work, resources, scratch, output, prompt, phase, deadline):
                self.assertEqual(phase, "review")
                if mutate == "index":
                    capture.git(work, "rm", "--cached", "--", "catalog.py")
                else:
                    (work / "catalog.py").write_text("changed")
                return self.transcript(output, phase, prompt)

            _, records = self.run_trajectory(arm, invoke)
            self.assertEqual(records["review"]["status"], "failed")
            self.assertEqual([records[p]["status"] for p in ("refactor", "followup")], ["skipped", "skipped"])

    def test_new_symlink_preserves_failed_patch_without_following_target(self):
        outside = self.base / "private"
        outside.write_text("outside file")
        link = self.base / "can-create-links"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("this account cannot create symlinks")
        def invoke(work, resources, scratch, output, prompt, phase, deadline):
            if phase == "refactor":
                (work / "linked.txt").symlink_to(outside)
                (work / "regular.txt").write_text("keep this partial edit")
            return self.transcript(output, phase, prompt)
        folder, records = self.run_trajectory("A", invoke)
        refactor = folder / "refactor"
        self.assertEqual(records["refactor"]["status"], "failed")
        self.assertTrue(records["refactor"]["patch_replayed"])
        self.assertEqual(records["followup"]["status"], "skipped")
        self.assertEqual((refactor / "after/regular.txt").read_text(), "keep this partial edit")
        self.assertFalse((refactor / "after/linked.txt").exists())
        self.assertIn(b"new file mode 120000", (refactor / "change.patch").read_bytes())
        self.assertEqual(outside.read_text(), "outside file")
        (refactor / "after/receipt.py").unlink()
        (refactor / "after/receipt.py").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "symlink"):
            capture.verify(refactor)


if __name__ == "__main__":
    unittest.main()
