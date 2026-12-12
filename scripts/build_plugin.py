"""Assemble a reproducible skills-only ZIP for submission in Codex format."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_repo import validate_manifests


def build(output):
    errors = []
    validate_manifests(errors)
    if errors:
        raise ValueError("\n".join(errors))
    manifest = ".codex-plugin/plugin.json"
    interface = json.loads((ROOT / manifest).read_bytes())["interface"]
    names = {manifest, "LICENSE"}
    names.update(interface[key][2:] for key in ("composerIcon", "composerIconDark", "logo", "logoDark"))
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "skills/"], cwd=ROOT)
    names.update(name.decode("utf8") for name in tracked.split(b"\0") if name)
    files = {}
    for name in sorted(names):
        path = ROOT / name
        if not path.is_file() or path.resolve() != path or not path.is_relative_to(ROOT):
            raise ValueError(f"expected a regular distribution file: {name}")
        files[name] = path.read_bytes()
    with ZipFile(output, "x") as package:
        for name, data in files.items():
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new ZIP path")
    build(cli.parse_args().output)
