"""Read-only Git snapshots and confined, atomic report output."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath

VERSION = "0.3.0"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=True).encode())


def source_id(snap):
    """Version the source schema independently of the program that read it."""
    return identity({k: v for k, v in snap.items() if k not in ("id", "runtime_version")})


def git_env():
    env = {key: val for key, val in os.environ.items() if not key.startswith("GIT_")}
    return dict(env, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")


def git(repo, *args, optional=False):
    result = subprocess.run(["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args],
                            env=git_env(), capture_output=True)
    if result.returncode and not optional:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "Git command failed")
    return result.stdout if result.returncode == 0 else b""


def revision(repo, ref):
    return git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def records(raw):
    return raw.rstrip(b"\0").split(b"\0") if raw else []


def relative(name):
    """Portable, literal, repository-relative path; never a Git pathspec."""
    p = PurePosixPath(name)
    if (not name or p.is_absolute() or PureWindowsPath(name).drive or "\\" in name
            or ".." in p.parts or any(part.lower() == ".git" for part in p.parts)):
        raise ValueError(f"invalid repository path {name!r}")
    return p.as_posix()


class ExcludedLink(ValueError):
    def __init__(self, name, path):
        super().__init__(f"symbolic link excluded: {name}")
        self.path = path


def safe_path(root, name):
    file = root / relative(name)
    cursor = root
    for part in file.relative_to(root).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ExcludedLink(name, cursor)
    return file


def prefixes(names):
    if isinstance(names, (str, Path)):
        names = [names]
    return sorted(set(relative(str(name)) for name in names or []))


def matches(path, roots):
    return any(root == "." or path == root or path.startswith(root + "/") for root in roots)


def snapshot(repo, scope=None, base=None, *, commit=None, exclude=None, diff=False, materialize=None):
    """Identify the review tree and comparison. Materialize only regular commit blobs."""
    root = Path(os.fsdecode(git(repo, "rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve()
    head = revision(root, commit) if commit else git(root, "rev-parse", "--verify", "HEAD", optional=True).decode().strip()
    if base is not None:
        base_id = revision(root, base)
    elif commit:
        base_id = git(root, "rev-parse", "--verify", head + "^", optional=True).decode().strip()
    else:
        base_id = head
    scope = prefixes(scope) or ["."]
    exclude = prefixes(exclude)
    files, modes, omitted, links = {}, {}, {}, {}
    branch = None if commit else git(root, "symbolic-ref", "-q", "HEAD", optional=True).decode().strip()
    index_hash = None
    if commit:
        entries = records(git(root, "ls-tree", "-rz", head))
        # One cat-file process for the tree. Git object names come from ls-tree.
        process = subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=git_env())
        try:
            for entry in entries:
                header, raw_path = entry.split(b"\t", 1)
                mode, kind, oid = header.split()
                name = os.fsdecode(raw_path)
                if matches(name, exclude):
                    continue
                if kind != b"blob" or mode not in (b"100644", b"100755"):
                    omitted[name] = "non-regular Git entry"
                    continue
                relative(name)
                process.stdin.write(oid + b"\n")
                process.stdin.flush()
                object_id, object_type, size = process.stdout.readline().split()
                data = process.stdout.read(int(size))
                if object_id != oid or object_type != b"blob" or process.stdout.read(1) != b"\n":
                    raise ValueError("incomplete Git blob")
                files[name] = digest(data)
                modes[name] = mode.decode()
                if materialize is not None:
                    dest = safe_path(Path(materialize), name)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as dst:
                        dst.write(data)
        finally:
            process.stdin.close()
            process.stdout.close()
            process.wait()
        changed = set(files) if not base_id else {os.fsdecode(p) for p in records(
            git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base_id, head, "--"))}
    else:
        index = git(root, "ls-files", "--stage", "-z")
        index_hash = digest(b"\0".join(entry for entry in records(index)
                                       if not matches(os.fsdecode(entry.split(b"\t", 1)[1]), exclude)))
        tracked = {os.fsdecode(entry.split(b"\t", 1)[1]) for entry in records(index)}
        untracked = {os.fsdecode(p) for p in records(git(root, "ls-files", "--others", "--exclude-standard", "-z"))}
        for name in sorted(tracked | untracked):
            if matches(name, exclude):
                continue
            try:
                path = safe_path(root, name)
                mode = path.stat().st_mode
                if not stat.S_ISREG(mode):
                    omitted[name] = "non-regular filesystem entry"
                    continue
                with path.open("rb") as stream:
                    h = hashlib.sha256()
                    for block in iter(lambda: stream.read(1 << 20), b""):
                        h.update(block)
                files[name] = h.hexdigest()
                modes[name] = "100755" if mode & stat.S_IXUSR else "100644"
            except ExcludedLink as exc:
                # Never open or resolve the destination, including a link in a parent component.
                omitted[name] = str(exc)
                try:
                    links[name] = digest(os.fsencode(os.readlink(exc.path)))
                except OSError:
                    omitted[name] = "symbolic link unavailable"
            except FileNotFoundError:
                continue
            except (ValueError, OSError) as exc:
                omitted[name] = str(exc)
        changed = set(untracked)
        if base_id:
            changed.update(os.fsdecode(p) for p in records(
                git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base_id, "--")))
        else:
            changed.update(tracked)
    changed = sorted(p for p in changed if matches(p, scope) and not matches(p, exclude))
    result = dict(schema_version=1, runtime_version=VERSION, root=str(root), head=head, base=base_id,
                  branch=branch, overlay="commit" if commit else "worktree", scope=scope,
                  exclude=exclude, diff=diff, index=index_hash, files=files, modes=modes, omitted=omitted,
                  changed=changed, selected=changed if diff else sorted(p for p in files if matches(p, scope)))
    if links:
        result["link_digests"] = links
    result["id"] = source_id(result)
    return result


def uncertain_inventory(snap):
    return any(path not in snap.get("link_digests", {}) for path in snap["omitted"])


def external_dir(value, repo):
    target = Path(value).resolve()
    root = Path(repo).resolve()
    if target == root or root in target.parents:
        raise ValueError("choose an output directory outside the reviewed repository")
    target.mkdir(parents=True, exist_ok=True)
    return target


def atomic_text(path, text):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8",
                                     newline="\n") as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(text)
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)
