"""One byte inventory for review capture and verification (including 0.2.0 captures)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat


# These technical entries are excluded by basename at every level during copy and verification.
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", ".git")


def file_map(directory, *, ignore=IGNORE):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"expected a regular source directory: {directory}")

    def fail(error):
        raise error

    entries = {}
    for parent, dirs, names in os.walk(directory, onerror=fail):
        parent = Path(parent)
        dirs[:] = sorted(set(dirs) - set(ignore(parent, dirs)))
        for name in [*dirs, *sorted(set(names) - set(ignore(parent, names)))]:
            path = parent / name
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ValueError(f"symlink in evaluation inputs: {path.relative_to(directory)}")
            if stat.S_ISREG(mode):
                entries[path.relative_to(directory).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
            elif not stat.S_ISDIR(mode):
                raise ValueError(f"non-regular entry in evaluation inputs: {path.relative_to(directory)}")
    return entries


def fingerprint(entries):
    # Keep the original canonical serialization so historical source digests still verify.
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()
