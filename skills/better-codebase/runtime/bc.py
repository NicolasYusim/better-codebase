#!/usr/bin/env python3
"""Command-line entry point distributed inside the orchestrator skill."""
from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
# In isolated Python mode the installed entry point's directory is omitted.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bc_core import VERSION, atomic_text, external_dir, identity, snapshot, uncertain_inventory
from bc_review import ROUTING_SAMPLE, make_report, recheck, routes, validate_report


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def brief(snap, root, args):
    paths = snap["selected"][:ROUTING_SAMPLE]
    limitations = ["No graph traversal. Inspect callers and consumers directly."]
    if snap["omitted"]:
        limitations.append(f"{len(snap['omitted'])} omitted entries. Inspect snapshot.omitted in a full report.")
    if len(paths) < len(snap["selected"]):
        limitations.append(f"Routing sample shows {len(paths)} of {len(snap['selected'])} paths.")
    return dict(snapshot=snap["id"], base=snap["base"], head=snap["head"], overlay=snap["overlay"],
                branch=snap["branch"], selected=len(snap["selected"]), changed=len(snap["changed"]),
                paths=paths, routing=routes(snap, root, "quick", args.owner), graph="disabled",
                traversal="not_run", limitations=limitations)


def matches_capture(root, diet):
    current = snapshot(root, base=diet["base"])
    if uncertain_inventory(current):
        return False
    captured = diet["review_snapshot_id"]
    if current.pop("id") == captured:
        return True
    # All ten shipped 0.2.x digests included the runtime field.
    return any(identity(dict(current, runtime_version=f"0.2.{patch}")) == captured
               for patch in range(10))


def publish(output, report, check_unchanged):
    """Stage complete outputs, serialize writers and restore earlier files on write errors."""
    from bc_graph import cache_text
    from bc_render import render_html, render_markdown
    graph = report["graph"]
    files = {"report.md": render_markdown(report), "report.html": render_html(report),
             "report.json": json.dumps(report, indent=2, ensure_ascii=True) + "\n"}
    if graph["status"] != "disabled" and graph["metrics"].get("mode") != "fallback":
        files["graph-cache.json"] = cache_text(graph)
    lock = output / ".bc-publish"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError("report publication busy or interrupted. Inspect the run or use a fresh --out directory.")
    recovering = False
    try:
        for name in files.keys() | {"graph-cache.json"}:
            path = output / name
            if path.is_symlink() or (path.exists() and (not path.is_file() or name not in files)):
                raise ValueError(f"cannot replace {name} safely. Use a fresh --out directory.")
        for name, text in files.items():
            atomic_text(lock / name, text)
        check_unchanged()
        installed = []
        try:
            for name in files:
                dest = output / name
                backup = lock / (name + ".previous")
                if dest.exists():
                    dest.replace(backup)
                installed.append((dest, backup))
                (lock / name).replace(dest)
        except BaseException:
            recovering = True
            for dest, backup in reversed(installed):
                if backup.exists():
                    backup.replace(dest)
                else:
                    dest.unlink(missing_ok=True)
            recovering = False
            raise
    finally:
        # A successful install can discard all backups. On failed recovery
        # preserve the directory and prevent another writer from using it.
        if not recovering:
            shutil.rmtree(lock)


