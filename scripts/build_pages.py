"""Assemble the public checkout demo from reviewed, portable artifacts only."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DIET = ROOT / "examples/diff-diet"
REVIEW = ROOT / "examples/review"
RUNTIME = ROOT / "skills/better-codebase/runtime"
sys.path.insert(0, str(RUNTIME))
from bc_core import VERSION
from bc_render import ASSETS, identity, render_html
from bc_review import validate_report


def module_atlas():
    """Extract only shipped Python files. Do not include checkout metadata or private reports."""
    from bc_graph_python import extract
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py"], cwd=RUNTIME)
    names = sorted(name for name in tracked.decode().split("\0") if name and "/" not in name
                   and Path(name).stem.isidentifier() and not (RUNTIME / name).is_symlink())
    graph = extract(RUNTIME, names)
    files = {n["id"]: n["path"] for n in graph["nodes"]}
    edges = set()
    for e in graph["edges"]:
        if e["relation"] in ("imports_from", "imports") and e["resolution"] == "resolved":
            a, b = files[e["source"]], files[e["target"]]
            if a in names and b in names and a != b:
                edges.add((a,b,e["evidence"]["line"]))
    return json.dumps(dict(files=names, links=sorted(edges), version=VERSION))


def build(out, *, offline=False):
    data = json.loads((DIET / "results.json").read_bytes())
    report = json.loads((REVIEW / "report.json").read_bytes())
    validate_report(report)
    if not (report["tool_version"] == data["version"] == json.loads((ROOT / "plugin.json").read_bytes())["version"] == VERSION):
        raise ValueError("replay the examples with the release runtime")
    if (report["snapshot"]["root"] != "repo" or report["diet"]["source"]["root"] != "repo" or
            report["graph"]["versions"]["Python"]["python"] != "withheld"):
        raise ValueError("expected the portable checkout example")
    if render_html(report) != (REVIEW / "report.html").read_text(encoding="utf8"):
        raise ValueError("published HTML and report JSON differ")
    out.mkdir(parents=True)
    demo = ROOT / "demo"
    page = (demo / "index.html").read_text(encoding="utf8")
    player = "" if offline else (demo / "cinema.html").read_text(encoding="utf8").strip()
    films = "https://nicolasyusim.github.io/better-codebase/media.html" if offline else "media.html"
    page = page.replace("{{cinema}}", player).replace("{{films}}", films)
    for key, value in identity().items():
        page = page.replace("@@" + key + "@@", value)
    page = page.replace("@@THEME_JS@@", (ASSETS / "theme.js").read_text(encoding="utf8"))
    for file in ("demo.css", "demo.js", "optics.js", "showcase.css", "showcase.js", "chapters.js", "chapters.css"):
        page = page.replace("{{" + file + "}}", (demo / file).read_text(encoding="utf8"))
    page = page.replace("{{results}}", json.dumps(data, ensure_ascii=True).replace("<", "\\u003c"))
    (out / "index.html").write_text(page, encoding="utf8", newline="\n")
    shutil.copyfile(REVIEW / "report.html", out / "report.html")
    shutil.copyfile(ROOT / "assets/preview.png", out / "preview.png")
    shutil.copyfile(DIET / "results.json", out / "results.json")
    pages = ("universe",) if offline else ("media", "universe")
    for name in pages:
        page = (demo / (name+".html")).read_text(encoding="utf8")
        for key, value in identity().items():
            page = page.replace("@@"+key+"@@",value)
        if name == "media":
            sizes = {f.stem: f"{f.stat().st_size / 1e6:.1f} MB" for f in (ROOT/"assets/media").glob("*.mp4")}
            page = page.replace("{{sizes}}", json.dumps(sizes, sort_keys=True))
        page = page.replace("{{atlas}}",module_atlas()).replace("{{version}}",VERSION)
        (out / (name+".html")).write_text(page,encoding="utf8",newline="\n")
    artwork = {
        "media": ("cover.jpg",
                  "launch.jpg", "vertical.jpg", "architecture.jpg", "walkthrough.jpg",
                  *(name + suffix for name in ("launch", "vertical", "loop", "walkthrough", "architecture")
                    for suffix in (".mp4", ".vtt"))),
        "gallery": ("map.jpg", "orbit.jpg", "trace.jpg", "variants.jpg", "atlas.jpg"),
    }
    if offline:
        del artwork["media"]
    for folder, names in artwork.items():
        (out / folder).mkdir()
        for name in names:
            source = ROOT / "assets" / folder / name
            if source.resolve() != source or not source.is_file():
                raise ValueError(f"expected regular release asset {name}")
            shutil.copyfile(source, out / folder / name)
    sources = [ROOT / "LICENSE", DIET / "replay.py", DIET / "matrix.py", REVIEW / "observation.json"]
    fixture = ROOT / "evals/cases/diet/public-checkout/repo"
    sources += [fixture / p for p in ("checkout.py", "pricing.py", "tests/test_pricing.py")]
    # Only tracked distribution files. Neither private captures nor local dependencies belong here.
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "skills/better-codebase/runtime/"], cwd=ROOT)
    sources += [ROOT / name for name in tracked.decode().split("\0") if name]
    with ZipFile(out / "replay.zip", "w") as archive:
        for path in sources:
            if path.is_symlink() or path.resolve() != path or not path.is_file():
                raise ValueError("expected regular distribution files")
            archive.writestr(ZipInfo(path.relative_to(ROOT).as_posix()), path.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory to publish")
    parser.add_argument("--offline", action="store_true", help="link to the live films instead of bundling a player and video files")
    args = parser.parse_args()
    build(args.output.resolve(), offline=args.offline)
