"""Pass reviewed Ruby bytes to the bundled Ripper visitor without loading project code."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from bc_core import safe_path

EXTRACTOR = "ripper-1"
WORKER = Path(__file__).with_name("ruby_structure.rb").resolve()


def _invoke(args, payload, timeout, excluded=()):
    roots = [Path(root).resolve() for root in excluded if root is not None]
    paths = [Path(entry) for entry in os.get_exec_path() if Path(entry).is_absolute()]
    paths = [path for path in paths if not any(path.resolve().is_relative_to(root) for root in roots)]
    binary = None
    for directory in paths:
        # An explicit path avoids Windows implicitly searching the current directory.
        found = shutil.which(str(directory / ("ruby.exe" if os.name == "nt" else "ruby")))
        if found and not any(Path(found).resolve().is_relative_to(root) for root in roots):
            binary = str(Path(found).resolve())
            break
    if not binary:
        raise ValueError("Ruby interpreter unavailable; .rb files require host Ruby with stdlib Ripper")
    # Avoid RUBYOPT, RUBYLIB, bundler, user gems and files in the project's working directory.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "SystemRoot", "WINDIR", "TMP", "TEMP", "TMPDIR")
           if key in os.environ}
    env["PATH"] = os.pathsep.join(map(str, paths))
    with tempfile.TemporaryDirectory(prefix="bc-ripper-") as directory:
        result = subprocess.run([binary, "--disable=gems", str(WORKER), *args], input=payload,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=directory,
                                timeout=timeout)
    if result.returncode:
        raise ValueError("Ruby parser failed: " + result.stderr.decode("utf8", errors="replace")[-800:])
    return json.loads(result.stdout)


def runtime_versions(timeout=10, *, source_root=None):
    try:
        versions = _invoke(["--version"], None, timeout, (source_root,))
        return {"available": True, "extractor": EXTRACTOR, **versions}
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "ruby": "unavailable", "extractor": EXTRACTOR, "reason": str(exc)}


def extract(root, files, timeout=60, *, source_root=None):
    root = Path(root).resolve()
    names = sorted(files)
    for name in names:
        safe_path(root, name)
    payload = json.dumps({"root": str(root), "files": names}, ensure_ascii=True).encode("ascii")
    return _invoke([], payload, timeout, (root, source_root))
