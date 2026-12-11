"""Offline regressions for anonymous comparisons, using no model sessions."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

STUDY = Path(__file__).resolve().parents[1] / "evals/experiments/refactor-diff-check"
spec = importlib.util.spec_from_file_location("anonymous_judging", STUDY / "blind.py")
blind = importlib.util.module_from_spec(spec)
with patch.object(sys, "path", [str(STUDY), *sys.path]):
    import implement
    # These offline tests never acquire the archived live runner's POSIX lock.
    with patch.dict(sys.modules, fcntl=ModuleType("fcntl")):
        spec.loader.exec_module(blind)


class BlindComparisonTests(unittest.TestCase):
    def test_editor_metadata_is_removed_and_opaque_patch_affects_only_one_alias(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            private = root / "private"
            private.mkdir()
            blind.save(private / "blinding.json", {"receipt": {"01": {"X": "C", "Y": "A", "Z": "B"}}})
            for arm in "ABC":
                slot = root / "receipt" / f"block-01-{arm}"
                tree = slot / "after"
                tree.mkdir(parents=True)
                source = "# Codex on 2026-01-02 in /tmp/block-01-A\ndef sell(): pass\n"
                (tree / "receipt.py").write_text(source)
                patch_text = "GIT binary patch" if arm == "A" else "index 4123..abc1 100644\n+" + source
                (slot / "change.patch").write_bytes(patch_text.encode("utf-8"))
                blind.save(slot / "acceptance.json", {"checks": {"suite": {"exit": 0}}, "passed": True})
                blind.save(slot / "run.json", {"status": "captured", "accepted": True,
                                              "patch_sha256": blind.capture.sha(slot / "change.patch")})
            materials = root / "packet"
            with patch.object(implement, "verify_run", side_effect=lambda out, cfg: blind.capture.read(out / "run.json")):
                bound = blind.materialize(root, "receipt", "01", materials, {})
            outcomes = blind.capture.read(materials / "outcomes.json")
            self.assertEqual([a for a, x in outcomes.items() if x["eligible"]], ["X", "Z"])
            self.assertFalse((materials / "Y").exists())
            self.assertNotIn("presented_patch_sha256", bound["Y"])
            for alias in ("X", "Z"):
                for f in ((materials / alias / "change.patch"), (materials / alias / "after/receipt.py")):
                    text = f.read_text()
                    for restricted in ("block-01", "2026-01-02", "Codex", "/tmp/", "4123..abc1"):
                        self.assertNotIn(restricted, text)
                    self.assertIn("def sell()", text)

    def test_accepted_tie_has_verified_evidence_for_each_alias(self):
        with tempfile.TemporaryDirectory() as name:
            private = Path(name)
            packet, raw = private / "materials", private / "raw"
            raw.mkdir()
            packet.mkdir()
            for alias in ("X", "Z"):
                source = packet / alias / "after"
                source.mkdir(parents=True)
                (source / "m.py").write_text("def send():\n    return True\n")
            blind.save(packet / "outcomes.json", {"X": {"eligible": True}, "Y": {"eligible": False},
                                                  "Z": {"eligible": True}})
            blind.save(private / "host.json", {"status": "captured", "model_observed": blind.host.MODEL,
                                              "effective_effort": blind.host.EFFORT})
            answer = {"ranking": [["Z", "X"]], "rationale": "Both retain the same send contract.",
                      "assessments": {a: {"reason": "The call still returns success.", "citations": [
                          {"path": "m.py", "quote": "return True"}]} for a in ("Z", "X")}}
            (raw / "response.txt").write_text(json.dumps(answer))
            ballot = blind.ballot_for(private)
            self.assertEqual(ballot["status"], "captured")
            self.assertEqual(ballot["ranking"], [["Z", "X"]])
            self.assertEqual(ballot["assessments"]["X"]["citations"][0]["line"], 2)
            answer["assessments"]["Z"]["citations"][0]["path"] = "../X/after/m.py"
            (raw / "response.txt").write_text(json.dumps(answer))
            self.assertEqual(blind.ballot_for(private)["status"], "failed")
            answer["assessments"]["Z"]["citations"][0]["path"] = "m.py"
            answer["ranking"] = [["X"], ["X"]]
            (raw / "response.txt").write_text(json.dumps(answer))
            self.assertEqual(blind.ballot_for(private)["status"], "failed")
            blind.save(packet / "outcomes.json", {"X": {"eligible": True}, "Y": {"eligible": False},
                                                  "Z": {"eligible": False}})
            skipped = blind.ballot_for(private)
            self.assertEqual(skipped["status"], "skipped")
            self.assertNotIn("ranking", skipped)
