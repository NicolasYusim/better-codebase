#!/usr/bin/env python3
"""Install through the provisioned Skills CLI, then exercise the host discovery paths."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOSTS = {"codex": ".agents/skills", "claude-code": ".claude/skills",
         "mistral-vibe": ".vibe/skills", "antigravity": ".agents/skills",
         "antigravity-cli": ".agents/skills"}


def run(command, cwd, env):
    process = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    if process.returncode:
        raise RuntimeError(f"{command[0]} exited {process.returncode}\n{process.stdout}\n{process.stderr}")
    return process.stdout


def verify_files(source, installed, project):
    license_file = installed / "LICENSE"
    if (license_file.is_symlink() or not license_file.is_file()
            or license_file.read_bytes() != (ROOT / "LICENSE").read_bytes()):
        raise RuntimeError(f"standalone skill is missing its complete license: {installed.name}")
    count = 0
    for file in source.rglob("*"):
        if not file.is_file() or "__pycache__" in file.parts or file.suffix in {".pyc", ".pyo"}:
            continue
        deployed = installed / file.relative_to(source)
        if not deployed.resolve().is_relative_to(project):
            raise RuntimeError(f"installed file links outside the disposable project: {deployed}")
        if not deployed.is_file() or deployed.read_bytes() != file.read_bytes():
            raise RuntimeError(f"installed file missing or different: {deployed}")
        count += 1
    return count


def smoke(cli, node):
    repo_skills = ROOT / "skills"
    expected = {p.parent.name for p in repo_skills.glob("*/SKILL.md")}
    if len(expected) != 8:
        raise RuntimeError(f"expected to install eight skills, found {sorted(expected)}")
    with tempfile.TemporaryDirectory(prefix="bc-skills-install-") as temporary:
        area = Path(temporary).resolve()
        project, profile, fixture = area / "project ✓ with spaces", area / "test profile", area / "source ✓"
        for directory in (project, profile, fixture):
            directory.mkdir()
        # A child-only profile also isolates host-specific fallbacks on Windows.
        keep = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "LANG", "LC_ALL",
                "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"}
        env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        env.update(HOME=str(profile), USERPROFILE=str(profile), APPDATA=str(profile / "roaming"),
                   LOCALAPPDATA=str(profile / "local"), XDG_CONFIG_HOME=str(profile / "config"),
                   XDG_CACHE_HOME=str(profile / "cache"), VIBE_HOME=str(profile / ".vibe"),
                   TMPDIR=str(area), TEMP=str(area), TMP=str(area), DO_NOT_TRACK="1",
                   DISABLE_TELEMETRY="1", NO_COLOR="1", PYTHONUTF8="1", GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        skills = [node, str(cli)]
        version = run([*skills, "--version"], project, env).strip()
        node_version = run([node, "--version"], project, env).strip()
        run(["git", "init", "--quiet", str(project)], area, env)
        run(["git", "init", "--quiet", str(fixture)], area, env)
        (fixture / "price.py").write_text("def price(q):\n    return q * 2\n", encoding="utf-8")
        (fixture / "checkout.py").write_text("from price import price\n\ndef charge(q):\n    return price(q)\n",
                                            encoding="utf-8")
        run([*skills, "add", str(ROOT), "--agent", *HOSTS, "--skill", "*", "--copy", "--yes"], project, env)
        listed = json.loads(run([*skills, "list", "--json"], project, env))
        if expected != {item["name"] for item in listed if item["scope"] == "project"}:
            raise RuntimeError("Skills CLI discovery differs from the source skill set")
        destinations = {}
        for host, directory in HOSTS.items():
            target = project / directory
            if expected != {p.parent.name for p in target.glob("*/SKILL.md")}:
                raise RuntimeError(f"{host} discovery directory is missing installed skills")
            files = sum(verify_files(repo_skills / name, target / name, project) for name in expected)
            if directory not in destinations:
                # Vibe's launcher path can be a link to the canonical Antigravity
                # installation. Exercise both paths from an unrelated directory.
                runtime = target / "better-codebase" / "runtime" / "bc.py"
                result = json.loads(run([sys.executable, "-I", "-B", str(runtime), "map",
                                         "--repo", str(fixture), "--out", str(area / ("graph ✓ " + host))], area, env))
                report = json.loads(Path(result["report"]).read_bytes())
                graph = report["graph"]
                nodes = {n["id"]: n for n in graph["nodes"]}
                if (not Path(result["html"]).is_file() or graph["producer"] != "Better Codebase"
                        or graph["status"] != "ready" or not any(
                            e["relation"] == "calls" and nodes[e["source"]]["path"] == "checkout.py"
                            and nodes[e["target"]]["path"] == "price.py" for e in graph["edges"])):
                    raise RuntimeError(f"installed runtime via {directory} failed the cross-file map smoke")
                destinations[directory] = {"skills": len(expected), "verified_files": files,
                                           "nodes": len(nodes), "edges": len(graph["edges"])}
        single_project = area / "single skill"
        single_project.mkdir()
        single_name = "better-testing"
        run(["git", "init", "--quiet", str(single_project)], area, env)
        run([*skills, "add", str(ROOT), "--agent", "codex", "--skill", single_name, "--copy", "--yes"],
            single_project, env)
        single_target = single_project / ".agents/skills"
        if {p.parent.name for p in single_target.glob("*/SKILL.md")} != {single_name}:
            raise RuntimeError("the single-skill installation differs from the requested selection")
        single_files = verify_files(repo_skills / single_name, single_target / single_name, single_project)
        print(json.dumps({"skills_cli": version, "node": node_version, "hosts": HOSTS,
                          "standalone": {"skill": single_name, "verified_files": single_files},
                          "destinations": destinations}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-cli", required=True, type=Path,
                        help="absolute path to the provisioned skills/bin/cli.mjs entry point")
    parser.add_argument("--node", default=shutil.which("node"), help="Node.js executable (default: node on PATH)")
    args = parser.parse_args()
    if not args.node:
        parser.error("Node.js was not found on PATH")
    smoke(args.skills_cli.resolve(strict=True), args.node)
