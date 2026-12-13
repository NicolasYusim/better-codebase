"""Reproduce a known reduction and a rejected one in a fresh external directory."""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "evals" / "cases" / "diet" / "public-checkout" / "repo"
RUNTIME = ROOT / "skills" / "better-codebase" / "runtime"
sys.dont_write_bytecode = True
sys.path.insert(0, str(RUNTIME))
import bc_diet
from bc import parser as runtime_parser
from bc_core import git_env, source_id, snapshot
from bc_graph import build, query
from bc_render import render_html, render_markdown
from bc_review import make_report


BASE = (FIXTURE / "pricing.py").read_text(encoding="utf-8")
ORIGINAL = """def total(quantity):
    return _validated_total(quantity)


def _validated_total(quantity):
    if quantity < 1:
        raise ValueError("quantity must be positive")
    return quantity * 2
"""
REDUCED = """def total(quantity):
    if quantity < 1:
        raise ValueError("quantity must be positive")
    return quantity * 2
"""
CHECK = """from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from checkout import charge

if sys.argv[1] == "public":
    assert charge(3) == 6
elif sys.argv[1] in ("invalid", "negative"):
    quantity = 0 if sys.argv[1] == "invalid" else -1
    try:
        value = charge(quantity)
    except ValueError as exc:
        assert str(exc) == "quantity must be positive"
    else:
        raise SystemExit(f"charge({quantity}) returned {value}")
else:
    raise SystemExit("unknown checkout check")
"""


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def setup(out, *, negative=True):
    repo = out / "repo"
    for name in ("pricing.py", "checkout.py", "tests/test_pricing.py"):
        dest = repo / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text((FIXTURE / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")

    def git(*args):
        return bc_diet._git(repo, *args)
    git("init", "-q", "--initial-branch=master", "--object-format=sha1")
    git("add", ".")
    # Pin the fixture commit to the same instant in UTC on every host.
    date = "1796215932 +0000"
    env = dict(git_env(), GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date,
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                    "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--no-gpg-sign", "-m",
                    "Diff Diet fixture baseline"], cwd=repo, env=env, check=True)
    (repo / "pricing.py").write_text(ORIGINAL, encoding="utf-8", newline="\n")
    (out / "check.py").write_text(CHECK, encoding="utf-8", newline="\n")
    criteria = {"invalid": "Reject zero with the specified message."}
    if negative:
        criteria["negative"] = "Reject negative quantities with the specified message."
    write_json(out / "contract.json", {
        "task": "Reject nonpositive quantities at checkout.",
        "intended_behavior": "Raise ValueError for a nonpositive quantity and preserve the existing charge calculation.",
        "criteria": criteria,
        "contracts": {"public": "The existing checkout caller can charge positive quantities."},
        "scope": ["pricing.py"], "protected": ["tests/test_pricing.py"], "consumers": ["checkout.py"],
        "assets": ["check.py"],
        "checks": [{"id": key, "covers": [key], "argv": ["{python}", "-I", "{checks}/check.py", key]}
                   for key in ("public", *criteria)],
    })
    return repo


def patch(out, name, old, new, path="pricing.py"):
    data = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                         fromfile="a/" + path, tofile="b/" + path))
    file = out / name
    file.write_bytes(data.encode())
    return file


def run_cli(*args):
    return json.loads(subprocess.check_output([sys.executable, str(RUNTIME / "bc.py"), *map(str, args)]))


def portable_snapshot(repo, expected_id, *, diff=False):
    """Bind verified fixture bytes to the published replay-relative repository name."""
    snap = snapshot(repo, diff=diff)
    if snap.pop("id") != expected_id:
        raise ValueError("fixture changed after the recorded checks")
    snap["root"] = "repo"
    snap["id"] = source_id(snap)
    return snap


def publish_example(out, repo, review_args, observations, diet):
    """Render a portable companion to the unmodified local session and report."""
    review_dir = out / "publish" / "review"
    diet_dir = out / "publish" / "diff-diet"
    review_dir.mkdir(parents=True)
    diet_dir.mkdir()

    full = portable_snapshot(repo, diet["review_snapshot_id"])
    snap = portable_snapshot(repo, observations["snapshot"], diff=True)
    graph = build(repo, snap)
    # The portable report is a display artifact, never the local graph cache.
    graph["versions"]["Python"]["python"] = "withheld"
    impact = query(graph, "impact")
    diet["source"]["root"] = full["root"]
    diet["review_snapshot_id"] = full["id"]
    diet["impact"] = query(build(repo, full), "impact", term=diet["contract"]["scope"])
    observations["snapshot"] = snap["id"]
    for check in observations["baseline"]:
        check["snapshot"] = snap["id"]
    report = make_report(snap, repo, runtime_parser().parse_args(list(map(str, review_args))),
                         observations, graph, impact, diet)
    write_json(review_dir / "report.json", report)
    write_json(review_dir / "graph.json", graph)
    (review_dir / "report.html").write_text(render_html(report), encoding="utf-8", newline="\n")
    (review_dir / "report.md").write_text(render_markdown(report), encoding="utf-8", newline="\n")
    write_json(diet_dir / "decisions.json", diet["decisions"])
    for variant in ("original", "reduced", "application"):
        (diet_dir / (variant + ".patch")).write_bytes(diet[variant + "_patch"].encode())


