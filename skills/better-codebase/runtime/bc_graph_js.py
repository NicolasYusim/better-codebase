"""Run the bundled structural extractor with an explicitly selected local TypeScript compiler."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

EXTENSIONS = (".js", ".jsx", ".cjs", ".mjs", ".ts", ".tsx", ".cts", ".mts")
BACKEND_VERSION = "1"
TYPESCRIPT_VERSION = "5.9.3"
# SHA-256 of lib/typescript.js in the official typescript@5.9.3 npm tarball.
COMPILER_DIGEST = "3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675"


def _environment():
    return {k: v for k, v in os.environ.items() if k.upper() in
            {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}}


def _compiler(roots):
    value = os.environ.get("BETTER_CODEBASE_TYPESCRIPT")
    if value is not None:
        if not value or not Path(value).is_absolute():
            raise ValueError("BETTER_CODEBASE_TYPESCRIPT must be an absolute path to typescript@5.9.3 lib/typescript.js")
        return Path(value).resolve(strict=True)
    tsc = shutil.which("tsc")
    if tsc:
        launcher = Path(tsc).resolve()
        # npm POSIX symlink, Windows local .cmd shim, Windows global .cmd shim.
        for candidate in (launcher.parent.parent / "lib/typescript.js",
                          launcher.parent.parent / "typescript/lib/typescript.js",
                          launcher.parent / "node_modules/typescript/lib/typescript.js"):
            compiler = candidate.resolve()
            if compiler.is_file() and not any(compiler.is_relative_to(root) for root in roots):
                return compiler
    raise ValueError("no external TypeScript compiler found; set BETTER_CODEBASE_TYPESCRIPT to typescript@5.9.3 lib/typescript.js")


def _tools(*roots):
    roots = [Path(r).resolve() for r in roots if r is not None]
    compiler = _compiler(roots)
    executable = shutil.which("node")
    if not executable:
        raise ValueError("Node.js executable unavailable")
    node = Path(executable).resolve(strict=True)
    if any(p.is_relative_to(root) for p in (compiler, node) for root in roots):
        raise ValueError("choose a toolchain outside the analyzed source directory")
    if hashlib.sha256(compiler.read_bytes()).hexdigest() != COMPILER_DIGEST:
        raise ValueError("incompatible compiler; expected the official typescript@5.9.3 lib/typescript.js")
    return node, compiler


def runtime_versions(timeout=10, source_root=None):
    versions = dict(extractor=BACKEND_VERSION, typescript="unavailable", node="unavailable", available=False)
    try:
        node, _ = _tools(source_root)
        result = subprocess.run([node, "--version"], env=_environment(), capture_output=True, check=True,
                                text=True, timeout=timeout)
        versions.update(typescript=TYPESCRIPT_VERSION, node=result.stdout.strip(), available=True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        versions["reason"] = str(exc)
    return versions


def extract(root, files, timeout=60, source_root=None):
    inputs = sorted(name for name in files if name.lower().endswith(EXTENSIONS))
    result = dict(inputs=[], nodes=[], edges=[], diagnostics=[])
    if not inputs:
        return result
    root = Path(root).resolve(strict=True)
    try:
        node, compiler = _tools(root, source_root)
        worker = Path(__file__).with_name("js_worker.cjs").resolve()
        run = subprocess.run([node, str(worker), str(compiler)], cwd=worker.parent, env=_environment(),
                             input=json.dumps({"root": str(root), "files": inputs}), capture_output=True,
                             encoding="utf-8", errors="replace", timeout=timeout)
        if run.returncode:
            raise ValueError(run.stderr.strip()[-1800:] or "compiler worker failed")
        result = json.loads(run.stdout)
        if not isinstance(result, dict) or not all(isinstance(result.get(k), list)
                                                   for k in ("inputs", "nodes", "edges", "diagnostics")):
            raise ValueError("malformed compiler worker response")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return dict(inputs=[], nodes=[], edges=[], diagnostics=[f"JS/TS source inspection required: {exc}"])
    return result
