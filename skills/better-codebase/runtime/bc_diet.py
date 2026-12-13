"""Reversible Diff Diet sessions. Only 'apply' writes into the source checkout."""

import contextlib
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from bc_process import run_managed


def _git(cwd, *args, data=None, store=None, ok=(0,), literal=True):
    # Keep Git state, optional index locks, hooks and caller-specific overrides out.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_LITERAL_PATHSPECS="1" if literal else "0",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0")
    if args and args[0] == "apply":
        env["GIT_CEILING_DIRECTORIES"] = str(Path(cwd).parent)
    prefix = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false",
              "-c", "core.autocrlf=false"]
    if "--exclude-standard" in args or "check-ignore" in args:
        # Match the user's effective ignore file without enabling unrelated global Git settings.
        from bc_core import git_env
        location = [a for a in args if a.startswith("--git-dir=")] if "check-ignore" in args else []
        config = subprocess.run(["git", "-C", str(cwd), *location, "config", "--path", "--get", "core.excludesFile"],
                                env=git_env(), capture_output=True)
        if config.returncode == 0:
            prefix += ["-c", "core.excludesFile=" + os.fsdecode(config.stdout.removesuffix(b"\n"))]
        elif config.returncode != 1:
            raise ValueError("cannot determine Git excludes file")
    if store is not None:
        prefix += ["--git-dir", str(store)]
    proc = subprocess.run(prefix + list(args), input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=cwd, env=env)
    if proc.returncode not in ok:
        raise ValueError(proc.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return proc.stdout


def _names(raw):
    return [os.fsdecode(item) for item in raw.split(b"\0") if item]


def _path(value):
    if (not isinstance(value, str) or not value or "\0" in value or "\\" in value
            or PureWindowsPath(value).drive or PurePosixPath(value).is_absolute()
            or any(part in {"", ".", "..", ".git"} for part in value.lower().split("/"))):
        raise ValueError(f"expected literal relative file path: {value!r}")
    return value


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    return isinstance(value, list) and all(_text(s) for s in value)


def _read(file):
    with Path(file).open(encoding="utf-8") as stream:
        return json.load(stream)


def _put(file, data):
    stream = tempfile.NamedTemporaryFile(dir=file.parent, delete=False)
    name = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        name.replace(file)
    finally:
        name.unlink(missing_ok=True)


def _json(file, value):
    _put(file, (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode())


def _contract(file, repo, session):
    if file.resolve().is_relative_to(repo):
        raise ValueError("keep the independent acceptance contract and check assets outside the checkout")
    contract = _read(file)
    if not isinstance(contract, dict) or not all(_text(contract.get(k)) for k in ("task", "intended_behavior")):
        raise ValueError("contract requires task and intended_behavior")
    if not _strings(contract.get("scope")) or not contract["scope"]:
        raise ValueError("scope must list the exact files open to reduction")
    for key in ("scope", "protected", "consumers", "assets"):
        values = contract.get(key, [])
        if not _strings(values) or len(values) != len(set(values)):
            raise ValueError(f"invalid {key} paths")
        for name in values:
            _path(name)
    if not _strings(contract.get("limitations", [])):
        raise ValueError("invalid limitations")
    for key in ("criteria", "contracts"):
        values = contract.get(key)
        if not isinstance(values, dict) or any(not _text(k) or not _text(v) for k, v in values.items()):
            raise ValueError(f"{key} must map requirement IDs to descriptions")
    criteria, contracts = contract["criteria"], contract["contracts"]
    if not criteria or criteria.keys() & contracts.keys():
        raise ValueError("supply criteria with distinct criterion and contract IDs")
    checks = contract.get("checks")
    if not isinstance(checks, list):
        raise ValueError("checks must be an array")
    ids = set()
    for check in checks:
        if (not isinstance(check, dict) or not _text(check.get("id")) or check["id"] in ids
                or not _strings(check.get("argv")) or not check["argv"]
                or not _strings(check.get("covers")) or not check["covers"]
                or not set(check["covers"]) <= criteria.keys() | contracts.keys()):
            raise ValueError("invalid check id, command or requirement coverage")
        ids.add(check["id"])
    assets = session / "acceptance"
    assets.mkdir()
    digests = {}
    for name in contract.get("assets", []):
        source = (file.parent / name).resolve(strict=True)
        if (not source.is_relative_to(file.parent.resolve()) or source.is_relative_to(repo)
                or not source.is_file()):
            raise ValueError(f"acceptance asset escapes its directory: {name}")
        dest = assets / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        dest.write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    return contract, digests


def _index(root):
    raw = _git(root, "ls-files", "--stage", "-z")
    for entry in raw.split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            mode, _, stage = meta.split()
            if mode == b"160000" or stage != b"0":
                raise ValueError(f"submodule or unmerged entry requires separate inspection: {os.fsdecode(name)}")
    sparse = _git(root, "ls-files", "-t", "-z")
    if any(name.startswith(b"S ") for name in sparse.split(b"\0")):
        raise ValueError("materialize the full checkout before capturing a sparse index")
    return hashlib.sha256(raw).hexdigest()


def _index_tree(root, store, base):
    """Preserve staged-only content even if its last reference was the user's index."""
    raw = _git(root, "ls-files", "--stage", "-z")
    known = {entry.split(b"\t", 1)[0].split()[2] for entry in
             _git(store, "ls-tree", "-r", "-z", base, store=store).split(b"\0") if entry}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        oid = entry.split(b"\t", 1)[0].split()[1]
        if oid not in known:
            data = _git(root, "cat-file", "blob", oid.decode())
            if _git(store, "hash-object", "-w", "--stdin", data=data, store=store).strip() != oid:
                raise ValueError("staged blob changed during capture")
            known.add(oid)
    _git(store, "read-tree", "--empty", store=store)
    _git(store, "update-index", "-z", "--index-info", data=raw, store=store)
    tree = _git(store, "write-tree", store=store).decode().strip()
    _git(store, "update-ref", "refs/diet/index", tree, store=store)
    return tree


def _entries(root, paths, parent_paths=()):
    regular, links = [], []
    for name in sorted(set(paths)):
        path = root / _path(name)
        if not path.parent.resolve().is_relative_to(root) or path.parent.resolve() != path.parent:
            # A tracked directory may have been replaced by a symlink. Its old
            # descendants no longer belong to the analyzed overlay.
            continue
        try:
            mode = path.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            continue
        if stat.S_ISLNK(mode):
            target = os.readlink(path)
            resolved = (path.parent / target).resolve()
            if (os.path.isabs(target) or not resolved.is_relative_to(root)
                    or ".git" in (part.lower() for part in resolved.relative_to(root).parts)):
                raise ValueError(f"external or Git metadata symlink requires direct inspection: {name}")
            links.append((name, os.fsencode(target)))
        elif stat.S_ISDIR(mode) and name in parent_paths:
            # A retained file may have become the parent of selected files.
            continue
        elif stat.S_ISREG(mode):
            regular.append((name, b"100755" if mode & stat.S_IXUSR else b"100644"))
        else:
            raise ValueError(f"unsupported directory, nested repository or special file: {name}")
    return regular, links


def _tree(root, names, store, parent_paths=()):
    regular, links = _entries(root, names, parent_paths)
    records = []
    for start in range(0, len(regular), 64):
        batch = regular[start:start + 64]
        ids = _git(root, "hash-object", "-w", "--no-filters", "--",
                   *[name for name, _ in batch], store=store).splitlines()
        for (name, mode), oid in zip(batch, ids, strict=True):
            records.append(mode + b" " + oid + b"\t" + os.fsencode(name) + b"\0")
    for name, target in links:
        oid = _git(root, "hash-object", "-w", "--stdin", data=target, store=store).strip()
        records.append(b"120000 " + oid + b"\t" + os.fsencode(name) + b"\0")
    _git(root, "read-tree", "--empty", store=store)
    _git(root, "update-index", "-z", "--index-info", data=b"".join(records), store=store)
    return _git(root, "write-tree", store=store).decode().strip()


def _tree_names(store, tree):
    return set(_names(_git(store, "ls-tree", "-r", "-z", "--name-only", tree, store=store)))


def _source(root, store, retained=()):
    paths = _names(_git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z"))
    parents = {p.as_posix() for name in retained for p in PurePosixPath(name).parents}
    return {"root": str(root), "head": _git(root, "rev-parse", "HEAD").decode().strip(),
            "branch": os.fsdecode(_git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()),
            "index": _index(root), "tree": _tree(root, set(paths).union(retained), store, parents)}


def _walk(root):
    for parent, dirs, files in os.walk(root, followlinks=False):
        symlinks = [name for name in dirs if (Path(parent) / name).is_symlink()]
        for name in files + symlinks:
            yield (Path(parent) / name).relative_to(root).as_posix()


def _materialize(store, tree, dest, include=None):
    raw = _git(store, "ls-tree", "-r", "-z", tree, store=store)
    entries = []
    for record in raw.split(b"\0"):
        if record:
            meta, name = record.split(b"\t", 1)
            mode, kind, oid = meta.split()
            if kind != b"blob":
                raise ValueError("candidate contains a non-file entry")
            name = _path(os.fsdecode(name))
            if include is None or include(name, mode):
                entries.append((name, mode, oid))
    # One cat-file process avoids one Git startup per file. Read a blob at a
    # time so memory is independent of repository size.
    with subprocess.Popen(["git", "--git-dir", str(store), "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}) as batch:
        try:
            for name, mode, oid in entries:
                batch.stdin.write(oid + b"\n")
                batch.stdin.flush()
                header = batch.stdout.readline().split()
                if len(header) != 3 or header[:2] != [oid, b"blob"]:
                    raise ValueError(f"missing captured blob for {name}")
                size = int(header[2])
                destfile = dest / name
                destfile.parent.mkdir(parents=True, exist_ok=True)
                if mode == b"120000":
                    os.symlink(os.fsdecode(batch.stdout.read(size)), destfile)
                else:
                    with destfile.open("xb") as out:
                        while size:
                            chunk = batch.stdout.read(min(size, 1 << 20))
                            if not chunk:
                                raise ValueError(f"truncated blob for {name}")
                            out.write(chunk)
                            size -= len(chunk)
                    if mode == b"100755":
                        destfile.chmod(destfile.stat().st_mode | 0o111)
                if batch.stdout.read(1) != b"\n":
                    raise ValueError(f"truncated blob for {name}")
        finally:
            batch.stdin.close()
    if batch.returncode:
        raise ValueError("failed to restore captured files")
    # Validate the final chain, including forward symlink references from an index.
    _entries(dest.resolve(), [name for name, mode, _ in entries if mode == b"120000"])


def _diff(store, base, tree, scope, *flags):
    return _git(store, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                *flags, base, tree, "--", *scope, store=store)


def _patch(store, base, tree, scope):
    return _diff(store, base, tree, scope, "--binary", "--full-index")


def _revision(state):
    return len(state["decisions"]) + len(state.get("flags", []))


class _UnverifiedAcceptance(ValueError):
    """An older session selected a tree despite a known gap."""


def _load_state(session):
    state = _read(session / "state.json")
    if not isinstance(state, dict) or type(state.get("schema_version")) is not int:
        raise ValueError("invalid Diff Diet state")
    if state["schema_version"] == 1 and "journal" not in state and "flags" not in state:
        return state
    journal = state.pop("journal", None)
    keys = {"decisions", "selected_snapshot", "flags", "journal_revision"}
    if (state["schema_version"] not in (2, 3) or not isinstance(journal, dict) or set(journal) != keys
            or keys.intersection(state) or not isinstance(journal["decisions"], list)
            or not isinstance(journal["flags"], list) or (state["schema_version"] == 2 and not journal["flags"])
            or type(journal["journal_revision"]) is not int or journal["journal_revision"] != _revision(journal)):
        raise ValueError("invalid or unsupported Diff Diet journal")
    journal.pop("journal_revision")
    return {**state, **journal}


def _summary(session, state):
    store = session / "objects.git"
    base, orig, chosen = state["base"], state["original_snapshot"], state["selected_snapshot"]
    scope = state["contract"]["scope"]
    orig_patch, reduced_patch = (_patch(store, base, tree, scope) for tree in (orig, chosen))
    struct = {key: _names(_diff(store, base, tree, scope, "--name-only", "-z"))
              for key, tree in (("original_files", orig), ("reduced_files", chosen))}
    try:
        reasons = list(_replay_journal(state).get(chosen, ()))
    except _UnverifiedAcceptance as exc:
        # Keep old journals inspectable. Apply, propose and review still reject them.
        reasons = [str(exc)]
    status = "unverified" if reasons else "original" if orig == chosen else "accepted"
    return {**state, "journal_revision": _revision(state), "selection_status": status,
            "selection_gaps": reasons, "structure": struct, "original_patch": orig_patch.decode(errors="replace"),
            "reduced_patch": reduced_patch.decode(errors="replace")}, orig_patch, reduced_patch


def _save(session, state):
    # state.json is authoritative. All other outputs are reproducible from it
    # and the independently stored tree objects.
    result, orig_patch, reduced_patch = _summary(session, state)
    stored = state.copy()
    if state["schema_version"] >= 2:
        # Older runtimes ignore unknown fields. Move both required fields into
        # the journal so they cannot apply a selection without reading its flags.
        journal = {key: stored.pop(key) for key in ("decisions", "selected_snapshot", "flags")}
        stored["journal"] = dict(journal, journal_revision=_revision(state))
    _json(session / "state.json", stored)
    _put(session / "original.patch", orig_patch)
    _put(session / "reduced.patch", reduced_patch)
    _json(session / "decisions.json", state["decisions"])
    _json(session / "comparison.json", result)
    return result


def _bounded(value, ceiling):
    if type(value) is not int or not 1 <= value <= ceiling:
        raise ValueError(f"budget must be between 1 and {ceiling}")
    return value


def _verify_assets(assets, digests):
    for name, expected in digests.items():
        path = assets / name
        if (not path.is_file() or path.is_symlink()
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError(f"independent acceptance asset changed: {name}")


def _run_checks(session, state, tree):
    records = []
    assets = session / "acceptance"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for check in state["contract"]["checks"]:
        row = {"id": check["id"], "covers": check["covers"], "argv": check["argv"], "snapshot": tree}
        records.append(row)
        if state["checks_used"] >= state["max_checks"]:
            row.update(status="blocked", output="check budget exhausted")
            continue
        state["checks_used"] += 1
        start = time.monotonic()
        with tempfile.TemporaryDirectory(dir=session, prefix="verify-") as temp:
            temp = Path(temp)
            work, check_copy = temp / "source", temp / "checks"
            work.mkdir()
            store = session / "objects.git"
            try:
                _verify_assets(assets, state["asset_digests"])
                shutil.copytree(assets, check_copy)
                argv = [arg.replace("{checks}", str(check_copy)).replace("{python}", sys.executable)
                        for arg in check["argv"]]
                _materialize(store, tree, work)
                with tempfile.TemporaryFile() as log:
                    try:
                        proc = run_managed(argv, cwd=work, env=env, stdout=log,
                                           stderr=subprocess.STDOUT, timeout=state["timeout"])
                        row.update(status="passed" if proc.returncode == 0 else "failed", exit_code=proc.returncode)
                    except subprocess.TimeoutExpired:
                        row.update(status="timeout", reason="time budget exhausted")
                    log.seek(0)
                    data = log.read(32769)
                row.update(output=data[:32768].decode(errors="replace"), truncated=len(data) > 32768)
                if row["status"] == "timeout":
                    continue
                _verify_assets(check_copy, state["asset_digests"])
                names = _tree_names(store, tree)
                if _tree(work, names, store) != tree:
                    raise ValueError("check modified a captured source file")
            except (OSError, ValueError) as exc:
                row.update(status="blocked", output=str(exc))
            finally:
                row["seconds"] = round(time.monotonic() - start, 4)
    return records


def _requirements(state):
    return state["contract"]["criteria"].keys() | state["contract"]["contracts"].keys()


def _coverage(state, rows):
    required = _requirements(state)
    covered = {req for row in rows if row["status"] == "passed" for req in row["covers"]}
    return sorted(required - covered)


def _impact(graphfile, review_snapshot, contract):
    if graphfile:
        from bc_graph import query
        try:
            graph = _read(graphfile)
            if graph["snapshot"] != review_snapshot:
                raise ValueError("graph snapshot differs from the current source")
            return query(graph, "impact", term=contract["scope"], limit=40)
        except (KeyError, TypeError, ValueError, OSError) as exc:
            reason = f"graph unavailable: {exc}"
    else:
        reason = "no graph supplied"
    return {"status": "direct-inspection", "nodes": [], "edges": [],
            "limitations": [reason], "consumers": contract.get("consumers", [])}


def capture(args):
    from bc_core import snapshot

    root = Path(os.fsdecode(_git(Path(args.repo).resolve(), "rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve()
    session = Path(args.session).resolve()
    if session.is_relative_to(root) or session.exists():
        raise ValueError("session must be a new directory outside the source checkout")
    limits = {"max_attempts": _bounded(args.max_attempts, 100),
              "max_checks": _bounded(args.max_checks, 10000), "timeout": _bounded(args.timeout, 3600)}
    base = _git(root, "rev-parse", "--verify", "--end-of-options", args.base + "^{commit}").decode().strip()
    session.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=session.parent, prefix=".diet-capture-") as stage:
        work = Path(stage).resolve() / "session"
        work.mkdir()
        contract, digests = _contract(Path(args.contract).resolve(), root, work)
        store = work / "objects.git"
        obj_format = _git(root, "rev-parse", "--show-object-format").decode().strip()
        _git(work, "init", "--quiet", "--bare", "--object-format=" + obj_format, str(store))
        _git(store, "fetch", "--quiet", "--no-tags", "--depth=1", "--", root.as_uri(),
             base + ":refs/diet/base", store=store)
        source = _source(root, store)
        tree = source["tree"]
        staged = _index_tree(root, store, base)
        review_snapshot = snapshot(root, base=base)["id"]
        for name in contract.get("consumers", []):
            _git(store, "cat-file", "-e", f"{tree}:{name}", store=store)
        _git(store, "update-ref", "refs/diet/original", tree, store=store)
        state = {"schema_version": 3, "flags": [], **limits, "checks_used": 0, "source": source, "base": base,
                 "original_snapshot": tree, "selected_snapshot": tree, "index_snapshot": staged,
                 "asset_digests": digests,
                 "contract": contract, "review_snapshot_id": review_snapshot,
                 "impact": _impact(args.graph, review_snapshot, contract),
                 "decisions": [], "limitations": contract.get("limitations", []).copy()}
        state["baseline"] = _run_checks(work, state, tree)
        state["baseline_unverified"] = _coverage(state, state["baseline"])
        if _source(root, store) != source:
            raise ValueError("source changed during capture; retry on a stable checkout")
        result = _save(work, state)
        work.rename(session)
    return result


@contextlib.contextmanager
def _locked(session):
    lock = session / "session.lock"
    try:
        stream = lock.open("x", encoding="utf-8")
    except FileExistsError as exc:
        raise ValueError("session is busy; inspect the recorded process before recovering a stale lock") from exc
    try:
        with stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


def _protected(name, contract):
    p = PurePosixPath(name.lower())
    return (name in contract.get("protected", []) or
            any(part in {"test", "tests", "__tests__", "spec", "specs"} for part in p.parts) or
            p.name.startswith("test_") or p.stem.endswith(("_test", ".test", ".spec")))


def _proposal(file, contract, delta):
    value = _read(file)
    if (not isinstance(value, dict) or
            not all(_text(value.get(k)) for k in ("purpose", "reduction", "challenger")) or
            not _strings(value.get("requirements")) or not value["requirements"] or
            not _strings(value.get("limitations", [])) or
            not set(value["requirements"]) <= contract["criteria"].keys() | contract["contracts"].keys()
            or value.get("verdict") not in ("try", "reject")
            or value.get("patch_sha256") != hashlib.sha256(delta).hexdigest()):
        raise ValueError("proposal requires a patch-bound challenge, verdict and known requirement IDs")
    return {k: value[k] for k in ("purpose", "reduction", "challenger", "requirements", "verdict",
                                 "patch_sha256", "limitations") if k in value}


def _review_flags(state):
    flags = state.get("flags", [])
    version = state.get("schema_version")
    if (type(version) is not int or version not in (1, 2, 3) or not isinstance(flags, list)
            or (version == 3 and "flags" not in state) or (version == 1 and "flags" in state) or (version == 2 and not flags)):
        raise ValueError("invalid Diff Diet flag history")
    by_attempt, seen = {}, set()
    previous = 0
    for flag in flags:
        if (not isinstance(flag, dict) or set(flag) - {"snapshot", "after_attempt", "reason", "requirement"}
                or not {"snapshot", "after_attempt", "reason"} <= flag.keys()
                or ("requirement" in flag and (not _text(flag["requirement"]) or
                    flag["requirement"] not in _requirements(state)))):
            raise ValueError("invalid reviewer flag")
        index, tree, reason = flag["after_attempt"], flag["snapshot"], flag["reason"]
        if (type(index) is not int or not previous <= index <= len(state["decisions"])
                or not _text(tree) or not _text(reason) or reason != reason.strip() or (tree, reason, flag.get("requirement")) in seen):
            raise ValueError("invalid reviewer flag")
        by_attempt.setdefault(index, []).append(flag)
        seen.add((tree, reason, flag.get("requirement")))
        previous = index
    return by_attempt


def _verify_checks(state):
    """Reconstruct the check budget and coverage from the frozen command list."""
    expected = state["contract"]["checks"]
    if (not isinstance(expected, list) or len({spec["id"] for spec in expected}) != len(expected)
            or any(type(state[k]) is not int for k in ("checks_used", "max_checks", "max_attempts"))):
        raise ValueError("invalid Diff Diet checks or budgets")
    used = 0
    batches = [(state["baseline"], state["baseline_unverified"])]
    for decision in state["decisions"]:
        if decision["checks"] or decision["status"] in ("accepted", "unverified"):
            batches.append((decision["checks"], decision.get("unverified")))
    for rows, uncovered in batches:
        if len(rows) != len(expected):
            raise ValueError("incomplete check history for the frozen contract")
        for row, spec in zip(rows, expected):
            if any(row.get(key) != spec[key] for key in ("id", "argv", "covers")):
                raise ValueError("check history differs from the frozen contract")
            status = row.get("status")
            if used == state["max_checks"]:
                if status != "blocked" or row.get("output") != "check budget exhausted":
                    raise ValueError("check history exceeds the check budget")
                continue
            used += 1
            if (status not in ("passed", "failed", "blocked", "timeout")
                    or (status in ("passed", "failed") and type(row.get("exit_code")) is not int)
                    or (status == "passed" and row.get("exit_code") != 0)
                    or (status == "failed" and not row.get("exit_code"))):
                raise ValueError("inconsistent check outcome")
        if uncovered != _coverage(state, rows):
            raise ValueError("check history differs from recorded coverage")
    if (used != state["checks_used"] or used > state["max_checks"]
            or len(state["decisions"]) > state["max_attempts"]):
        raise ValueError("inconsistent Diff Diet budget")


def _verify_resolution(record, row, index, flags):
    """Only a separate review of this exact replacement can address earlier flags."""
    if not flags or not isinstance(record, dict) or set(record) != {
            "parent_snapshot", "journal_revision", "patch_sha256", "evidence"}:
        raise ValueError("invalid replacement review")
    evidence = record["evidence"]
    if (record["parent_snapshot"] != row["parent_snapshot"]
            or type(record["journal_revision"]) is not int
            or record["journal_revision"] != index + len(flags)
            or record["patch_sha256"] != row["proposal"]["patch_sha256"]
            or not isinstance(evidence, dict)
            or set(evidence) != {str(i + 1) for i in range(len(flags))}
            or not all(_text(note) for note in evidence.values())):
        raise ValueError("stale replacement review or missing evidence for reviewer flags")


def _replay_journal(state):
    """Replay choices and collect declared gaps by resulting Git tree within this frozen contract."""
    chosen = state["original_snapshot"]
    if (not _text(chosen) or not isinstance(state.get("decisions"), list)
            or not isinstance(state.get("baseline"), list)):
        raise ValueError("invalid Diff Diet journal")
    if any(not isinstance(check, dict) or check.get("snapshot") != chosen for check in state["baseline"]):
        raise ValueError("Diff Diet baseline belongs to another original")
    gaps = {}
    flags = _review_flags(state)
    recorded = []
    # A flag takes effect after the recorded attempt, never retroactively.
    for index in range(len(state["decisions"]) + 1):
        for flag in flags.get(index, ()):
            if flag["snapshot"] != chosen:
                raise ValueError("reviewer flag refers to a different selection")
            gaps.setdefault(chosen, {})[flag["reason"]] = None
            recorded.append(flag)
        if index == len(state["decisions"]):
            break
        decision = state["decisions"][index]
        if not isinstance(decision, dict) or decision.get("status") not in ("accepted", "unverified", "rejected"):
            raise ValueError("unknown Diff Diet decision")
        tree = decision["snapshot"]
        checks = decision["checks"]
        if (not isinstance(checks, list) or not isinstance(decision.get("proposal"), dict)
                or decision["parent_snapshot"] != chosen or (tree is not None and not _text(tree))
                or any(not isinstance(c, dict) or c.get("snapshot") != tree for c in checks)):
            raise ValueError("Diff Diet decision or check refers to a different candidate")
        declared = decision["proposal"].get("limitations", [])
        if not _strings(declared):
            raise ValueError("invalid proposal limitations in Diff Diet journal")
        # A reviewer can reject a materialized tree before any check runs.
        if tree and declared:
            gaps.setdefault(tree, {}).update(dict.fromkeys(declared))
        if decision.get("id") != f"candidate-{index + 1}":
            raise ValueError("invalid candidate sequence")
        if "resolution" in decision:
            _verify_resolution(decision["resolution"], decision, index, recorded)
        if decision["status"] == "accepted":
            if recorded and "resolution" not in decision:
                raise _UnverifiedAcceptance("accepted replacement has unresolved limitations from earlier flags")
            if decision["proposal"].get("verdict") != "try" or tree == chosen:
                raise ValueError("invalid accepted proposal")
            if state.get("limitations") or tree in gaps or decision.get("unverified"):
                raise _UnverifiedAcceptance("accepted candidate has unresolved limitations; capture again with stronger checks")
            if not tree or not checks or any(c.get("status") != "passed" for c in checks):
                raise ValueError("accepted candidate has no complete passing checks")
            chosen = tree
    if chosen != state["selected_snapshot"]:
        raise ValueError("Diff Diet selected snapshot differs from its decision journal")
    _verify_checks(state)
    return gaps


def validate_journal(state):
    """Require a valid final selection for application and review reports."""
    gaps = _replay_journal(state)
    if state["selected_snapshot"] in gaps:
        raise ValueError("selected candidate has unresolved limitations; propose a different tree "
                         "or capture again with stronger checks")
    if "journal_revision" in state:
        if type(state["journal_revision"]) is not int or state["journal_revision"] != _revision(state):
            raise ValueError("Diff Diet journal revision mismatch")
        expected = "original" if state["selected_snapshot"] == state["original_snapshot"] else "accepted"
        if state.get("selection_status") != expected or state.get("selection_gaps") != []:
            raise ValueError("Diff Diet export differs from its decision journal")
    return gaps


@contextlib.contextmanager
def checked_comparison(session, exported):
    """Bind the report to the locked state, never to a path from the export."""
    session = Path(session).resolve()
    with _locked(session):
        current, _, _ = _summary(session, _load_state(session))
        if exported is not None:
            # Exports before 0.2.6 omit the derived selection and revision.
            expected = current.copy()
            if current["schema_version"] == 1 and "journal_revision" not in exported:
                for key in ("journal_revision", "selection_status", "selection_gaps"):
                    expected.pop(key)
            # Structure is optional derived analysis. Only use the locked session's copy.
            exported = exported.copy()
            for comparison in (exported, expected):
                comparison.pop("structural_comparison", None)
            if exported != expected:
                raise ValueError(f"stale or unrelated Diff Diet export (session revision "
                                 f"{current['journal_revision']}); run diet show again")
        validate_journal(current)
        yield current


def flag(args):
    session = Path(args.session).resolve()
    reason = args.reason.strip()
    if not reason:
        raise ValueError("a reviewer flag requires a reason")
    with _locked(session):
        state = _load_state(session)
        _replay_journal(state)
        if args.snapshot != state["selected_snapshot"]:
            raise ValueError("snapshot is not the current selection; inspect diet show before flagging")
        if args.requirement is not None and args.requirement not in _requirements(state):
            raise ValueError("unknown flagged requirement")
        if not any(f["snapshot"] == args.snapshot and f["reason"] == reason
                   and f.get("requirement") == args.requirement for f in state.get("flags", ())):
            state["schema_version"] = 3
            row = dict(snapshot=args.snapshot, reason=reason, after_attempt=len(state["decisions"]))
            if args.requirement is not None:
                row["requirement"] = args.requirement
            state.setdefault("flags", []).append(row)
        return _save(session, state)


def propose(args):
    session = Path(args.session).resolve()
    store = session / "objects.git"
    with _locked(session):
        state = _load_state(session)
        # A later challenge can block the selection while a replacement is still possible.
        gaps = _replay_journal(state)
        index = len(state["decisions"]) + 1
        if index > state["max_attempts"]:
            raise ValueError("attempt budget exhausted; original and selected variants are recoverable")
        contract = state["contract"]
        delta = Path(args.patch).read_bytes()
        proposal = _proposal(args.proposal, contract, delta)
        before = state["selected_snapshot"]
        row = {"id": f"candidate-{index}", "parent_snapshot": before, "proposal": proposal, "checks": [],
               "snapshot": None, "status": "rejected"}
        flags = state.get("flags", [])
        if args.resolution:
            row["resolution"] = _read(args.resolution)
            _verify_resolution(row["resolution"], row, index - 1, flags)
        if flags:
            state["schema_version"] = 3
        (session / f"candidate-{index}.patch").write_bytes(delta)
        with tempfile.TemporaryDirectory(dir=session, prefix="candidate-") as temp:
            work = Path(temp).resolve()
            _materialize(store, before, work)
            try:
                _git(work, "apply", "--binary", "--whitespace=nowarn", "-", data=delta)
                candidate = _tree(work, _walk(work), store)
                row["snapshot"] = candidate
                _git(store, "update-ref", f"refs/diet/candidate-{index}", candidate, store=store)
                changed = _names(_diff(store, before, candidate, [], "--name-only", "-z"))
                row["changed"] = changed
                if proposal["verdict"] == "reject":
                    raise ValueError(proposal["challenger"])
                if not changed:
                    raise ValueError("proposal makes no change")
                if set(changed) - set(contract["scope"]):
                    raise ValueError("proposal changes files outside the agreed scope")
                if any(_protected(name, contract) for name in changed):
                    raise ValueError("proposal changes protected tests or contract evidence")
            except (ValueError, OSError) as exc:
                row["reason"] = str(exc)
        if "reason" not in row:
            row["checks"] = _run_checks(session, state, candidate)
            row["unverified"] = _coverage(state, row["checks"])
            statuses = {check["status"] for check in row["checks"]}
            unchecked = dict.fromkeys([*gaps.get(candidate, ()), *proposal.get("limitations", [])])
            if "failed" in statuses:
                row["reason"] = "candidate failed an agreed check"
            elif unchecked:
                row.update(status="unverified", reason="Unchecked behavior: " + " / ".join(unchecked))
            elif flags and "resolution" not in row:
                row.update(status="unverified", reason="Replacement requires independent review of earlier flags")
            elif row["unverified"] or statuses - {"passed"} or state["limitations"]:
                row.update(status="unverified", reason="requirements, checks or declared scenarios remain unverified")
            else:
                row.update(status="accepted", reason=proposal["reduction"])
                state["selected_snapshot"] = candidate
                state.pop("structural_comparison", None)
        state["decisions"].append(row)
        return _save(session, state)


def restore(args):
    session = Path(args.session).resolve()
    state = _load_state(session)
    dest = Path(args.out).resolve()
    if dest.is_relative_to(Path(state["source"]["root"])) or dest.is_relative_to(session) or dest.exists():
        raise ValueError("restore into a new directory outside the source and session")
    dest.parent.mkdir(parents=True, exist_ok=True)
    field = {"original": "original_snapshot", "reduced": "selected_snapshot", "index": "index_snapshot"}
    tree = state[field[args.variant]]
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".diet-restore-") as tmp:
        work = Path(tmp) / "checkout"
        work.mkdir()
        _materialize(session / "objects.git", tree, work)
        work.rename(dest)
    return {"variant": args.variant, "snapshot": tree, "out": str(dest)}


def _ignore_rule(name):
    return PurePosixPath(name).name.lower() == ".gitignore"


def _preflight_ignore(root, store, selected, retained, changed):
    if not any(_ignore_rule(name) for name in changed):
        return
    ignored = set(_names(_git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z"))) - retained
    if not ignored:
        return
    # Ask Git about actual excluded paths using the proposed rules and the
    # checkout's own configuration/info/exclude. No user file is moved,
    # temporarily overwritten, or added to a candidate to simulate visibility.
    git_dir = os.fsdecode(_git(root, "rev-parse", "--absolute-git-dir").rstrip(b"\n"))
    with tempfile.TemporaryDirectory(dir=store.parent, prefix="ignore-") as tmp:
        preview = Path(tmp)
        _materialize(store, selected, preview, include=lambda name, mode: _ignore_rule(name) and mode != b"120000")
        for name in ignored:
            if _ignore_rule(name):
                source = root / _path(name)
                if not source.is_symlink() and source.is_file():
                    dest = preview / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, dest)
        # check-ignore rejects Git's 'literal' pathspec magic. Prefixing each
        # path with ./ also disambiguates filenames beginning with a colon.
        paths = b"".join(b"./" + os.fsencode(name) + b"\0" for name in sorted(ignored))
        still_ignored = _names(_git(preview, "--git-dir=" + git_dir, "--work-tree=" + str(preview),
                                    "check-ignore", "--no-index", "--stdin", "-z", data=paths, ok=(0, 1), literal=False))
    exposed = ignored.difference(name.removeprefix("./") for name in still_ignored)
    if exposed:
        raise ValueError("selected ignore rules expose an uncaptured path: " + min(exposed))


def apply(args):
    session = Path(args.session).resolve()
    store = session / "objects.git"
    with _locked(session):
        state = _load_state(session)
        validate_journal(state)
        if (args.expect_snapshot != state["selected_snapshot"]
                or args.expect_revision != _revision(state)):
            raise ValueError("selection or journal changed after review; inspect diet show before applying")
        expected = state["source"]
        root = Path(expected["root"]).resolve(strict=True)
        original, selected = expected["tree"], state["selected_snapshot"]
        # Reconstruct the universe from retained Git objects, also for 0.2.0 sessions.
        retained = _tree_names(store, original) | _tree_names(store, selected)
        current = _source(root, store, retained)
        if {**current, "tree": expected["tree"]} != expected:
            raise ValueError("HEAD, branch, worktree or index changed; capture a new session")
        if current["tree"] == selected:
            return {"status": "already-selected", "snapshot": current["tree"]}
        if current != expected:
            raise ValueError("working bytes changed; capture a new session")
        changed = _names(_diff(store, original, selected, [], "--name-only", "-z"))
        _preflight_ignore(root, store, selected, retained, changed)
        delta = _patch(store, original, selected, state["contract"]["scope"])
        _git(root, "apply", "--check", "--binary", "--whitespace=nowarn", "-", data=delta)
        _git(root, "apply", "--binary", "--whitespace=nowarn", "-", data=delta)
        if _source(root, store, retained) != {**expected, "tree": selected}:
            raise ValueError("source changed during application; inspect the checkout and retained snapshots")
        return {"status": "applied", "snapshot": state["selected_snapshot"], "repo": str(root)}


def _variant_graph(session, state, tree):
    from bc_core import digest
    from bc_graph import build

    store = session / "objects.git"
    with tempfile.TemporaryDirectory(dir=session, prefix="graph-variant-") as temp:
        root = Path(temp)
        _materialize(store, tree, root)
        files, omitted = {}, {}
        for name in _walk(root):
            path = root / name
            if path.is_symlink():
                omitted[name] = "symbolic link"
            else:
                files[name] = digest(path.read_bytes())
        changed = _names(_diff(store, state["base"], tree, state["contract"]["scope"], "--name-only", "-z"))
        snap = dict(id=tree, root=str(root), files=files, changed=changed, selected=changed, omitted=omitted)
        return build(root, snap, mode="build", timeout=state["timeout"])


def _structural_rows(graph):
    by_id = {node["id"]: node for node in graph["nodes"]}
    parent = {edge["target"]: edge["source"] for edge in graph["edges"]
              if edge["relation"] in {"contains", "defines"}}
    keys = {}
    for node_id, node in by_id.items():
        # A parser may assign offset-based IDs. Moving a definition within the
        # same lexical scope should not report a new symbol or new consumers.
        chain = []
        cursor = node_id
        seen = set()
        while cursor is not None and cursor not in seen:
            seen.add(cursor)
            item = by_id[cursor]
            chain.append((item["kind"], item["label"]))
            cursor = parent.get(cursor)
        keys[node_id] = (node["path"], tuple(reversed(chain)))
    nodes = [(keys[node["id"]], node) for node in by_id.values()]
    edges = [((keys[e["source"]], keys[e["target"]], e["relation"], e["resolution"], e["evidence"]["path"]), e)
             for e in graph["edges"]]
    return nodes, edges


def _extra_rows(rows, other):
    remaining = Counter(key for key, _ in other)
    extra = []
    for key, item in rows:
        if remaining[key]:
            remaining[key] -= 1
        else:
            extra.append(item)
    return extra


def _compare_structure(session, state):
    original = _variant_graph(session, state, state["original_snapshot"])
    selected = original if state["original_snapshot"] == state["selected_snapshot"] else (
        _variant_graph(session, state, state["selected_snapshot"]))
    delta = dict(original_snapshot=original["snapshot"], selected_snapshot=selected["snapshot"],
                 status="ready", limitations=list(dict.fromkeys(original["limitations"] + selected["limitations"])))
    statuses = {original["status"], selected["status"]}
    if not statuses <= {"partial", "ready"}:
        delta["status"] = "unavailable"
        return delta
    if "partial" in statuses:
        delta["status"] = "partial"
    before, after = _structural_rows(original), _structural_rows(selected)
    for side, other, label in ((before, after, "removed"), (after, before, "added")):
        nodes, edges = (_extra_rows(items, prior) for items, prior in zip(side, other))
        delta[label] = dict(node_count=len(nodes), edge_count=len(edges), nodes=nodes[:40], edges=edges[:40],
                            truncated=len(nodes) > 40 or len(edges) > 40)
    return delta


def show(args):
    session = Path(args.session).resolve()
    with _locked(session):
        state = _load_state(session)
        if args.compare_structure:
            state["structural_comparison"] = _compare_structure(session, state)
        return _save(session, state)


def add_parser(subparsers):
    diet = subparsers.add_parser("diet", help="capture, check and recover isolated reductions")
    ops = diet.add_subparsers(dest="diet_operation", required=True)
    cap = ops.add_parser("capture", help="freeze a checkout and check the original variant")
    cap.add_argument("--repo", required=True)
    cap.add_argument("--base", default="HEAD")
    cap.add_argument("--contract", required=True)
    cap.add_argument("--graph", help="normalized snapshot-bound graph JSON")
    cap.add_argument("--max-attempts", type=int, default=3)
    cap.add_argument("--max-checks", type=int, default=40)
    cap.add_argument("--timeout", type=int, default=60)
    proposal = ops.add_parser("propose", help="preview and evaluate a delta from the currently selected variant")
    proposal.add_argument("--proposal", required=True)
    proposal.add_argument("--patch", required=True)
    proposal.add_argument("--resolution", help="separate reviewer evidence bound to this patch and journal")
    warning = ops.add_parser("flag", help="record a missing check without spending an attempt")
    warning.add_argument("--snapshot", required=True, help="full selected_snapshot from diet show")
    warning.add_argument("--reason", required=True, help="behavior that remains unverified")
    warning.add_argument("--requirement", help="affected criterion or public contract ID")
    write = ops.add_parser("apply", help="apply the exact reviewed preview to the captured source")
    write.add_argument("--expect-snapshot", required=True, help="full selected_snapshot from the approved preview")
    write.add_argument("--expect-revision", required=True, type=int, help="journal_revision from that preview")
    output = ops.add_parser("restore", help="materialize either variant in a new directory")
    output.add_argument("--variant", choices=["original", "reduced", "index"], required=True)
    output.add_argument("--out", required=True)
    summary = ops.add_parser("show", help="export comparison and decision evidence")
    summary.add_argument("--compare-structure", action="store_true",
                         help="also extract both retained trees and compare their symbols and directed relations")
    for command, func in [(cap, capture), (proposal, propose), (warning, flag), (output, restore),
                          (write, apply),
                          (summary, show)]:
        command.add_argument("--session", required=True)
        command.set_defaults(func=func)
