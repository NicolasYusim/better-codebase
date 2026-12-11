"""Run a separately labeled blind ballot for the unavailable Receipt 06 judge."""
import argparse
import datetime
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "experiments/refactor-diff-check"))
import blind
from protocol import FIXTURES, capture, harness


def collect(series, public, private):
    primary = HERE / "data"
    original = series / "private/judges/receipt/06/materials"
    missing = capture.read(primary / "ballots/receipt/06.json")
    assert missing["status"] == "failed" and missing["eligible"] == list("XYZ")
    assert harness.fingerprint(harness.file_map(original)) == missing["materials_sha256"]
    private.mkdir(mode=0o700)
    public.mkdir()
    aliases = dict(zip("XYZ", secrets.choice(["YZX", "ZXY"])))
    keypath = private / "key.json"
    harness.write_json(keypath, {"salt": secrets.token_hex(32), "new_to_original_alias": aliases})
    materials = private / "materials"
    materials.mkdir()
    shutil.copyfile(original / "review.md", materials / "review.md")
    outcomes = capture.read(original / "outcomes.json")
    harness.write_json(materials / "outcomes.json", {new: outcomes[old] for new, old in aliases.items()})
    for new, old in aliases.items():
        shutil.copytree(original / old, materials / new)
    intent = {"case": "receipt", "block": 6, "status": "supplemental, outside the primary comparison",
              "reason": "The primary judge session failed because the model was at capacity.",
              "registered_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "model": blind.host.MODEL, "effort": blind.host.EFFORT, "deadline_seconds": 600,
              "primary_summary_sha256": capture.sha(primary / "summary.json"),
              "primary_seal_sha256": capture.sha(primary / "ballots/seal.json"),
              "original_materials_sha256": missing["materials_sha256"],
              "materials_sha256": harness.fingerprint(harness.file_map(materials)),
              "rubric_sha256": capture.sha(blind.RUBRIC), "key_sha256": capture.sha(keypath)}
    harness.write_json(public / "design.json", intent)
    with tempfile.TemporaryDirectory(prefix="anonymous-comparison-") as tmp:
        area = Path(tmp).resolve()
        work, resources, scratch = (area / n for n in ("repo", "resources", "scratch"))
        capture.copy_source(FIXTURES["receipt"], work)
        capture.git(work, "init", "--template=", "-q")
        shutil.copytree(materials, resources)
        for item in resources.rglob("*"):
            os.utime(item, (946684800, 946684800))
        scratch.mkdir()
        outcome = blind.host.invoke(work, resources, scratch, private / "raw", blind.RUBRIC.read_text(),
                                    "grade", time.monotonic() + 600)
        harness.write_json(private / "host.json", outcome)
    ballot = blind.ballot_for(private)
    ballotpath = public / "ballot.json"
    harness.write_json(ballotpath, ballot)
    harness.write_json(public / "seal.json", {"design_sha256": capture.sha(public / "design.json"),
                                              "ballot_sha256": capture.sha(ballotpath)})
    assert capture.sha(keypath) == intent["key_sha256"]
    shutil.copyfile(keypath, public / "key.json")
    old = capture.read(primary / "blinding.json")["receipt"]["06"]
    decoded = [[old[aliases[a]] for a in tier] for tier in ballot.get("ranking", [])]
    harness.write_json(public / "result.json", {"status": ballot["status"], "ranking": decoded})
    print("Supplemental ballot:", ballot["status"], decoded, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_series", type=Path)
    args = parser.parse_args()
    series = args.private_series.resolve()
    collect(series, HERE / "supplemental-receipt-06", series / "private/supplemental-receipt-06")
