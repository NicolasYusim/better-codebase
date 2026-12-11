#!/usr/bin/env python3
"""Validate, install and exercise this checkout with the real Google Antigravity CLI."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run(argv, cwd, env):
    return subprocess.run(argv, cwd=cwd, env=env, check=True, capture_output=True,
                          stdin=subprocess.DEVNULL, text=True, timeout=120).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agy", default="agy", help="Antigravity CLI executable")
    args = parser.parse_args()
    binary = shutil.which(args.agy)
    if not binary:
        parser.error(f"Antigravity CLI executable not found: {args.agy}")
    binary = str(Path(binary).resolve())
    manifest = json.loads((ROOT / "plugin.json").read_bytes())
    expected = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
    with tempfile.TemporaryDirectory(prefix="bc-antigravity-install-") as tmp:
        area = Path(tmp).resolve()
        home, project = area / "CLI profile ✓", area / "project with spaces"
        home.mkdir()
        project.mkdir()
        # Limit configuration, credential, and Git discovery to the disposable profile.
        env = {k: v for k, v in os.environ.items() if k.upper() in
               {"PATH", "SYSTEMROOT", "PATHEXT", "WINDIR", "COMSPEC", "LANG", "LC_ALL"}}
        env.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home/"config"),
                   XDG_CACHE_HOME=str(home/"cache"), XDG_DATA_HOME=str(home/"data"),
                   APPDATA=str(home/"AppData/Roaming"), LOCALAPPDATA=str(home/"AppData/Local"),
                   TMPDIR=str(area), TEMP=str(area), TMP=str(area), PYTHONDONTWRITEBYTECODE="1",
                   GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", AGY_CLI_DISABLE_AUTO_UPDATE="true")
        cli = run([binary, "--version"], project, env).strip()
        check = json.loads(run([binary, "plugin", "validate", str(ROOT), "--json"], project, env))
        if (check["manifest"] != "plugin.json" or check["name"] != manifest["name"]
                or check["components"]["skills"] != len(expected) or not check.get("agentPluginsSpec")
                or any(f["severity"] == "error" for f in check.get("findings", []))):
            raise RuntimeError(f"native validation failed: {check}")
        run([binary, "plugin", "install", str(ROOT)], project, env)
        catalog = json.loads(run([binary, "plugin", "list", "--json"], project, env))
        if len(catalog) != 1:
            raise RuntimeError(f"expected one plugin in the temporary profile, got {len(catalog)}")
        item = catalog[0]
        installed = Path(item["path"]).resolve()
        if (not item["enabled"] or item["name"] != manifest["name"] or item["version"] != manifest["version"]
                or set(item["skills"]) != expected or not installed.is_relative_to(home)):
            raise RuntimeError(f"unexpected native installation: {item}")
        run(["git", "init", "--quiet"], project, env)
        (project / "billing.py").write_text("def price(q):\n    return q * 2\n", encoding="utf-8")
        out = area / "offline report"
        runtime = installed / "skills/better-codebase/runtime/bc.py"
        run([sys.executable, str(runtime), "map", "--repo", str(project), "--out", str(out)], project, env)
        report = json.loads((out / "report.json").read_bytes())
        graph = report["graph"]
        if (report["tool_version"] != item["version"] or graph["status"] != "ready"
                or graph["producer"] != "Better Codebase" or not graph["edges"]
                or not (out / "report.html").is_file()):
            raise RuntimeError("installed runtime did not generate the expected graph and report")
        print(json.dumps({"agy": cli, "plugin": item["name"], "version": item["version"],
                          "manifest": check["manifest"], "skills": sorted(item["skills"]),
                          "validation_warnings": [f for f in check["findings"] if f["severity"] == "warning"],
                          "graph": graph["status"], "nodes": len(graph["nodes"]),
                          "edges": len(graph["edges"]), "html": True}, indent=2))


if __name__ == "__main__":
    main()
