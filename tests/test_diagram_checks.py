"""Offline controls for DiagramPrinter's independent acceptance checks."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evals/cases/refactoring/diagram-printer/repo"
CHECKS = ROOT / "evals/experiments/diagram-printer/checks.py"
# An offline reference candidate used only to exercise the feature gate.
PREVIEW = '''
    def preview_print_job(self, printable_diagram, folder=None, filename=None):
        from html import escape
        if printable_diagram is None:
            return ""
        info = printable_diagram.get_diagram_metadata()
        route = info.file_type if info.file_type in ("PDF", "Spreadsheet") else "Physical"
        target = self._get_target_filename(folder, filename)
        if route == "Spreadsheet" and not target.endswith(".xls"):
            target += ".xls"
        fields = (("Route", route), ("Source", info.full_filename), ("Target", target))
        return "<dl>" + "".join(f"<dt>{k}</dt><dd>{escape(v)}</dd>" for k, v in fields) + "</dl>"
'''


class DiagramAcceptanceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name) / "project"
        shutil.copytree(FIXTURE, self.work)

    def check(self, *, followup=False):
        cmd = [sys.executable, "-I", "-B", str(CHECKS), str(self.work)]
        return subprocess.run(cmd + (["--followup"] if followup else []),
                              capture_output=True, text=True, timeout=20)

    def with_preview(self, implementation):
        path = self.work / "diagram_printer.py"
        path.write_text((FIXTURE / path.name).read_text() + "\n" + implementation)

    def test_baseline_and_physical_release_regression(self):
        self.assertEqual(self.check().returncode, 0)
        path = self.work / "physical_printer.py"
        original = path.read_text()
        self.assertIn("printer_driver.release_diagram()", original)
        path.write_text(original.replace("printer_driver.release_diagram()", "pass"))
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("release", result.stdout)
        self.assertFalse((self.work / "tempfile.TestJob").exists())

    def test_followup_accepts_semantic_markup_and_rejects_missing_feature(self):
        self.assertNotEqual(self.check(followup=True).returncode, 0)
        self.with_preview(PREVIEW)
        result = self.check(followup=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_followup_rejects_route_escape_and_side_effect_regressions(self):
        for original, replacement in (
            ('else "Physical"', 'else "PDF"'),
            ("escape(v)", "v"),
            ("info = printable_diagram.get_diagram_metadata()",
             'printable_diagram.print_to_file("source", "target")\n        info = printable_diagram.get_diagram_metadata()'),
        ):
            with self.subTest(regression=replacement):
                self.with_preview(PREVIEW.replace(original, replacement))
                result = self.check(followup=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("FAIL:", result.stdout)


if __name__ == "__main__":
    unittest.main()
