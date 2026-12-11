"""Offline regressions for DiagramPrinter's case-specific study adapter."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "evals/experiments/diagram-printer/run.py"
spec = importlib.util.spec_from_file_location("diagram_study", ENTRY)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)


class DiagramRunnerTest(unittest.TestCase):
    def test_freeze_covers_both_implementations_but_no_other_kata(self):
        inputs = study.frozen_inputs()
        for p in (ENTRY, study.HERE / "checks.py", study.HERE / "prompts/followup.md",
                  study.CASE / "oracle.json", study.FIXTURE / "tests/test_diagram_printer.py",
                  study.SHARED / "run.py", study.SHARED / "reporting.py", study.SHARED / "host.py"):
            self.assertEqual(inputs[p.relative_to(ROOT).as_posix()], study.capture.sha(p))
        self.assertFalse(any("/cases/refactoring/supermarket-receipt/" in k for k in inputs))

    def test_organizer_query_and_graph_off_neutrality(self):
        for arm, phase in (("B", "review"), ("C", "review"), ("C", "followup")):
            with self.subTest(arm=arm, phase=phase), tempfile.TemporaryDirectory() as name:
                area = Path(name).resolve()
                work = area / "project"
                study.capture.copy_source(study.FIXTURE, work)
                study.capture.repository(work)
                resources, scratch, out = (area / p for p in ("resources", "scratch", "capture"))
                for path in (resources, scratch, out):
                    path.mkdir()
                appendix, graph = study.treatment(arm, phase, work, resources, scratch, out,
                                                  time.monotonic() + 45)
                if phase == "followup":
                    self.assertEqual((appendix, graph), ("", None))
                    self.assertEqual(list(resources.iterdir()), [])
                elif arm == "B":
                    self.assertEqual(graph["status"], "disabled")
                    self.assertFalse((out / "setup-query.json").exists())
                else:
                    setup = study.capture.read(out / "setup-query.json")
                    self.assertEqual(setup["operation"], "dependencies")
                    self.assertGreater(setup["seed_count"], 0)
                    self.assertIn(("DiagramPrinter", "diagram_printer.py"),
                                  {(node["label"], node["path"]) for node in setup["nodes"]})

    def test_gate_protects_collaborators_but_accepts_new_tests_and_production_files(self):
        with tempfile.TemporaryDirectory() as name:
            area = Path(name)
            work = area / "project"
            study.capture.copy_source(study.FIXTURE, work)
            output = area / "checks"
            output.mkdir()
            (work / "documents.py").unlink()
            for relative in ("diagram_printer.py", "physical_printer.py", "tests/new_test.py", "new_helper.py"):
                (work / relative).write_text("# test fixture\n")
            seen = []
            def run_check(command, **kwargs):
                self.assertNotEqual(kwargs["cwd"], work)
                seen.append(command)
                return subprocess.CompletedProcess(command, 0)
            with patch("bc_process.run_managed", side_effect=run_check):
                result = study.acceptance(work, output, "followup")
            self.assertFalse(result["passed"])
            self.assertEqual(result["protected_changed"], ["documents.py"])
            self.assertIn("tests/test_diagram_printer.py", seen[0])
            self.assertIn("pytest", seen[1])
            self.assertEqual(seen[2][-2:], [".", "--followup"])


if __name__ == "__main__":
    unittest.main()