def replay(out, with_report=False):
    out.mkdir(parents=True)
    repo = setup(out)
    session = out / "session"
    cli = argparse.ArgumentParser()
    bc_diet.add_parser(cli.add_subparsers(required=True))
    def diet(*args):
        options = cli.parse_args(["diet", *map(str, args), "--session", str(session)])
        return options.func(options)
    graph_args = []
    if with_report:
        map_dir = out / "map"
        run_cli("map", "--repo", repo, "--out", map_dir)
        graph_args = ["--graph", map_dir / "graph-cache.json"]
    diet("capture", "--repo", repo, "--contract", out / "contract.json", *graph_args)
    proposal = out / "proposal.json"
    # All three checks pass for this narrower guard, which misses -2.
    narrow = REDUCED.replace("< 1", "in (-1, 0)")
    delta = patch(out, "inline.patch", ORIGINAL, narrow)
    write_json(proposal, {"verdict": "try", "patch_sha256": hashlib.sha256(delta.read_bytes()).hexdigest(),
                          "purpose": "Give the validation branch its own private entry point.",
                          "reduction": "Check only −1 and zero.",
                          "challenger": "checkout.py calls total; its signature, calculation and error must survive.",
                          "requirements": ["invalid", "negative", "public"]})
    selected = diet("propose", "--proposal", proposal, "--patch", delta)
    flagged = diet("flag", "--snapshot", selected["selected_snapshot"],
                   "--requirement", "negative", "--reason", "The guard lists −1 and zero. No check covers charge(−2).")
    if flagged["selection_status"] != "unverified":
        raise RuntimeError("expected a blocked selection")
    delta = patch(out, "remove-guard.patch", narrow, BASE)
    write_json(proposal, {"verdict": "try", "patch_sha256": hashlib.sha256(delta.read_bytes()).hexdigest(),
                          "purpose": "Reject nonpositive quantities.", "reduction": "Remove the guard.",
                          "challenger": "Exercise the documented ValueError through the public caller.",
                          "requirements": ["invalid", "negative"]})
    challenged = diet("propose", "--proposal", proposal, "--patch", delta)
    delta = patch(out, "preserve-guard.patch", narrow, REDUCED)
    write_json(proposal, {"verdict": "try", "patch_sha256": hashlib.sha256(delta.read_bytes()).hexdigest(),
                          "purpose": "Reject every nonpositive quantity.",
                          "reduction": "Restore the original range check inline.",
                          "challenger": "Keep the original condition and error message.",
                          "requirements": ["invalid", "negative", "public"]})
    resolution = out / "resolution.json"
    write_json(resolution, {
        "parent_snapshot": challenged["selected_snapshot"],
        "journal_revision": challenged["journal_revision"],
        "patch_sha256": hashlib.sha256(delta.read_bytes()).hexdigest(),
        "review_context_sha256": challenged["review_context_sha256"],
        "evidence": {flagged["flags"][0]["id"]: "The original quantity < 1 guard covers −2 and every negative integer."},
    })
    result = diet("propose", "--proposal", proposal, "--patch", delta, "--resolution", resolution)
    if [d["status"] for d in result["decisions"]] != ["accepted", "rejected", "accepted"]:
        raise RuntimeError("unexpected decisions; inspect " + str(session / "comparison.json"))
    if with_report:
        result = diet("show", "--compare-structure")
        report_dir = out / "report"
        review = ["review", "--repo", repo, "--diff", "--out", report_dir,
                  "--diet-result", session / "comparison.json", "--diet-session", session]
        captured = run_cli(*review)
        observations = json.loads((ROOT / "examples/review/observation.json").read_bytes())
        observations["snapshot"] = captured["snapshot"]
        observations["baseline"] = []
        for check in ("public", "invalid", "negative"):
            argv = [sys.executable, "-I", "-B", "../check.py", check]
            subprocess.run(argv, cwd=repo, check=True)
            observations["baseline"].append(dict(command="python3 -I -B ../check.py " + check,
                                                 status="passed", result="Exit 0", snapshot=captured["snapshot"]))
        write_json(out / "observations.json", observations)
        run_cli(*review, "--observations", out / "observations.json")
        publish_example(out, repo, review, observations, json.loads((session / "comparison.json").read_bytes()))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new directory outside the project")
    parser.add_argument("--report", action="store_true", help="also build the local review and portable examples under OUT/publish")
    args = parser.parse_args()
    path = args.out.resolve()
    replay(path, args.report)
    print(path / "report" / "report.html" if args.report else path / "session" / "comparison.json")
