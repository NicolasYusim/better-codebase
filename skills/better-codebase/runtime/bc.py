#!/usr/bin/env python3
"""Command-line entry point distributed inside the orchestrator skill."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
# In isolated Python mode the installed entry point's directory is omitted.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bc_core import VERSION, atomic_text, external_dir, snapshot
from bc_review import make_report, recheck, validate_report


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def review(args):
    from bc_graph import build, query
    from bc_render import render_html, render_markdown

    with tempfile.TemporaryDirectory(prefix="bc-source-") as temp:
        snap = snapshot(args.repo, args.scope, args.base, commit=args.commit, exclude=args.exclude,
                        diff=args.diff, materialize=temp if args.commit else None)
        root = Path(temp if args.commit else snap["root"])
        output = external_dir(args.out, snap["root"]) if args.out else None
        graph = build(root, snap, output, mode=args.graph, timeout=args.timeout)
        if graph["status"] == "disabled":
            impact = dict(nodes=[], edges=[], truncated=False, traversal="not_run", limitations=[
                "Impact traversal skipped; inspect changed paths and consumers directly."])
        else:
            impact = query(graph, "impact", "", limit=40)
        diet = load(args.diet_result) if args.diet_result else None
        if diet is not None:
            if not isinstance(diet, dict) or not all(key in diet for key in (
                "original_patch", "reduced_patch", "original_snapshot", "selected_snapshot", "decisions")):
                raise ValueError("expected a Diff Diet show result")
            source = diet.get("source")
            if not isinstance(source, dict) or Path(source.get("root", "")).resolve() != Path(snap["root"]):
                raise ValueError("Diff Diet result belongs to another worktree")
            if (args.commit or diet.get("base") != snap["base"] or diet.get("review_snapshot_id") !=
                    snapshot(args.repo, base=diet.get("base"))["id"]):
                raise ValueError("Diff Diet capture differs from the reviewed bytes; use its original report or recapture")
        report = make_report(snap, root, args, load(args.observations) if args.observations else None,
                             graph, impact, diet)
        if not args.commit and snap["id"] != snapshot(args.repo, args.scope, args.base, exclude=args.exclude,
                                                      diff=args.diff)["id"]:
            raise ValueError("repository changed during review; repeat on the current bytes")
        if output:
            atomic_text(output / "report.md", render_markdown(report))
            atomic_text(output / "report.html", render_html(report))
            atomic_text(output / "report.json", json.dumps(report, indent=2, ensure_ascii=True) + "\n")
            return dict(snapshot=snap["id"], graph=graph["status"], findings=len(report["findings"]),
                        routing=report["routing"], selected=len(snap["selected"]), changed=len(snap["changed"]),
                        traversal=impact["traversal"], bounds_hit=impact.get("bounds_hit", []),
                        limitations=len(report["limitations"]) + len(report["impact"]["limitations"]),
                        report=str(output / "report.json"), html=str(output / "report.html"))
        return report


def saved_query(args):
    from bc_graph import query
    report = load(args.report)
    validate_report(report)
    return query(report["graph"], args.operation, args.term, target=args.target, limit=args.limit)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("review", "map"):
        p = commands.add_parser(name, help="capture evidence and render a report" if name == "review"
                                else "build or refresh the local code graph")
        p.add_argument("--repo", required=True, help="Git worktree")
        p.add_argument("--scope", action="append", help="literal repository-relative file or directory")
        p.add_argument("--exclude", action="append", help="omit this literal path and descendants")
        p.add_argument("--base", help="comparison commit; defaults to HEAD (parent for --commit)")
        p.add_argument("--commit", help="read an immutable commit instead of working bytes")
        p.add_argument("--diff", action="store_true", help="focus on changed paths within scope")
        p.add_argument("--out", help="external directory for report.json, report.md, report.html and graph cache")
        p.add_argument("--depth", choices=["quick", "full"], default="quick")
        p.add_argument("--owner", action="append", default=[], metavar="DOMAIN=REASON")
        p.add_argument("--tool", action="append", default=[], help="tool available to the host")
        p.add_argument("--check", action="append", default=[], help="available check, without claiming execution")
        p.add_argument("--observations", help="snapshot-bound JSON from the reviewing host")
        p.add_argument("--diet-result", help="JSON returned by diet show")
        p.add_argument("--timeout", type=int, default=90, help="graph backend timeout in seconds")
        if name == "review":
            p.add_argument("--action", choices=["review", "plan"], default="review")
            p.add_argument("--graph", choices=["auto", "off", "build"], default="auto")
        else:
            p.set_defaults(graph="build", action="map")
        p.set_defaults(func=review)
    p = commands.add_parser("query", help="inspect a bounded subgraph from a saved snapshot")
    p.add_argument("--report", required=True)
    p.add_argument("--operation", required=True, choices=["find","dependencies","callers","references","path","impact"])
    p.add_argument("--term", default="")
    p.add_argument("--target")
    p.add_argument("--limit", type=int, default=40)
    p.set_defaults(func=saved_query)
    p = commands.add_parser("recheck", help="compare earlier evidence with the current working tree before editing")
    p.add_argument("--repo", required=True)
    p.add_argument("--report", required=True)
    p.set_defaults(func=lambda args: recheck(load(args.report), args.repo))
    from bc_diet import add_parser
    add_parser(commands)
    return cli


def main():
    cli = parser()
    args = cli.parse_args()
    try:
        result = args.func(args)
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        cli.exit(2, f"better-codebase: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
