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

from bc_diet_journal import (_UnverifiedAcceptance, _coverage, _replay_journal, _requirements,
                             _revision, _strings, _text, _resolve, _flag_target, validate_journal,
                             check_plan, input_key, missing_inputs, history, selection_gaps)
from bc_diet_review import flag_gap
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
        if "case_file" in check or "{case}" in check["argv"]:
            if not _text(check.get("case_file")) or check["argv"].count("{case}") != 1:
                raise ValueError("case_file requires a single {case} argument")
            case = Path(check["case_file"])
            if (not case.is_absolute() or case.resolve() != case or case.is_relative_to(repo)
                    or not case.is_file()):
                raise ValueError("case_file must be a real absolute file outside the checkout")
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


def _load_state(session):
    state = _read(session / "state.json")
    if not isinstance(state, dict) or type(state.get("schema_version")) is not int:
        raise ValueError("invalid Diff Diet state")
    if state["schema_version"] == 1 and "journal" not in state and "flags" not in state:
        return state
    journal = state.pop("journal", None)
    keys = {"decisions", "selected_snapshot", "flags", "journal_revision"}
    if state["schema_version"] >= 4:
        keys.add("resolutions")
    if state["schema_version"] >= 7:
        keys.add("rechecks")
    if (state["schema_version"] not in (2, 3, 4, 5, 6, 7, 8) or not isinstance(journal, dict) or set(journal) != keys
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
    delta = _patch(store, orig, chosen, scope)
    struct["application_files"] = _names(_diff(store, orig, chosen, scope, "--name-only", "-z"))
    preview = {"application_patch": delta.decode(errors="replace")}
    if preview["application_patch"].encode() != delta:
        preview.update(application_lossy=True, application_hex=delta.hex())
    try:
        review = _replay_journal(state)
        preview.update(review.preview(delta))
        reasons = selection_gaps(state, review)
        if chosen != orig:
            current = _current_inputs(state)
            if state["schema_version"] >= 8:
                preview["recheck_cost"] = len(list(check_plan(state, history(state), current)))
            stale = _stale_inputs(state, review, current)
            if stale:
                reasons.append("Current inputs missing or unverified. Run diet recheck for " + ", ".join(stale))
    except _UnverifiedAcceptance as exc:
        # Keep old journals inspectable. Apply, propose and review still reject them.
        reasons = [str(exc)]
    status = "unverified" if reasons else "original" if orig == chosen else "accepted"
    return {**state, **preview, "journal_revision": _revision(state), "selection_status": status,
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
        if state["schema_version"] >= 4:
            journal["resolutions"] = stored.pop("resolutions")
        if state["schema_version"] >= 7:
            journal["rechecks"] = stored.pop("rechecks")
        stored["journal"] = dict(journal, journal_revision=_revision(state))
    _json(session / "state.json", stored)
    _put(session / "original.patch", orig_patch)
    _put(session / "reduced.patch", reduced_patch)
    _put(session / "application.patch", bytes.fromhex(result["application_hex"]) if result.get("application_lossy")
         else result["application_patch"].encode())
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


def _case_input(session, check, replay, row, argv, folder):
    if "case_file" not in check:
        return
    cache = session / "cases"
    cache.mkdir(exist_ok=True)
    path = cache / replay if replay else Path(check["case_file"])
    data, digest = _case_bytes(path)
    if replay and digest != replay:
        raise ValueError("counterexample bytes changed")
    row["case_sha256"] = digest
    if not replay:
        _put(cache / digest, data)
    target = folder / "case"
    target.write_bytes(data)
    argv[check["argv"].index("{case}")] = str(target)


def _case_bytes(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError("case file missing or redirected")
    with path.open("rb") as stream:
        data = stream.read(1048577)
    if len(data) > 1048576:
        raise ValueError("case file exceeds one MiB")
    return data, hashlib.sha256(data).hexdigest()


def _external_inputs(check):
    # Fingerprint direct file arguments, never persist their bytes. Do not
    # interpret option strings, command text, executables or special files.
    from bc_core import identity
    hashes = {}
    for index, arg in enumerate(check["argv"][1:], 1):
        path = Path(arg)
        if path.is_absolute() and path.is_file() and not path.is_symlink():
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            hashes[index] = digest.hexdigest()
    return identity(hashes) if hashes else None


def _current_inputs(state):
    """Inspect only the live contract, never paths supplied by a detached report."""
    current = []
    for check in state["contract"]["checks"]:
        row = dict(id=check["id"], status="passed")
        try:
            if "case_file" in check:
                row["case_sha256"] = _case_bytes(Path(check["case_file"]))[1]
            if state["schema_version"] >= 6:
                row["input_digest"] = _external_inputs(check)
        except (OSError, RuntimeError, ValueError):
            row["status"] = "blocked"
        current.append(row)
    return current


def _stale_inputs(state, review, current):
    if review.chosen == state["original_snapshot"]:
        return []
    batches = [d for d in history(state) if d["snapshot"] == review.chosen and d["checks"]]
    passed = {input_key(c) for c in batches[-1]["checks"] if c["status"] == "passed"} if batches else set()
    return [c["id"] for c in current if c["status"] == "blocked" or input_key(c) not in passed]


def _run_checks(session, state, tree):
    records = []
    assets = session / "acceptance"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for check, replay in check_plan(state, history(state), records):
        row = {"id": check["id"], "covers": check["covers"], "argv": check["argv"], "snapshot": tree}
        if replay:
            row["replay_of"] = replay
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
                _case_input(session, check, replay, row, argv, temp)
                fingerprint = _external_inputs(check) if state["schema_version"] >= 6 else None
                if fingerprint:
                    row["input_digest"] = fingerprint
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
                if fingerprint and _external_inputs(check) != fingerprint:
                    raise ValueError("external input changed during check")
                if "case_sha256" in row and hashlib.sha256((temp / "case").read_bytes()).hexdigest() != row["case_sha256"]:
                    raise ValueError("check modified the case file")
                _verify_assets(check_copy, state["asset_digests"])
                names = _tree_names(store, tree)
                if _tree(work, names, store) != tree:
                    raise ValueError("check modified a captured source file")
            except (OSError, ValueError) as exc:
                row.update(status="blocked", output=str(exc))
            finally:
                row["seconds"] = round(time.monotonic() - start, 4)
    return records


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
        state = {"schema_version": 8, "rechecks": [], "flags": [], "resolutions": [], **limits, "checks_used": 0, "source": source, "base": base,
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
            if current["schema_version"] < 4 and "approval_sha256" not in exported:
                for key in ("application_patch", "application_patch_sha256", "application_lossy", "application_hex",
                            "review_context_sha256", "review_gaps", "approval_sha256"):
                    expected.pop(key, None)
                expected["structure"] = {k: v for k, v in expected["structure"].items() if k != "application_files"}
            # Structure is optional derived analysis. Only use the locked session's copy.
            exported = exported.copy()
            for comparison in (exported, expected):
                comparison.pop("structural_comparison", None)
            if exported != expected:
                raise ValueError(f"stale or unrelated Diff Diet export (session revision "
                                 f"{current['journal_revision']}); run diet show again")
        validate_journal(current)
        yield current


def _upgrade(state, review):
    if state["schema_version"] < 4:
        state["resolutions"] = []
        for flag in state.setdefault("flags", []):
            flag["id"] = flag_gap(review.capture, flag)["id"]
    state["schema_version"] = max(state["schema_version"], 5)


def flag(args):
    session = Path(args.session).resolve()
    reason = args.reason.strip()
    if not reason:
        raise ValueError("a reviewer flag requires a reason")
    with _locked(session):
        state = _load_state(session)
        review = _replay_journal(state)
        row = dict(snapshot=args.snapshot, reason=reason, after_attempt=len(state["decisions"]))
        if args.candidate is not None:
            row["candidate"] = args.candidate
        _flag_target(review, row, {d["id"]: d for d in state["decisions"]})
        if args.requirement is not None and args.requirement not in _requirements(state):
            raise ValueError("unknown flagged requirement")
        if not any(f["snapshot"] == args.snapshot and f["reason"] == reason
                   and f.get("requirement") == args.requirement for f in state.get("flags", ())):
            _upgrade(state, review)
            if args.requirement is not None:
                row["requirement"] = args.requirement
            row["id"] = flag_gap(review.capture, row)["id"]
            state["flags"].append(row)
        return _save(session, state)


def propose(args):
    session = Path(args.session).resolve()
    store = session / "objects.git"
    with _locked(session):
        state = _load_state(session)
        # A later challenge can block the selection while a replacement is still possible.
        review = _replay_journal(state)
        _upgrade(state, review)
        index = len(state["decisions"]) + 1
        if index > state["max_attempts"]:
            raise ValueError("attempt budget exhausted; original and selected variants are recoverable")
        contract = state["contract"]
        delta = Path(args.patch).read_bytes()
        proposal = _proposal(args.proposal, contract, delta)
        before = state["selected_snapshot"]
        row = {"id": f"candidate-{index}", "parent_snapshot": before, "proposal": proposal, "checks": [],
               "snapshot": None, "status": "rejected"}
        if args.resolution:
            row["resolution"] = _read(args.resolution)
            review.verify(row["resolution"], row)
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
            review.observe(row["checks"])
            statuses = {check["status"] for check in row["checks"]}
            unchecked = dict.fromkeys([*review.by_tree.get(candidate, ()), *proposal.get("limitations", [])])
            if "failed" in statuses:
                row["reason"] = "candidate failed an agreed check"
            elif review.conflict(candidate):
                row.update(status="unverified", reason=review.conflict(candidate))
            elif missing_inputs(state, history(state), row["checks"]):
                row.update(status="unverified", reason="Previous failing input unavailable. Restore it or recapture with stable checks.")
            elif unchecked:
                row.update(status="unverified", reason="Unchecked behavior: " + " / ".join(unchecked))
            elif row["unverified"] or statuses - {"passed"} or state["limitations"]:
                row.update(status="unverified", reason="requirements, checks or declared scenarios remain unverified")
            elif review.gaps and "resolution" not in row:
                row.update(status="unverified", awaiting_review=True,
                           reason="Replacement requires independent review of recorded gaps")
            else:
                row.update(status="accepted", reason=proposal["reduction"])
                state["selected_snapshot"] = candidate
                state.pop("structural_comparison", None)
        state["decisions"].append(row)
        return _save(session, state)


def resolve(args):
    session = Path(args.session).resolve()
    with _locked(session):
        state = _load_state(session)
        review = _replay_journal(state)
        if args.expect_revision != review.revision:
            raise ValueError("journal changed after review; inspect diet show")
        event = dict(candidate=args.candidate, resolution=_read(args.resolution))
        _resolve(state, review, event, {row["id"]: row for row in state["decisions"]})
        _upgrade(state, review)
        state["resolutions"].append(event)
        state["selected_snapshot"] = review.chosen
        state.pop("structural_comparison", None)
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


def _work_entry(root, name):
    """Compare literal contents without traversing a replaced parent or link."""
    path = root / _path(name)
    if path.parent.resolve() != path.parent:
        raise ValueError("a parent directory changed during application")
    try:
        mode = path.lstat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISDIR(mode):
        return None
    if stat.S_ISLNK(mode):
        return ("link", os.readlink(path))
    if not stat.S_ISREG(mode):
        raise ValueError("unexpected file type during application")
    return (bool(mode & stat.S_IXUSR), hashlib.sha256(path.read_bytes()).digest())


def _recover(root, before, after, changed):
    # Only undo our own expected writes. Leave concurrent edits for inspection.
    skipped = []
    for name in sorted(changed, key=lambda s: -s.count("/")):
        try:
            old, now = _work_entry(before, name), _work_entry(root, name)
            if now == old:
                continue
            if now != _work_entry(after, name):
                skipped.append(name)
                continue
            path = root / name
            if old is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_dir() and not path.is_symlink():
                    path.rmdir()  # Never remove an intervening user file.
                with tempfile.TemporaryDirectory(dir=path.parent) as stage:
                    saved = Path(stage) / "saved"
                    shutil.copy2(before / name, saved, follow_symlinks=False)
                    if _work_entry(root, name) != now:
                        skipped.append(name)
                        continue
                    saved.replace(path)
        except (OSError, ValueError):
            skipped.append(name)
    return skipped


def _apply_checked(root, store, expected, selected, retained, changed, delta):
    args = ("--binary", "--whitespace=nowarn", "-")
    _git(root, "apply", "--check", *args, data=delta)
    # Use the checkout's attributes, local config and index for conversion, with
    # a separate working directory. Never stage into the user's index.
    git_dir = os.fsdecode(_git(root, "rev-parse", "--absolute-git-dir").rstrip(b"\n"))
    with tempfile.TemporaryDirectory(dir=store.parent, prefix="apply-") as temp:
        before, after = (Path(temp).resolve() / name for name in ("before", "after"))
        before.mkdir()
        after.mkdir()
        _materialize(store, expected["tree"], before, include=lambda name, mode: name in changed)
        _materialize(store, expected["tree"], after)
        _git(after, "--git-dir=" + git_dir, "--work-tree=" + str(after), "apply", *args, data=delta)
        if _tree(after, _walk(after), store) != selected:
            raise ValueError("Git conversion would change approved bytes or modes; checkout left unchanged")
        if _source(root, store, retained) != expected:
            raise ValueError("source changed during preflight; inspect before applying")
        try:
            _git(root, "apply", *args, data=delta)
            if _source(root, store, retained) != {**expected, "tree": selected}:
                raise ValueError("source changed during application")
        except (ValueError, OSError) as exc:
            skipped = _recover(root, before, after, changed)
            detail = "inspect concurrent edits and retained snapshots" if skipped else "approved writes rolled back"
            raise ValueError(f"{exc}; {detail}") from exc


def apply(args):
    session = Path(args.session).resolve()
    store = session / "objects.git"
    with _locked(session):
        state = _load_state(session)
        review = validate_journal(state)
        delta = _patch(store, state["original_snapshot"], review.chosen, state["contract"]["scope"])
        if (args.expect_approval != review.preview(delta)["approval_sha256"]
                or args.expect_snapshot != state["selected_snapshot"]
                or args.expect_revision != _revision(state)):
            raise ValueError("selection or journal changed after review; inspect diet show before applying")
        expected = state["source"]
        root = Path(expected["root"]).resolve(strict=True)
        if not args.expect_repo.strip() or Path(args.expect_repo).resolve(strict=True) != root:
            raise ValueError("expected repository differs from the captured checkout")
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
        if _stale_inputs(state, review, _current_inputs(state)):
            raise ValueError("current inputs missing or changed after review; run diet recheck")
        _verify_assets(session / "acceptance", state["asset_digests"])
        _preflight_ignore(root, store, selected, retained, changed)
        _apply_checked(root, store, expected, selected, retained, changed, delta)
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


def recheck(args):
    """Reassess a retained selection without spending a proposal or writing the checkout."""
    session = Path(args.session).resolve()
    with _locked(session):
        state = _load_state(session)
        review = _replay_journal(state)
        if state["schema_version"] < 7:
            raise ValueError("recapture to enable selection rechecks")
        if args.snapshot != review.chosen or args.expect_revision != review.revision:
            raise ValueError("selection or journal changed; inspect diet show")
        if review.chosen == state["original_snapshot"]:
            raise ValueError("no selected reduction to recheck")
        needed = len(list(check_plan(state, history(state), _current_inputs(state))))
        remaining = state["max_checks"] - state["checks_used"]
        if needed > remaining:
            raise ValueError(f"check budget exhausted: need {needed}, have {remaining}; recapture")
        checks = _run_checks(session, state, review.chosen)
        state["rechecks"].append(dict(journal_revision=review.revision, after_attempt=len(state["decisions"]),
                                     snapshot=review.chosen, checks=checks, unverified=_coverage(state, checks)))
        return _save(session, state)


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
    warning.add_argument("--snapshot", required=True, help="full selected or pending snapshot from diet show")
    warning.add_argument("--candidate", help="pending replacement ID instead of the current selection")
    warning.add_argument("--reason", required=True, help="behavior that remains unverified")
    warning.add_argument("--requirement", help="affected criterion or public contract ID")
    confirm = ops.add_parser("resolve", help="review a checked replacement without another attempt")
    confirm.add_argument("--candidate", required=True)
    confirm.add_argument("--expect-revision", required=True, type=int)
    confirm.add_argument("--resolution", required=True)
    write = ops.add_parser("apply", help="apply the exact reviewed preview to the captured source")
    write.add_argument("--expect-repo", required=True, help="intended local checkout root")
    write.add_argument("--expect-snapshot", required=True, help="full selected_snapshot from the approved preview")
    write.add_argument("--expect-revision", required=True, type=int, help="journal_revision from that preview")
    write.add_argument("--expect-approval", required=True, help="approval_sha256 from the approved preview")
    output = ops.add_parser("restore", help="materialize either variant in a new directory")
    output.add_argument("--variant", choices=["original", "reduced", "index"], required=True)
    output.add_argument("--out", required=True)
    retry = ops.add_parser("recheck", help="rerun required inputs on the selected reduction")
    retry.add_argument("--snapshot", required=True)
    retry.add_argument("--expect-revision", required=True, type=int)
    summary = ops.add_parser("show", help="export comparison and decision evidence")
    summary.add_argument("--compare-structure", action="store_true",
                         help="also extract both retained trees and compare their symbols and directed relations")
    for command, func in [(cap, capture), (proposal, propose), (warning, flag), (output, restore),
                          (write, apply), (confirm, resolve), (retry, recheck),
                          (summary, show)]:
        command.add_argument("--session", required=True)
        command.set_defaults(func=func)
