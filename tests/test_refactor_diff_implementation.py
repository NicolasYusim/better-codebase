"""Offline checks for the equal-review implementation stage."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
entry = ROOT / "evals/experiments/refactor-diff-check/implement.py"
spec = importlib.util.spec_from_file_location("fixed_review_implementation", entry)
impl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(impl)


class FixedReviewTest(unittest.TestCase):
    def test_detects_a_graph_build_in_host_telemetry(self):
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            record = {"graph_command_timings": [{"operation": "build_or_refresh"}]}
            with self.assertRaisesRegex(ValueError, "graph build"):
                impl.check_participant_graph(work, work, record)

    def test_common_review_and_skill_isolation_survive_capture_and_verification(self):
        with tempfile.TemporaryDirectory() as name:
            series = Path(name).resolve()
            case = "receipt"
            fixture = impl.study.FIXTURES[case]
            baseline = series / "baseline"
            inventory = impl.capture.copy_source(fixture, baseline)
            impl.capture.repository(baseline)
            source = dict(tree=impl.capture.tree(baseline), commit=impl.capture.state(baseline)["head"],
                          source_sha256=impl.harness.fingerprint(inventory))
            review = impl.HERE / "reviews/receipt.md"
            skill_root = ROOT / "skills"
            files = impl.harness.file_map(skill_root)
            skills = {p: (skill_root / p).read_bytes() for p in files}
            digest = impl.harness.fingerprint(files)
            protocol = dict(source={case: source}, reviews={case: impl.capture.sha(review)},
                            skills={"A": impl.harness.fingerprint({}), "B": digest, "C": digest},
                            host_version="offline", deadlines_seconds={"refactor": 600})
            impl.harness.write_json(series / "protocol.json", protocol)
            folder = series / case
            folder.mkdir()
            delivered = {}

            def gate(case, source, out):
                result = {"passed": True}
                impl.harness.write_json(out / "acceptance.json", result)
                return result

            def host(work, resources, scratch, out, prompt, phase, deadline):
                arm = out.name[-1]
                delivered[arm] = prompt
                self.assertIn(review.read_text(), prompt)
                self.assertEqual((resources / "review.md").read_bytes(), review.read_bytes())
                self.assertEqual((resources / "skills").exists(), arm in "BC")
                if arm in "BC":
                    impl.graph_off(impl.capture.read(resources / "prior-report.json"))
                (work / "new.py").write_text("def example():\n    return 1\n")
                return dict(status="captured", model_observed=impl.host.MODEL, effective_effort=impl.host.EFFORT)

            with (patch.object(impl.host, "invoke", side_effect=host), patch.object(impl, "acceptance", side_effect=gate),
                  patch.object(impl.study, "skill_files", return_value=skills)):
                for arm in "ABC":
                    out = folder / f"block-01-{arm}"
                    out.mkdir()
                    impl.attempt(series, case, 1, arm, out, protocol)
                    self.assertTrue(impl.verify_run(out, protocol)["accepted"])
            self.assertEqual(delivered["B"], delivered["C"])
            self.assertNotEqual(delivered["A"], delivered["B"])
            out = folder / "block-01-A"
            (out / "prompt.txt").write_text(delivered["B"])
            impl.capture.seal(out, impl.capture.read(out / "run.json"))
            with self.assertRaisesRegex(ValueError, "participant prompt"):
                impl.verify_run(out, protocol)


if __name__ == "__main__":
    unittest.main()
