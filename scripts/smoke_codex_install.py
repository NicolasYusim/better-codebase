#!/usr/bin/env python3
"""Install this local marketplace into a disposable Codex home and exercise its shipped files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="bc-install-") as temp:
        area = Path(temp).resolve()
        config = area / "Codex profile ✓"
        project = area / "sample project ✓"
        config.mkdir()
        project.mkdir()
        env = {**os.environ, "CODEX_HOME": str(config)}
        def run(*args):
            return subprocess.check_output(args, cwd=area, env=env, text=True, encoding="utf-8", timeout=90)
        print(run("codex", "--version").strip())
        run("git", "init", "--quiet", str(project))
        (project / "price.py").write_text("def total(q): return q * 2\n", encoding="utf-8")
        run("codex", "plugin", "marketplace", "add", str(ROOT), "--json")
        installed = json.loads(run("codex", "plugin", "add", "better-codebase@better-codebase", "--json"))
        catalog = json.loads(run("codex", "plugin", "list", "--json"))
        if not any(p["pluginId"] == installed["pluginId"] and p["enabled"] for p in catalog["installed"]):
            raise RuntimeError("installed plugin missing from Codex discovery")
        skills = Path(installed["installedPath"]) / "skills"
        wanted = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
        if wanted != {p.parent.name for p in skills.glob("*/SKILL.md")}:
            raise RuntimeError("installed specialist set differs from source")
        runtime = skills / "better-codebase" / "runtime" / "bc.py"
        version = run(sys.executable, "-I", str(runtime), "--version").strip()
        if version != installed["version"]:
            raise RuntimeError("runtime and marketplace version disagree")
        result = json.loads(run(sys.executable, str(runtime), "map", "--repo", str(project),
                                "--out", str(area / "result ✓")))
        graph = json.loads(Path(result["report"]).read_bytes())["graph"]
        if (not Path(result["html"]).is_file() or graph["status"] != "ready" or
                graph["producer"] != "Better Codebase" or not graph["edges"]):
            raise RuntimeError("installed source analyzer and report could not run")
        print(f"{version}: {len(wanted)} skills discovered; installed source analyzer built a graph and rendered HTML")


if __name__ == "__main__":
    main()
