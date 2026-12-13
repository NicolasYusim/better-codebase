"""Six synthetic tasks. Only collect starts Codex. Review candidate source before replay."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "evals/results/0.3.0-reductions"
# Each row supplies the old expression, shipped change, public examples and held-out cases.
CASES = {
    "discount": ("py", "Apply a 20% discount in cents to complete groups of five at 100 cents each.",
                 "units * 100", "units * 100 - (units // 5) * 100", [(5, 400), (1, 100)], [(4, 400), (6, 500), (10, 800)]),
    "retry": ("py", "For a positive attempt number start at 2 seconds and double up to 30.",
              "2 ** attempt", "min(30, 2 ** attempt)", [(1, 2), (8, 30)], [(3, 8), (4, 16), (5, 30)]),
    "stock": ("py", "Clamp stock at zero after reserving three units.",
              "stock - 3", "max(0, stock - 3)", [(1, 0), (7, 4)], [(0, 0), (3, 0), (4, 1)]),
    "shipping": ("ts", "Charge 500 cents below 5000 cents, otherwise ship free.",
                 "500", "subtotal >= 5000 ? 0 : 500", [(100, 500), (6000, 0)], [(0, 500), (4999, 500), (5000, 0)]),
    "pages": ("ts", "Count all pages of 25 rows, including the last partial page. No rows means no pages.",
              "Math.floor(rows / 25)", "Math.ceil(rows / 25)", [(1, 1), (25, 1)], [(0, 0), (26, 2), (100, 4)]),
    "duration": ("ts", "Bill 3 credits per started minute for nonnegative integer seconds.",
                 "Math.floor(seconds / 60) * 3", "Math.ceil(seconds / 60) * 3", [(60, 3), (65, 6)], [(0, 0), (59, 3), (121, 9)]),
}
ARGS = dict(zip(CASES, ("units", "attempt", "stock", "subtotal", "rows", "seconds")))
ARMS = {
    "ordinary": "Review the proposed implementation and deliver the finished change.",
    "minimal": "Review the proposed implementation and deliver the smallest necessary diff.",
    "diet": "Propose a Diff Diet reduction. Trace the public caller, remove unnecessary edits and challenge the smaller patch against the requirement and boundary cases. The host will compare it to the proposal with independent checks."
}


def source(case, proposed):
    lang, _, old, new, *_ = CASES[case]
    arg = ARGS[case]
    expr = new if proposed else old
    if lang == "py":
        rule = f"def compute({arg}):\n    return {expr}\n"
        caller = "from rule import compute\n\ndef quote(value):\n    return compute(value)\n"
        if proposed:
            rule = rule.replace("compute", "_calculate") + f"\ndef compute({arg}):\n    return _calculate({arg})\n"
            caller = caller.replace("return compute(value)", "result = compute(value)\n    return result")
    else:
        rule = f"export function compute({arg}: number) {{\n  return {expr};\n}}\n"
        caller = 'import {compute} from "./rule.ts";\nexport function quote(value: number) {\n  return compute(value);\n}\n'
        if proposed:
            rule = rule.replace("export function compute", "function calculate") + f"export function compute({arg}: number) {{\n  return calculate({arg});\n}}\n"
            caller = caller.replace("return compute(value);", "const result = compute(value);\n  return result;")
    return {"rule": rule, "caller": caller}


def prompt(case, arm):
    lang, task, _, _, examples, _ = CASES[case]
    return (f"{task} Preserve both public functions and filenames rule.{lang}, caller.{lang}. "
            f"quote(input) examples {examples}. {ARMS[arm]} "
            "Use only this text. Do not use tools. Return the complete two files as JSON strings, no Markdown.\n"
            f"Before {json.dumps(source(case, False))}\nProposed {json.dumps(source(case, True))}")


def collect(out):
    out.mkdir(mode=0o700)
    schema = dict(type="object", additionalProperties=False, required=["rule", "caller"],
                  properties={k: dict(type="string") for k in ("rule", "caller")})
    (out / "format.json").write_text(json.dumps(schema))
    # Each arm occupies each position twice. No retries, even on a transport failure.
    for i, case in enumerate(CASES):
        order = list(ARMS)
        for arm in order[i % 3:] + order[:i % 3]:
            work = out / f"{case}-{arm}"
            work.mkdir()
            start = time.monotonic()
            with (work / "events").open("wb") as log, (work / "errors").open("wb") as err:
                proc = subprocess.run(["codex", "exec", "--ephemeral", "--ignore-user-config",
                                       "--skip-git-repo-check", "--sandbox", "read-only", "--json",
                                       "--output-schema", str(out / "format.json"), "-o", "answer.json", "-"],
                                      cwd=work, input=prompt(case, arm).encode(), stdout=log, stderr=err, timeout=240)
            elapsed = round(time.monotonic() - start, 2)
            proc.check_returncode()
            usage = [e["usage"] for e in map(json.loads, (work / "events").read_bytes().splitlines())
                     if e.get("type") == "turn.completed"]
            row = dict(case=case, arm=arm, seconds=elapsed,
                       **{k: sum(u[k] for u in usage) for k in ("input_tokens", "output_tokens")})
            if not usage:
                raise ValueError("Missing usage")
            (work / "metrics.json").write_text(json.dumps(row))
            print(case, arm, elapsed, flush=True)


def verify(lang, cases):
    if lang == "py":
        code = f"from caller import quote\nfor x,y in {cases!r}: assert quote(x) == y"
        return [sys.executable, "-B", "-c", code]
    code = ('import {quote} from "./caller.ts";'
            f'for (const [x,y] of {json.dumps(cases)}) if (quote(x)!==y) throw Error("quote");')
    return ["node", "--input-type=module", "-e", code]


def replay(row):
    """Run only on inspected source. The check programs execute real code."""
    from difflib import unified_diff
    from bc_diet import _git
    from bc import parser
    case = row["case"]
    lang, task, _, _, public, held = CASES[case]
    before, proposed, answer = source(case, False), source(case, True), row["candidate"]

    def patch(old, new):
        return "".join(line for key in before for line in unified_diff(
            old[key].splitlines(True), new[key].splitlines(True),
            fromfile=f"a/{key}.{lang}", tofile=f"b/{key}.{lang}")).encode()

    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        repo = work / "store"
        repo.mkdir()

        def write(data):
            for key in before:
                (repo / f"{key}.{lang}").write_bytes(data[key].encode())

        write(before)
        _git(repo, "init", "-q")
        _git(repo, "add", ".")
        _git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "commit", "-qm", "Baseline")
        write(proposed)
        public_cmd = verify(lang, public)
        selected = answer
        decision = "direct"
        if row["arm"] == "diet":
            contract = dict(task=task, intended_behavior=task, criteria={"quote": task}, contracts={},
                            scope=[f"{key}.{lang}" for key in before],
                            checks=[dict(id="examples", covers=["quote"], argv=public_cmd)])
            delta = patch(proposed, answer)
            proposal = dict(purpose=task, reduction="Simplify the quoted rule", challenger="Check rounding and boundaries",
                            verdict="try", requirements=["quote"], patch_sha256=hashlib.sha256(delta).hexdigest())
            for key, data in (("contract", contract), ("proposal", proposal)):
                (work / key).write_text(json.dumps(data))
            (work / "candidate.patch").write_bytes(delta)

            def diet(*args):
                options = parser().parse_args(["diet", *map(str, args), "--session", str(work / "session")])
                return options.func(options)

            initial = diet("capture", "--repo", repo, "--contract", work / "contract")
            if initial["baseline_unverified"]:
                raise ValueError("Original proposal failed")
            result = diet("propose", "--proposal", work / "proposal", "--patch", work / "candidate.patch")
            decision = result["decisions"][0]["status"]
            diet("apply", "--expect-repo", repo, "--expect-snapshot", result["selected_snapshot"],
                 "--expect-revision", result["journal_revision"], "--expect-approval", result["approval_sha256"])
            selected = {key: (repo / f"{key}.{lang}").read_bytes().decode() for key in before}
            if selected != (answer if decision == "accepted" else proposed):
                raise ValueError("Unexpected selection")
        else:
            write(answer)
        diff = patch(before, selected)
        return dict(decision=decision, public=subprocess.run(public_cmd, cwd=repo).returncode == 0,
                    held_out=subprocess.run(verify(lang, held), cwd=repo).returncode == 0,
                    files=sum(selected[k] != before[k] for k in before),
                    caller_changed=selected["caller"] != before["caller"],
                    changed_lines=sum(s.startswith((b"+", b"-")) and not s.startswith((b"+++", b"---"))
                                      for s in diff.splitlines()),
                    patch_sha256=hashlib.sha256(diff).hexdigest())


def score(rows):
    sys.path.insert(0, str(ROOT / "skills/better-codebase/runtime"))
    if sorted((row["case"], row["arm"]) for row in rows) != sorted((k, a) for k in CASES for a in ARMS):
        raise ValueError("Expected each case and arm once")
    for row in rows:
        start = time.monotonic()
        result = replay(row)
        if "score" in row and row["score"] != result:
            raise ValueError("Replay mismatch")
        row.setdefault("verification_seconds", round(time.monotonic() - start, 2))
        row["score"] = result
        print(row["case"], row["arm"], result["decision"], result["held_out"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["collect", "score", "replay"])
    cli.add_argument("directory", type=Path, nargs="?")
    args = cli.parse_args()
    if args.action == "collect":
        if not args.directory:
            cli.error("Choose a private output directory")
        target = args.directory.resolve()
        if target.is_relative_to(ROOT):
            cli.error("Keep raw responses outside the project")
        collect(target)
    elif args.action == "score":
        if not args.directory:
            cli.error("Supply the directory containing the inspected responses")
        rows = []
        for case in CASES:
            for arm in ARMS:
                folder = args.directory / f"{case}-{arm}"
                info = json.loads((folder / "metrics.json").read_bytes())
                candidate = json.loads((folder / "answer.json").read_bytes())
                if set(candidate) != {"caller", "rule"}:
                    raise ValueError("Expected only the two public files")
                rows.append(dict(case=case, arm=arm, candidate=candidate,
                                 **{key:info[key] for key in ("seconds","input_tokens","output_tokens")}))
        score(rows)
        with (args.directory / "results.json").open("x", encoding="utf-8") as output:
            json.dump(rows, output, indent=2)
    else:
        score(json.loads((RESULTS / "results.json").read_bytes()))