def review(args):
    if args.python_root and (args.brief or args.graph == "off"):
        raise ValueError("--python-root requires graph extraction")
    if args.exclude and (args.diet_session or args.diet_result):
        # A full comparison can embed arbitrary check output, source hunks and paths.
        raise ValueError("--exclude cannot filter a full Diff Diet comparison; export the scoped review separately")
    if args.brief and (args.depth != "quick" or args.action != "review" or args.graph not in (None, "off")
                       or args.out or args.observations or args.diet_result or args.diet_session or args.tool or args.check):
        raise ValueError("--brief is for quick review only, without graph, reports or evidence inputs")

    with contextlib.ExitStack() as stack:
        # Only a historical tree needs to be materialized outside the checkout.
        temp = stack.enter_context(tempfile.TemporaryDirectory(prefix="bc-source-")) if args.commit else None
        snap = snapshot(args.repo, args.scope, args.base, commit=args.commit, exclude=args.exclude,
                        diff=args.diff, materialize=temp)
        root = Path(temp if args.commit else snap["root"])
        def check_unchanged():
            if not args.commit and snap["id"] != snapshot(args.repo, args.scope, args.base, exclude=args.exclude,
                                                         diff=args.diff)["id"]:
                raise ValueError("repository changed during review; repeat on the current bytes")

        if args.brief:
            summary = brief(snap, root, args)
            check_unchanged()
            return summary
        from bc_graph import build, query
        output = external_dir(args.out, snap["root"]) if args.out else None
        graph = build(root, snap, output, mode=args.graph or "auto", timeout=args.timeout,
                      write_cache=False, python_roots=args.python_root)
        if graph["status"] == "disabled":
            impact = dict(nodes=[], edges=[], truncated=False, traversal="not_run", limitations=[
                "Impact traversal skipped; inspect changed paths and consumers directly."])
        else:
            impact = query(graph, "impact", "", limit=40)
        diet = load(args.diet_result) if args.diet_result else None
        if args.diet_result and not isinstance(diet, dict):
            raise ValueError("expected a Diff Diet show result")
        if args.diet_session:
            from bc_diet import checked_comparison
            diet = stack.enter_context(checked_comparison(args.diet_session, diet))
        if diet is not None:
            if not all(key in diet for key in (
                "original_patch", "reduced_patch", "original_snapshot", "selected_snapshot", "decisions")):
                raise ValueError("expected a Diff Diet show result")
            source = diet.get("source")
            if not isinstance(source, dict) or Path(source.get("root", "")).resolve() != Path(snap["root"]):
                raise ValueError("Diff Diet result belongs to another worktree")
            if args.commit or diet.get("base") != snap["base"] or not matches_capture(args.repo, diet):
                raise ValueError("Diff Diet capture differs from the reviewed bytes; use its original report or recapture")
        report = make_report(snap, root, args, load(args.observations) if args.observations else None,
                             graph, impact, diet)
        if output:
            publish(output, report, check_unchanged)
            provenance = {} if diet is None else dict(diet_source=report["conditions"]["diet_source"],
                                                      journal_revision=diet.get("journal_revision"))
            return dict(**provenance, snapshot=snap["id"], graph=graph["status"], graph_id=graph.get("graph_id"),
                        graph_input_id=graph.get("graph_input_id"), graph_result_id=graph.get("graph_result_id"), findings=len(report["findings"]),
                        routing=report["routing"], selected=len(snap["selected"]), changed=len(snap["changed"]),
                        traversal=impact["traversal"], bounds_hit=impact.get("bounds_hit", []),
                        limitations=len(report["limitations"]) + len(report["impact"]["limitations"]),
                        report=str(output / "report.json"), html=str(output / "report.html"))
        check_unchanged()
        return report


def recheck_saved(args):
    report = load(args.report)
    if args.diet_session:
        from bc_diet import checked_comparison
        if not report.get("diet"):
            raise ValueError("report contains no Diff Diet comparison")
        with checked_comparison(args.diet_session, report["diet"]) as current:
            result = recheck(report, args.repo, args.python_root)
            same = matches_capture(args.repo, current)
            result.update(diet_source="session", journal_revision=current["journal_revision"],
                          review_snapshot=result["freshness"], diet_journal="unchanged",
                          diet_source_freshness="unchanged" if same else "changed",
                          structure_freshness=("unchanged" if current.get("structural_comparison") ==
                                               report["diet"].get("structural_comparison") else "changed"),
                          requires_reinspection=not same or result["requires_reinspection"])
            if not same:
                result.update(freshness="changed_snapshot",
                              instructions="Diff Diet source changed. Recapture and review before applying.")
            return result
    result = recheck(report, args.repo, args.python_root)
    if report["diet"] is not None:
        result.update(diet_source="export", journal_revision=report["diet"].get("journal_revision"))
        result["instructions"] += " Source freshness does not check the Diff Diet journal. Recheck with --diet-session."
    return result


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
        p.add_argument("--diet-result", help="historical comparison JSON exported by diet show")
        p.add_argument("--diet-session", help="read the current Diff Diet session and reject a stale --diet-result")
        p.add_argument("--python-root", action="append", default=[], metavar="DIR",
                       help="additional repository-relative Python import root (repeatable)")
        p.add_argument("--timeout", type=int, default=90, help="graph backend timeout in seconds")
        if name == "review":
            p.add_argument("--action", choices=["review", "plan"], default="review")
            p.add_argument("--graph", choices=["auto", "off", "build"], help="default auto, off for --brief")
            p.add_argument("--brief", action="store_true", help="snapshot and routing only for quick chat reviews")
        else:
            p.set_defaults(graph="build", action="map", brief=False)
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
    p.add_argument("--diet-session", help="also verify the report against the current Diff Diet journal")
    p.add_argument("--python-root", action="append", help="compare with these import roots instead of the saved roots")
    p.set_defaults(func=recheck_saved)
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
