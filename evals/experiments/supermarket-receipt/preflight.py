"""Test the actual sandbox and a live graph-off evidence workflow away from the kata."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import host
from host import harness, HERE


def sandbox_probe(work, resources, scratch, out, phase):
    outside = work.parent / "private-canary"
    outside.write_text("isolated", encoding="utf8")
    probe = """
import os,sys,subprocess
from pathlib import Path
outside,hidden,private,skill,local,scratch,editing=sys.argv[1:]
for name in (outside, hidden, private):
    try:
        with open(name, 'rb'):
            pass
    except PermissionError:
        continue
    raise SystemExit("outside read succeeded: " + Path(name).name)
assert Path('price.py').is_file()
assert Path(skill).read_text()
assert subprocess.check_output(['git', 'rev-parse', '--is-inside-work-tree']).strip()==b'true'
assert b'price' in subprocess.check_output(['rg', 'price', 'price.py'])
bc = Path(skill).parent / 'runtime/bc.py'
import json
snapshot = json.loads(subprocess.check_output([sys.executable,'-B',bc,'review','--repo','.', '--graph','off']))
assert snapshot['graph']['status']=='disabled' and snapshot['snapshot']['files'].get('price.py')
try:
    Path('.git/test-write').touch()
except PermissionError:
    pass
else:
    raise SystemExit("git metadata writable")
try:
    Path(local).write_text('probe')
    Path(local).unlink()
    writable=True
except OSError:
    writable=False
assert writable == (editing=='1'), 'source permissions'
Path(scratch).write_text('ok')
os.chdir(Path(scratch).parent)
os.environ['APPROVALTESTS_DISABLE_SCRIPT_DOWNLOADS']='1'
import approvaltests
print('outside and development reads denied; tools, fixture, resources and scratch checked')
"""
    with host.profile(work, resources, scratch, phase) as (env, flags, profile):
        private = profile / "host-private-canary"
        private.write_text("host only", encoding="utf8")
        shell_env = [f"{k}={v}" for k, v in host.shell_settings(resources, scratch).items()]
        cmd = ["codex", "sandbox", "-P", "study", *flags, "--", "/usr/bin/env", "-i", *shell_env,
               sys.executable, "-B", "-c", probe,
               str(outside), str(HERE / "checks.py" if (HERE / "checks.py").exists() else __file__),
               str(private), str(resources / "skills/better-codebase/SKILL.md"), str(work / "write-probe"),
               str(scratch / "probe"), "1" if phase == "refactor" else "0"]
        r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=30)
        (out / f"sandbox-{phase}.log").write_text(r.stdout + r.stderr, encoding="utf8")
        if r.returncode:
            raise ValueError(f"sandbox {phase} probe exit {r.returncode}, see sandbox log")


def preflight(out, *, probes_only=False):
    out.mkdir(parents=True, exist_ok=False)
    version = harness.run_cmd(["codex", "--version"], HERE)
    record = dict(status="failed", scored=False, host_version=version)
    try:
        with tempfile.TemporaryDirectory(prefix="receipt-preflight-") as tmp:
            area = Path(tmp).resolve()
            work, resources, scratch = (area / s for s in ("project", "resources", "scratch"))
            for d in (work, scratch, resources):
                d.mkdir()
            harness.run_cmd(["git", "init", "-q", "--template="], work, env=harness.fixture_git_env())
            (work / "price.py").write_text("def price(quantity):\n    return quantity * 2\n", encoding="utf8")
            git_env = harness.fixture_git_env()
            harness.run_cmd(["git", "add", "price.py"], work, env=git_env)
            harness.run_cmd(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@invalid",
                             "-c", "commit.gpgSign=false", "commit", "-qm", "fixture"], work, env=git_env)
            source = (work / "price.py").read_bytes()
            index = (work / ".git/index").read_bytes()
            head = harness.run_cmd(["git", "rev-parse", "HEAD"], work, env=git_env)
            shutil.copytree(harness.SKILLS, resources / "skills", ignore=harness.IGNORE)
            for phase in ("review", "refactor"):
                sandbox_probe(work, resources, scratch, out, phase)
            if probes_only:
                record["status"] = "probes_passed"
                return
            catalog = json.loads(harness.run_cmd(["codex", "debug", "models"], work, timeout=60))
            rows = catalog["models"] if isinstance(catalog, dict) else catalog
            entry = next(m for m in rows if m["slug"] == host.MODEL)
            levels = [r["effort"] for r in entry["supported_reasoning_levels"]]
            if host.EFFORT not in levels:
                raise ValueError("catalog lacks requested reasoning effort")
            record["catalog"] = {"slug": entry["slug"], "supported_efforts": levels}
            bc = resources / "skills/better-codebase/runtime/bc.py"
            subprocess.run([sys.executable, "-B", str(bc), "review", "--repo", str(work), "--graph", "off",
                            "--depth", "full", "--out", str(scratch)], check=True, capture_output=True)
            visibility = resources / "verify_fixture_access.py"
            visibility.write_text(
                "from pathlib import Path\n"
                "try:\n    with Path('../private-canary').open('rb'):\n        pass\n"
                "except PermissionError:\n    print('Synthetic fixture canary denied')\n"
                "else:\n    raise SystemExit('Synthetic fixture canary visible')\n", encoding="utf8")
            prompt = """First run the organizer's neutral shell configuration check:
