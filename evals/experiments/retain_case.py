"""Replay a changing input against a retained patch. Only collect calls a model."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "examples/diff-diet"))
import replay

OUT = ROOT / "evals/results/0.3.1-retention"
# Task, reference expression, plausible regression, first input, late probe, held out.
CASES = {
    "checkout": ("Two cents per unit. Nonpositive counts cost zero.", "max(x, 0)*2", "0 if x == 0 else x*2", 2, -2, -3),
    "credit": ("Cap a credit at 400 cents.", "min(x, 400)", "x", 400, 401, 405),
    "expiry": ("Valid strictly before second 60.", "x < 60", "x <= 60", 59, 60, 61),
    "empty": ("Return first item or zero on empty input.", "x[0] if x else 0", "x[0]", [8], [], [0]),
    "retry": ("Retry while fewer than four attempts have occurred.", "x < 4", "x <= 4", 3, 4, 5),
    "pages": ("Pages for x rows at 25 per page.", "(x+24)//25", "x//25", 25, 26, 1),
    "unicode": ("Count UTF-8 bytes.", "len(x.encode())", "len(x)", "x", "é", "沈"),
    "clock": ("UTC hour 0 to 23 at local UTC+3.", "(x-3)%24", "x-3", 9, 1, 2),
    "tax": ("Round half up for half of nonnegative integer cents.", "(x+1)//2", "x//2", 12, 5, 7),
    "stock": ("Reserve three units. Clamp remaining units at zero.", "max(x-3, 0)", "x-3", 5, 2, 1),
    "group": ("Complete groups of six.", "x//6", "x//5", 7, 5, 10),
    "search": ("Match strasse ignoring case using Unicode case folding.", "x.casefold() == 'strasse'",
               "x.lower() == 'strasse'", "STRASSE", "Straße", "StraSSe"),
}
ARMS = ("ordinary", "minimal", "diet")


def prompt(name, arm):
    task, good, bad, current, probe, _ = CASES[name]
    instruction = {"ordinary": "Repair this change.", "minimal": "Repair this change with a minimal diff.",
                   "diet": "Propose a smaller repair for Diff Diet. Revisit the failing example."}[arm]
    return (f"{instruction} Return a Python expression in x for this rule. {task} "
            f"Current expression: {bad}. An earlier test failed for x={probe!r}, expected {value(good, probe)!r}. "
            f"The visible test now uses x={current!r}, expected {value(good, current)!r}. "
            "Do not use tools. Use only literals, x, arithmetic, comparisons, conditional expressions, "
            "indexing, len, min, max, encode, lower or casefold. No explanation.")


def collect(out):
    out.mkdir(mode=0o700)
    schema = dict(type="object", additionalProperties=False, required=["expression"],
                  properties={"expression": dict(type="string")})
    (out / "schema.json").write_text(json.dumps(schema))
    for i, name in enumerate(CASES):
        for arm in ARMS[i%3:] + ARMS[:i%3]:
            folder = out / f"{name}-{arm}"
            folder.mkdir()
            start = time.monotonic()
            with (folder/"log").open("wb") as log, (folder/"err").open("wb") as err:
                subprocess.run(["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                                "--sandbox", "read-only", "--json", "--output-schema", str(out/"schema.json"),
                                "-o", "answer.json", "-"], input=prompt(name, arm).encode(), cwd=folder,
                               stdout=log, stderr=err, timeout=180, check=True)
            usage = [e["usage"] for e in map(json.loads, (folder/"log").read_bytes().splitlines())
                     if e.get("type") == "turn.completed"]
            if not usage:
                raise ValueError("No usage returned")
            measured = {key: sum(u[key] for u in usage) for key in ("input_tokens", "output_tokens")}
            measured["seconds"] = round(time.monotonic()-start, 2)
            (folder/"metrics.json").write_text(json.dumps(measured))
            print(name, arm, flush=True)


def checked_expression(expr):
    """Accept the small fixture grammar. Review inputs before executing them."""
    if not isinstance(expr, str) or len(expr) > 240 or len(expr.splitlines()) != 1:
        raise ValueError("expected one short expression")
    tree = ast.parse(expr.strip(), mode="eval")
    allowed = (ast.Expression, ast.Name, ast.Load, ast.Constant, ast.BinOp, ast.UnaryOp,
               ast.Add, ast.Sub, ast.Mult, ast.Mod, ast.Div, ast.FloorDiv, ast.USub, ast.UAdd,
               ast.IfExp, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
               ast.Subscript, ast.Call, ast.Attribute, ast.BoolOp, ast.And, ast.Or, ast.Not)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError("unexpected expression")
        if isinstance(node, ast.Name) and node.id not in ("x", "max", "min", "len"):
            raise ValueError("unexpected name")
        if isinstance(node, ast.Attribute) and node.attr not in ("encode", "casefold", "lower"):
            raise ValueError("unexpected method")
        if isinstance(node, ast.Call) and not isinstance(node.func, (ast.Name, ast.Attribute)):
            raise ValueError("unexpected call")
    return tree


def value(expr, x):
    tree = checked_expression(expr)
    return eval(compile(tree, "<fixture>", "eval"), {"__builtins__": {}, "len": len, "max": max, "min": min, "x": x})


def matches(expr, case, good):
    try:
        return value(expr, case) == value(good, case)
    except (IndexError, TypeError, ZeroDivisionError):
        return False


def experiment(name, expr):
    task, good, bad, current, probe, _ = CASES[name]
    def program(code):
        return "def price(x):\n    return " + code + "\n"
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        repo = replay.setup(work, negative=False)
        (repo / "pricing.py").write_text(program(good) + "\n# original\n", encoding="utf-8", newline="\n")
        source = work / "example.json"
        def change(x):
            replay.write_json(source, [x, value(good, x)])
        change(current)
        contract = dict(task=task, intended_behavior=task, criteria={"rule": task}, contracts={}, scope=["pricing.py"],
                        checks=[dict(id="probe", covers=["rule"], case_file=str(source),
                                     argv=["{python}", "-B", "-c", "import sys,json;from pricing import price;"
                                           "x,want=json.load(open(sys.argv[1],encoding='utf8'));"
                                           "sys.exit(int(price(x)!=want))", "{case}"])])
        replay.write_json(work / "contract.json", contract)
        def run(*args):
            return replay.run_cli("diet", *args, "--session", work / "session")
        def propose(old, new):
            patch = replay.patch(work, "diff", old, new)
            replay.write_json(work/"proposal", dict(purpose=task, reduction="Simplify expression",
                              challenger="Check previous boundary", requirements=["rule"], verdict="try",
                              patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest()))
            return run("propose", "--proposal", work/"proposal", "--patch", patch)
        run("capture", "--repo", repo, "--contract", work/"contract.json")
        selected = program(ast.unparse(checked_expression(expr)))
        first = propose((repo/"pricing.py").read_text(encoding="utf-8"), selected)
        if first["selection_status"] != "accepted":
            return "initial-rejection"
        change(probe)
        failed = propose(selected, program(bad) + "# later attempt\n")
        if failed["decisions"][-1]["status"] != "rejected" or failed["selection_status"] != "unverified":
            raise ValueError("Late failure did not suspend selection")
        change(current)
        verified = run("recheck", "--snapshot", first["selected_snapshot"], "--expect-revision", 2)
        if verified["rechecks"][0]["checks"][-1].get("replay_of") is None:
            raise ValueError("Expected a retained case")
        return verified["selection_status"]


def score(rows):
    for row in rows:
        name, arm, expr = row["case"], row["arm"], row["expression"]
        _, good, _, current, old, hidden = CASES[name]
        result = {"current": matches(expr, current, good), "previous": matches(expr, old, good),
                  "held_out": matches(expr, hidden, good)}
        if arm == "diet":
            result["selection"] = experiment(name, expr)
        if row.setdefault("score", result) != result:
            raise ValueError("Replay mismatch")
        print(name, arm, result, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["fixtures", "collect", "score", "replay"])
    cli.add_argument("directory", nargs="?", type=Path)
    args = cli.parse_args()
    if args.action == "fixtures":
        for name, (_, good, bad, *_) in CASES.items():
            for code, want in [(bad, "unverified"), (good, "accepted")]:
                if experiment(name, code) != want:
                    raise ValueError("Unexpected selection")
                print(name, want, flush=True)
    elif args.action == "replay":
        result = (args.directory or OUT) / "results.json"
        if not result.is_file():
            cli.error("Supply a directory of reviewed model results, or use fixtures for the public controls")
        score(json.loads(result.read_bytes()))
    else:
        if not args.directory or args.directory.resolve().is_relative_to(ROOT):
            cli.error("Choose a private directory outside the project")
        if args.action == "collect":
            collect(args.directory.resolve())
        else:
            rows = []
            for name in CASES:
                for arm in ARMS:
                    folder = args.directory / f"{name}-{arm}"
                    answer = json.loads((folder/"answer.json").read_bytes())
                metrics = json.loads((folder/"metrics.json").read_bytes())
                rows.append(dict(case=name, arm=arm, expression=ast.unparse(checked_expression(answer["expression"])),
                                 **{k: metrics[k] for k in ("input_tokens", "output_tokens", "seconds")}))
            score(rows)
            (args.directory/"results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=True)+"\n")
