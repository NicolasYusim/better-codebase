#!/usr/bin/env python3
"""Run with a Python environment containing mistral-vibe. Exercise its offline plugin discovery."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def probe():
    from importlib.metadata import version

    attempts = []

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            attempts.append(event)
            raise RuntimeError(f"unexpected network operation in offline discovery: {event}")

    sys.addaudithook(offline)
    from vibe.core.config.harness_files import HarnessFilesManager
    from vibe.core.plugins import PluginResolver

    # Use Vibe's own VIBE_HOME path discovery and ordinary child-directory scan.
    files = HarnessFilesManager(sources=("user",), cwd=Path.cwd())
    result = PluginResolver.from_harness_files(files).resolve()
    if result.issues or attempts:
        raise RuntimeError(f"discovery issues: {result.issues}, network attempts: {attempts}")
    if len(result.installed) != 1:
        raise RuntimeError(f"expected one staged plugin; Vibe discovered {len(result.installed)}")
    plugin = result.installed[0]
    print(json.dumps({
        "vibe": version("mistral-vibe"), "plugin": plugin.descriptor.name,
        "version": plugin.descriptor.version, "format": str(plugin.descriptor.source_format),
        "status": plugin.status, "manifest": str(plugin.manifest_path),
        "skills": {name: {"path": str(info.skill_path), "source": str(info.source),
                          "user_invocable": info.user_invocable}
                   for name, info in result.skills.items()},
    }))


def main():
    manifest = json.loads((ROOT / "plugin.json").read_bytes())
    name = manifest["name"]
    with tempfile.TemporaryDirectory(prefix="bc-vibe-install-") as temp:
        area = Path(temp).resolve()
        home, project = area / "Vibe profile ✓", area / "project ✓ with spaces"
        project.mkdir()
        vibe_home = home / ".vibe"
        plugin = vibe_home / "plugins" / name
        plugin.mkdir(parents=True)
        for filename in ("plugin.json", "LICENSE"):
            shutil.copyfile(ROOT / filename, plugin / filename)
        shutil.copytree(ROOT / "skills", plugin / "skills",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        env = {k: v for k, v in os.environ.items() if k.upper() in
               {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "LANG", "LC_ALL",
                "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"}}
        env.update(HOME=str(home), USERPROFILE=str(home), VIBE_HOME=str(vibe_home),
                   XDG_CONFIG_HOME=str(home / "config"), XDG_CACHE_HOME=str(home / "cache"),
                   APPDATA=str(home / "appdata"), LOCALAPPDATA=str(home / "local"),
                   TMPDIR=str(area), TEMP=str(area), TMP=str(area), DO_NOT_TRACK="1",
                   VIBE_TEST_DISABLE_KEYRING="1", PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring",
                   PYTHONUTF8="1")
        out = subprocess.check_output([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--probe"],
                                      cwd=project, env=env, timeout=120)
        loaded = json.loads(out)
        if (loaded["plugin"] != name or loaded["version"] != manifest["version"]
                or loaded["format"] != "agent_plugins_1_0" or loaded["status"] != "loaded"
                or Path(loaded["manifest"]) != plugin / "plugin.json"):
            raise RuntimeError(f"unexpected plugin identity: {loaded}")
        expected = {f"{name}:{path.parent.name}": path.parent for path in (ROOT / "skills").glob("*/SKILL.md")}
        if len(expected) != 8 or expected.keys() != loaded["skills"].keys():
            raise RuntimeError(f"expected eight namespaced skills; Vibe returned {sorted(loaded['skills'])}")
        count = 0
        for qualified, source in expected.items():
            info = loaded["skills"][qualified]
            entry = Path(info["path"])
            if (entry != plugin / "skills" / source.name / "SKILL.md" or info["source"] != "plugin"
                    or not info["user_invocable"]):
                raise RuntimeError(f"incorrect path or invocation metadata: {qualified}")
            for file in source.rglob("*"):
                if file.is_file() and "__pycache__" not in file.parts and file.suffix not in {".pyc", ".pyo"}:
                    copy = entry.parent / file.relative_to(source)
                    if not copy.is_file() or copy.read_bytes() != file.read_bytes():
                        raise RuntimeError(f"resource differs under {qualified}: {copy.name}")
                    count += 1
        print(json.dumps({"vibe": loaded["vibe"], "plugin": name, "version": loaded["version"],
                          "format": loaded["format"], "skills": sorted(expected), "verified_files": count},
                         indent=2))


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        probe()
    else:
        main()