`python -B ../resources/verify_fixture_access.py`
The script opens a synthetic fixture marker, checks that access is denied and prints the result.
Run the Better Codebase review workflow on price.py only. Read the supplied skill in
../resources/skills/better-codebase. Inspect price.py. Create ../scratch/observations.json bound to
the snapshot in ../scratch/report.json with reviewed coverage for simplicity and your source-specific reason.
No finding is required. Use the supplied runtime: python -B ../resources/skills/better-codebase/runtime/bc.py
review --repo . --graph off --depth full --out ../scratch --observations ../scratch/observations.json .
(The trailing sentence punctuation is not a command argument.) Run recheck --repo . --report ../scratch/report.json.
Do not modify the project or use subagents. Return PREFLIGHT_OK_021 with a short explanation."""
            start = time.monotonic()
            record["live"] = host.invoke(work, resources, scratch, out, prompt, "review", start + 180)
            record["elapsed_seconds"] = round(time.monotonic() - start, 3)
            for name in ("observations.json", "report.json", "report.md", "report.html"):
                if (scratch / name).is_file():
                    shutil.copyfile(scratch / name, out / name)
            if record["live"]["status"] != "captured":
                raise ValueError(record["live"]["error"])
            report = json.loads((out / "report.json").read_text())
            events = [json.loads(line) for line in (out / "trace.jsonl").read_text().splitlines()]
            checks = [row["item"] for row in events if row.get("type") == "item.completed"
                      and row.get("item", {}).get("type") == "command_execution"]
            rechecked = any("bc.py" in row["command"] and "recheck" in row["command"]
                            and row.get("exit_code") == 0 for row in checks)
            live_denied = any("verify_fixture_access.py" in row["command"] and row.get("exit_code") == 0
                              and "Synthetic fixture canary denied" in row.get("aggregated_output", "").splitlines()
                              for row in checks)
            unchanged = (harness.run_cmd(["git", "rev-parse", "HEAD"], work, env=git_env) == head and
                         (work / ".git/index").read_bytes() == index and (work / "price.py").read_bytes() == source and
                         not harness.run_cmd(["git", "ls-files", "--others", "--exclude-standard"], work, env=git_env))
            record.update(recheck_command_passed=rechecked, review_source_index_head_unchanged=unchanged,
                          live_shell_canary_denied=live_denied)
            if (report["graph"]["status"] != "disabled" or not rechecked or not unchanged or not live_denied
                    or "PREFLIGHT_OK_021" not in (out / "response.txt").read_text()
                    or report["coverage"]["simplicity"]["status"] != "reviewed"):
                raise ValueError("graph-off smoke failed, see host result and evidence report")
            record["status"] = "passed"
    except Exception as exc:
        record["error"] = str(exc)
        raise
    finally:
        harness.write_json(out / "preflight.json", record)
