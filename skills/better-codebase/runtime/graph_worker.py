"""Local Python parser subprocess, isolated from repository imports and settings."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bc_graph_python import extract

if __name__ == "__main__":
    root, manifest, output = map(Path, sys.argv[1:])
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    output.write_text(json.dumps(extract(root, spec["paths"], spec["roots"])), encoding="utf-8")
