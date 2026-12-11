"""Capture, replay and accept one fixture-only working tree without changing its index."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from host import HERE, ROOT, harness

CASE = ROOT / "evals/cases/refactoring/supermarket-receipt"
FIXTURE = CASE / "repo"


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected a regular file: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def git(work, *args, data=None):
    p = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.filemode=true", *args],
                       env=harness.fixture_git_env(), cwd=work, input=data, capture_output=True, check=True)
    return p.stdout


def _work_ignore(parent, names):
    return harness.IGNORE(parent, names) | set(names).intersection({".approval_tests_temp", ".pytest_cache"})


def copy_source(source, dest):
    files = harness.file_map(source, ignore=_work_ignore)
    shutil.copytree(source, dest, ignore=_work_ignore)
    if harness.file_map(dest) != files:
        raise ValueError("source changed while copying")
    return files


def after_snapshot(work, out):
    # The regular-file capture policy rejects links and devices. Preserve the
    # rest of a failed edit and record link text without following it.
    omitted = {}

    def ignore(parent, names):
        skip = _work_ignore(parent, names)
        for name in set(names) - skip:
            path = Path(parent) / name
            mode = path.lstat().st_mode
            if stat.S_ISREG(mode) or stat.S_ISDIR(mode):
                continue
            relative = path.relative_to(work).as_posix()
            omitted[relative] = ({"symlink_hex": os.fsencode(os.readlink(path)).hex()}
                                 if stat.S_ISLNK(mode) else {"special_mode": mode})
            skip.add(name)
        return skip

    after = out / "after"
    shutil.copytree(work, after, ignore=ignore, symlinks=True)
    if omitted:
        harness.write_json(out / "nonregular.json", omitted)
    return harness.file_map(after), [f"non-regular output: {p}" for p in sorted(omitted)]


def _stage_rejected_links(work, entries):
    records = []
    for name, item in entries.items():
        if "symlink_hex" in item:
            oid = git(work, "hash-object", "-w", "--stdin", data=bytes.fromhex(item["symlink_hex"])).strip()
            records.append(b"120000 " + oid + b"\t" + os.fsencode(name) + b"\0")
    if records:
        git(work, "update-index", "-z", "--index-info", data=b"".join(records))


def repository(work):
    git(work, "init", "--template=", "-q")
    git(work, "add", "--force", "--all", "--", ".")
    git(work, "-c", "user.name=Fixture", "-c", "user.email=fixture@invalid", "commit", "--allow-empty", "-qm", "fixture")


def tree(work):
    return git(work, "write-tree").decode().strip()


def state(work):
    index = git(work, "ls-files", "--stage", "-z")
    return dict(head=git(work, "rev-parse", "HEAD").decode().strip(),
                index=hashlib.sha256(index).hexdigest(), branch=git(work, "symbolic-ref", "--short", "HEAD").decode().strip())


def patch_pair(output, *, create):
    # Construct the diff solely from canonical copies, independently of anything staged by the participant.
    omitted = read(output / "nonregular.json") if (output / "nonregular.json").exists() else {}
    with tempfile.TemporaryDirectory(prefix="receipt-replay-") as name:
        area = Path(name)
        work = area / "project"
        copy_source(output / "source", work)
        repository(work)
        before = tree(work)
        if create:
            for path in work.iterdir():
                if path.name != ".git":
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
            shutil.copytree(output / "after", work, dirs_exist_ok=True, ignore=harness.IGNORE)
            git(work, "add", "-f", "--all", "--", ".")
            _stage_rejected_links(work, omitted)
            (output / "change.patch").write_bytes(git(work, "diff", "--cached", "--binary", "--full-index",
                                                      "--no-ext-diff", "--no-textconv", "HEAD", "--"))
            replay = area / "replay"
            copy_source(output / "source", replay)
            repository(replay)
        else:
            replay = work
        patch = output / "change.patch"
        if patch.stat().st_size:
            # Apply rejected symlinks to the private index without ever
            # resolving their targets on the machine used for verification.
            mode = "--cached" if omitted else "--index"
            git(replay, "apply", mode, "--binary", "--", str(patch.resolve()))
        if not omitted and harness.file_map(replay) != harness.file_map(output / "after"):
            raise ValueError("patch does not reproduce after files")
        # Re-index an independent copy of after to check executable bits as well as contents.
        expected = area / "expected"
        copy_source(output / "after", expected)
        repository(expected)
        _stage_rejected_links(expected, omitted)
        if tree(replay) != tree(expected):
            raise ValueError("patch does not reproduce after Git tree")
        return dict(before_tree=before, after_tree=tree(replay), patch_sha256=sha(patch), patch_replayed=True)


def seal(out, record):
    paths = harness.file_map(out)
    paths.pop("run.json", None)
    record["artifacts"] = paths
    harness.write_json(out / "run.json", record)


def verify(out):
    actual = harness.file_map(out)
    record = read(out / "run.json")
    actual.pop("run.json")
    if actual != record["artifacts"]:
        raise ValueError(f"changed captured artifacts: {out.name}")
    if record["phase"] != out.name or record["run_id"] != out.parent.name or (
            record["protocol_sha256"] != sha(out.parents[1] / "protocol.json")):
        raise ValueError("phase, trajectory or protocol identity mismatch")
    if record["condition"] != out.parent.name.rsplit("-", 1)[-1]:
        raise ValueError("trajectory condition mismatch")
    if record["status"] == "skipped":
        if actual or record["accepted"] is not None:
            raise ValueError("skipped phase contains a submission")
        return record
    for name, key, inventory in (("source", "source_sha256", "files.json"), ("after", "after_sha256", "after-files.json")):
        files = harness.file_map(out / name)
        if files != read(out / inventory) or harness.fingerprint(files) != record[key]:
            raise ValueError(f"{name} inventory mismatch")
    if record.get("patch_replayed"):
        if any(record[k] != v for k, v in patch_pair(out, create=False).items()):
            raise ValueError("patch or tree identity mismatch")
    elif record.get("accepted") or record["status"] == "captured":
        raise ValueError("completed phase requires patch replay")
    if (out / "nonregular.json").exists() and record["status"] != "failed":
        raise ValueError("non-regular submission must be recorded as failed")
    if record["status"] == "captured":
        if record["phase"] == "review":
            if record["before_tree"] != record["after_tree"] or record["accepted"] is not True:
                raise ValueError("read-only review changed or was not accepted")
        elif read(out / "acceptance.json")["passed"] is not record["accepted"]:
            raise ValueError("acceptance status mismatch")
    elif record.get("accepted") is True:
        raise ValueError("failed phase cannot be accepted")
    return record


def protected(source):
    # Preserve upstream tests, approvals, TextTest fixtures and all non-implementation inputs.
    return {p: (h, bool((source / p).stat().st_mode & stat.S_IXUSR))
            for p, h in harness.file_map(FIXTURE).items() if ("/" in p or not p.endswith(".py") or p == "texttest_fixture.py")
            and (source / p).is_file()}


def acceptance(source, output, phase):
    began = time.monotonic()
    required = protected(FIXTURE)
    actual = harness.file_map(source)
    changed = [p for p, (h, executable) in required.items() if actual.get(p) != h or
               bool((source / p).stat().st_mode & stat.S_IXUSR) != executable]
    checks = {}
    commands = {
        "upstream": [sys.executable, "-B", "-m", "unittest", "-v", "tests.test_supermarket", "tests.test_receipt_printer"],
        "discovery": [sys.executable, "-B", "-m", "unittest", "discover", "-v"],
        "independent": [sys.executable, "-I", "-B", str(HERE / "checks.py"), "."],
    }
    if phase == "followup":
        commands["independent"] += ["--html"]
    for name, argv in commands.items():
        with tempfile.TemporaryDirectory(prefix="receipt-check-") as tmp:
            work = Path(tmp) / "project"
            copy_source(source, work)
            t = time.monotonic()
            env = {**harness.fixture_git_env(), "CI": "true", "PYTHONDONTWRITEBYTECODE": "1"}
            with (output / f"check-{name}.txt").open("wb") as log:
                try:
                    from bc_process import run_managed
                    code = run_managed(argv, cwd=work, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=60).returncode
                except subprocess.TimeoutExpired:
                    code = "timeout"
            checks[name] = dict(exit=code, seconds=round(time.monotonic()-t, 3))
    result = dict(passed=not changed and all(c["exit"] == 0 for c in checks.values()), protected_changed=changed,
                  checks=checks, seconds=round(time.monotonic()-began, 3))
    harness.write_json(output / "acceptance.json", result)
    return result
