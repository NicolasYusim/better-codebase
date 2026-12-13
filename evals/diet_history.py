"""Exercise public checkout decisions across tagged runtimes without editing a checkout."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples/diff-diet"))
import replay

CASES = {
    "identical": 3, "comment": 3, "format": 3, "early-rejection": 3, "last-flag": 6,
    "different-gap": 7, "different-original": 7, "source-drift": 3, "stale-revision": 7,
    "reviewed-repair": 7, "extra-check": 3, "late-review": 8,
    "failed-retry": 8, "passed-failed-resolve": 8, "failed-passed-resolve": 8,
    "failed-repair": 8, "pending-flag": 9, "last-pending-flag": 9,
    "different-checkout": 8, "stable-recapture": 8,
}
WEAK = replay.REDUCED.replace("< 1", "in (-1, 0)")
GAP = "Check charge(-2)."


def experiment(cli, patch_version, case, folder):
    repo = replay.setup(folder)
    session = folder / "first"
    contract = folder / "contract.json"
    varying = case in {"failed-retry", "passed-failed-resolve", "failed-passed-resolve",
                       "failed-repair", "stable-recapture"}
    quantity = folder / "quantity.txt"
    if varying:
        # Model changing data behind the same command without editing any frozen assets.
        quantity.write_text("-1" if case == "passed-failed-resolve" else "-2")
        spec = json.loads(contract.read_bytes())
        spec["checks"].append(dict(id="range", covers=["negative"], argv=[
            "{python}", "-B", "-c", "from checkout import charge\nimport sys,pathlib\n"
            "try: charge(int(pathlib.Path(sys.argv[1]).read_text()))\n"
            "except ValueError: pass\nelse: raise SystemExit(1)", str(quantity)]))
        replay.write_json(contract, spec)
    if case == "extra-check":
        spec = json.loads(contract.read_bytes())
        spec["checks"].append(dict(id="minus-two", covers=["negative"], argv=[
            "{python}", "-B", "-c", "from checkout import charge\ntry: charge(-2)\n"
            "except ValueError: pass\nelse: raise SystemExit(1)"]))
        replay.write_json(contract, spec)

    def diet(command, *args, refusal=None):
        proc = subprocess.run([sys.executable, "-B", str(cli), "diet", command, "--session", str(session),
                               *map(str, args)], capture_output=True)
        if refusal and proc.returncode == 2 and refusal in proc.stderr.decode(errors="replace"):
            return None
        if proc.returncode:
            raise RuntimeError(f"{case}: {command} failed: " + proc.stderr.decode(errors="replace")[-240:])
        return json.loads(proc.stdout)

    def capture():
        cap = {"last-flag": 1, "late-review": 2, "last-pending-flag": 1}.get(case, 3)
        result = diet("capture", "--repo", repo, "--contract", contract, "--max-attempts", cap,
                      "--max-checks", (1 + cap) * (4 if varying or case == "extra-check" else 3))
        if not all(row["status"] == "passed" for row in result["baseline"]):
            raise ValueError("fixture baseline failed")
        return result

    def propose(new, old=replay.ORIGINAL, *, resolution=None, refusal=None, **kwargs):
        delta = replay.patch(folder, "delta.patch", old, new)
        proposal = folder / "proposal.json"
        replay.write_json(proposal, dict({"purpose": "Validate checkout.", "reduction": "Inline validation.",
            "challenger": "Preserve the range check.", "requirements": ["invalid", "negative", "public"],
            "verdict": "try", "patch_sha256": hashlib.sha256(delta.read_bytes()).hexdigest()}, **kwargs))
        options = ["--resolution", resolution] if resolution else []
        return diet("propose", "--proposal", proposal, "--patch", delta, *options, refusal=refusal)

    def flag(record, reason=GAP):
        return diet("flag", "--snapshot", record["selected_snapshot"], "--reason", reason,
                    *(["--requirement", "negative"] if patch_version >= 7 else []))

    def review(record, new, note, old=WEAK):
        delta = replay.patch(folder, "reviewed.patch", old, new)
        key = record["flags"][0].get("id", "1")
        fields = dict(parent_snapshot=record["selected_snapshot"], journal_revision=record["journal_revision"],
                      patch_sha256=hashlib.sha256(delta.read_bytes()).hexdigest(), evidence={key: note})
        if patch_version >= 8:
            fields["review_context_sha256"] = record["review_context_sha256"]
        replay.write_json(folder / "resolution.json", fields)
        return folder / "resolution.json"

    start = capture()
    before = replay.ORIGINAL
    pins = refusal = None
    target = repo
    if varying:
        late = case.endswith("-resolve")
        if late:
            flag(start, "Review the guard for -1.")
        first = propose(WEAK)
        if case == "failed-repair":
            current = propose(replay.REDUCED)
        else:
            quantity.write_text("-2" if case == "passed-failed-resolve" else "-1")
            current = propose(WEAK)
            left, right = current["decisions"]
            if (left["snapshot"] != right["snapshot"] or
                    {d["checks"][-1]["status"] for d in (left, right)} != {"passed", "failed"}):
                raise ValueError("expected conflicting outcomes on one tree")
            if late:
                candidate = left if left["checks"][-1]["status"] == "passed" else right
                evidence = review(current, WEAK, "The guard includes -1.", replay.ORIGINAL)
                resolved = diet("resolve", "--candidate", candidate["id"], "--resolution", evidence,
                                "--expect-revision", current["journal_revision"], refusal="Conflicting check")
                if resolved is None:
                    refusal = "unresolved limitations"
                else:
                    current = resolved
            if case == "stable-recapture":
                session = folder / "second"
                quantity.write_text("-2")
                capture()
                current = propose(replay.REDUCED)
        if first["decisions"][0]["checks"][-1]["status"] != (
                "passed" if case == "passed-failed-resolve" else "failed"):
            raise ValueError("unexpected initial check")
    elif case in ("pending-flag", "last-pending-flag"):
        flag(start, "Review the guard for -1.")
        pending = propose(WEAK)
        evidence = review(pending, WEAK, "The guard includes -1.", replay.ORIGINAL)
        row = pending["decisions"][0]
        current = diet("flag", "--candidate", row["id"], "--snapshot", row["snapshot"], "--reason", GAP)
        revision = pending["journal_revision"]
        if (current["checks_used"] != pending["checks_used"] or current["journal_revision"] != revision + 1
                or current["decisions"] != pending["decisions"]):
            raise ValueError("pending flag changed the attempt record or budget")
        if diet("resolve", "--candidate", row["id"], "--resolution", evidence,
                "--expect-revision", revision, refusal="changed after review") is not None:
            raise ValueError("stale confirmation accepted")
        refusal = "unresolved limitations"
    elif case == "different-checkout":
        pins = propose(replay.REDUCED)
        other = folder / "other"
        repo = replay.setup(other)
        session = other / "second"
        capture()
        current = propose(replay.REDUCED)
        if pins["approval_sha256"] != current["approval_sha256"]:
            raise ValueError("expected byte-identical previews")
        refusal = "expected repository"
    elif case in ("identical", "comment", "format", "early-rejection"):
        propose(WEAK, verdict="reject" if case == "early-rejection" else "try", limitations=[GAP])
        replacement = {"identical": WEAK, "format": WEAK.replace("-1, 0", "-1,0")}.get(case, WEAK + "# guard\n")
        current = propose(replacement)
    elif case == "extra-check":
        current = propose(WEAK)
    elif case == "last-flag":
        current = flag(propose(WEAK))
        refusal = "unresolved limitations"
    elif case in ("reviewed-repair", "late-review"):
        marked = flag(propose(WEAK))
        if case == "late-review":
            pending = propose(replay.REDUCED, WEAK)
            evidence = review(pending, replay.REDUCED, "The original comparison rejects all negatives.")
            current = diet("resolve", "--candidate", "candidate-2", "--resolution", evidence,
                           "--expect-revision", pending["journal_revision"])
            if pending["checks_used"] != current["checks_used"] or pending["decisions"] != current["decisions"]:
                raise ValueError("late review altered the evidence")
        else:
            evidence = review(marked, replay.REDUCED, "The original comparison rejects all negatives.")
            current = propose(replay.REDUCED, WEAK, resolution=evidence)
    elif case == "different-gap":
        marked = flag(propose(WEAK))
        partial = WEAK.replace("(-1, 0)", "(-2, -1, 0)")
        evidence = review(marked, partial, "The list includes -2.")
        session = folder / "second"
        capture()
        current = flag(propose(WEAK), "Check charge(-3).")
        replacement = propose(partial, WEAK, resolution=evidence, refusal="stale replacement review")
        if replacement is None:
            refusal = "unresolved limitations"
        else:
            current = replacement
    elif case == "stale-revision":
        pins = propose(WEAK)
        current = propose(replay.BASE, WEAK)
        refusal = "changed after review"
    else:
        pins = current = propose(replay.REDUCED)
        before = replay.ORIGINAL.replace("return quantity * 2", "return 10 if quantity == 6 else quantity * 2")
        (repo / "pricing.py").write_bytes(before.encode())
        refusal = "working bytes changed"
        if case == "different-original":
            session = folder / "second"
            capture()
            current = propose(replay.REDUCED, before)
            if current["selected_snapshot"] != pins["selected_snapshot"]:
                raise ValueError("different final trees")
            refusal = "changed after review"

    pins = pins or current
    args = []
    if patch_version >= 7:
        args.extend(["--expect-snapshot", pins["selected_snapshot"], "--expect-revision", pins["journal_revision"]])
    if patch_version >= 8:
        args.extend(["--expect-approval", pins["approval_sha256"]])
    if patch_version >= 9:
        args.extend(["--expect-repo", target])
    result = diet("apply", *args, refusal=refusal)
    action = result["status"] if result else "blocked"
    if replay.bc_diet._index(repo) != start["source"]["index"]:
        raise ValueError("index changed")
    changed = (repo / "pricing.py").read_bytes() != before.encode()
    if (action == "applied") != changed:
        raise ValueError("checkout differs from the apply result")
    probe = ("from checkout import charge\nfor n in (-2, -3, 6):\n"
             "    try: print(charge(n))\n    except ValueError: print('ValueError')")
    observed = subprocess.check_output([sys.executable, "-B", "-c", probe], cwd=repo, text=True).splitlines()
    expected = ["ValueError", "ValueError", "10" if before != replay.ORIGINAL else "12"]
    result = dict(last_attempt=current["decisions"][-1]["status"], checks=current["checks_used"],
                  apply=action, observed=observed, behavior_preserved=observed == expected)
    if case == "different-checkout":
        result["wrong_checkout_written"] = changed
    if varying:
        result["range_checks"] = [row["checks"][-1]["status"] for row in current["decisions"]]
    return result


def run(through=9):
    results = {}
    for patch in range(3, through + 1):
        version = f"0.2.{patch}"
        print(version, flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            cli = replay.RUNTIME / "bc.py"
            # Published history is immutable even when HEAD moves to another minor.
            archive = subprocess.check_output(["git", "archive", "--format=zip", "v" + version,
                                               str(replay.RUNTIME.relative_to(ROOT).as_posix())], cwd=ROOT)
            with zipfile.ZipFile(io.BytesIO(archive)) as files:
                files.extractall(root)
            cli = root / cli.relative_to(ROOT)
            if f'VERSION = "{version}"' not in cli.with_name("bc_core.py").read_text(encoding="utf-8"):
                raise ValueError("unexpected runtime version")
            results[version] = {case: experiment(cli, patch, case, root / case) if patch >= intro else None
                                for case, intro in CASES.items() if through > 8 or intro < 8 or case == "late-review"}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--through", type=int, choices=[8, 9], default=9, help="use 8 for the original study")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output file")
    replay.write_json(args.output, run(args.through))
