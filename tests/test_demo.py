"""Reproduce the published checkout data from the actual downloadable kit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class DemoTest(unittest.TestCase):
    def test_offline_release_links_to_films_without_bundling_them(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "offline"
            subprocess.run([sys.executable, "-B", str(ROOT / "scripts/build_pages.py"),
                            "--offline", str(out)], check=True)
            self.assertFalse((out / "media").exists())
            self.assertFalse((out / "media.html").exists())
            self.assertTrue((out / "replay.zip").is_file())
            page = (out / "index.html").read_text(encoding="utf8")
            self.assertIn('href="https://nicolasyusim.github.io/better-codebase/media.html#launch"', page)
            self.assertNotIn("<video", page)
            self.assertNotIn('href="media.html', page)

    def test_release_archive_replays_the_matrix(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp).resolve()
            public = work / "site"
            subprocess.run([sys.executable, "-B", str(ROOT / "scripts/build_pages.py"), str(public)],
                           check=True, cwd=work)
            self.assertEqual({p.name for p in public.iterdir()}, {"index.html", "report.html", "results.json", "replay.zip", "preview.png", "media.html", "universe.html", "media", "gallery"})
            self.assertEqual((public / "preview.png").read_bytes(), (ROOT / "assets/preview.png").read_bytes())
            self.assertIn('property="og:image" content="https://nicolasyusim.github.io/better-codebase/preview.png"',
                          (public / "index.html").read_text(encoding="utf8"))
            self.assertEqual({p.stem for p in (public / "media").glob("*.mp4")},
                             {"launch", "vertical", "walkthrough", "loop", "architecture"})
            self.assertEqual({p.stem for p in (public / "media").glob("*.jpg")},
                             {"cover", "launch", "vertical", "walkthrough", "architecture"})
            films = (public / "media.html").read_text(encoding="utf8")
            self.assertNotIn("/releases/download/", films)
            self.assertNotIn("media kit", films.lower())
            for name in ("media.html", "universe.html"):
                page = (public / name).read_text(encoding="utf8")
                self.assertNotIn("{{atlas}}", page)
                self.assertNotIn("{{version}}", page)
                self.assertNotIn("@@FONTS@@", page)
            self.assertIn('"bc_diet.py", "bc_diet_journal.py"', (public / "universe.html").read_text(encoding="utf8"))
            kit = work / "kit"
            with ZipFile(public / "replay.zip") as archive:
                self.assertIn("LICENSE", archive.namelist())
                self.assertTrue(all(not Path(p).is_absolute() and ".." not in Path(p).parts for p in archive.namelist()))
                archive.extractall(kit)
            output = work / "replayed.json"
            subprocess.run([sys.executable, "-B", "examples/diff-diet/matrix.py", str(output)], cwd=kit, check=True)
            results = json.loads(output.read_bytes())
            self.assertEqual(results, json.loads((public / "results.json").read_bytes()))
            self.assertEqual(results["retained"]["output"], "charge(-2) returned -4")
            self.assertEqual(results["retained"]["selections"], ["accepted", "unverified", "unverified", "accepted"])
            rows = results["variants"]
            self.assertEqual({name: [row[k]["status"] for k in ("basic", "extended")] for name, row in rows.items()},
                             {"inline": ["accepted", "accepted"], "zero": ["accepted", "rejected"],
                              "remove": ["rejected", "rejected"]})
            self.assertEqual(rows["zero"]["extended"]["checks"]["negative"]["output"], "charge(-1) returned -2")
            self.assertEqual(rows["zero"]["gap"]["status"], "unverified")
            self.assertIn("negative quantities", rows["zero"]["gap"]["reason"])
            prior = rows["zero"]["gap"]["prior"]
            self.assertEqual(prior["status"], "rejected")
            self.assertEqual(prior["checks"], [])
            self.assertIn(prior["limitations"][0], rows["zero"]["gap"]["reason"])
            self.assertEqual(rows["zero"]["gap"]["checks"], rows["zero"]["basic"]["checks"])
            late = rows["zero"]["basic"]["late_flag"]
            self.assertEqual(late["status"], "unverified")
            self.assertEqual(late["attempts"], late["max_attempts"])
            self.assertEqual(late["checks_used"], late["max_checks"])
            self.assertEqual(late["journal_revision"], 2)

    def test_public_graph_and_report_agree(self):
        review = ROOT / "examples/review"
        report = json.loads((review / "report.json").read_bytes())
        self.assertEqual(report["graph"], json.loads((review / "graph.json").read_bytes()))
        self.assertEqual(report["impact"]["traversal"], "exhausted_index")
        self.assertEqual(report["impact"]["indexed_candidates"], dict(changed_symbols=2, direct_consumer_paths=2))
        self.assertEqual(report["diet"]["application_patch"].encode(),
                         (ROOT / "examples/diff-diet/application.patch").read_bytes())
        self.assertEqual(report["diet"]["decisions"], json.loads((ROOT / "examples/diff-diet/decisions.json").read_bytes()))
        self.assertEqual({r["id"] for r in report["diet"]["baseline"]}, {"public", "invalid", "negative"})
        diet = report["diet"]
        self.assertEqual(diet["flags"][0]["snapshot"], diet["decisions"][0]["snapshot"])
        self.assertNotEqual(diet["selected_snapshot"], diet["flags"][0]["snapshot"])
        self.assertEqual(diet["journal_revision"], 4)
        self.assertEqual(diet["flags"][0]["requirement"], "negative")
        resolution = diet["decisions"][2]["resolution"]
        self.assertEqual(resolution["journal_revision"], 3)
        self.assertEqual(resolution["patch_sha256"], diet["decisions"][2]["proposal"]["patch_sha256"])
        self.assertIn("−2", resolution["evidence"][diet["flags"][0]["id"]])
