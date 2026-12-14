"""Replay one historical more-itertools change from a trusted local clone."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

PARENT = "c0ed9d187906d202b9276a0750b3c377584cb75f"
PATCH = "d71c4ad9f828117e609269701f6df10419ae90c8"
FIX = "af341af7fd98bd77246930eed7260ee64f83201e"
FILES = ("more_itertools/__init__.py", "more_itertools/more.py", "more_itertools/recipes.py",
         "tests/__init__.py", "tests/test_more.py", "LICENSE")


def probe(root):
    # Run each checkout in a separate interpreter without an installed library.
    import unittest
    sys.path.insert(0, root)
    import more_itertools as mi
    from tests import test_more

    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
                               for cls in (test_more.ReplaceTests, test_more.LocateTests,
                                           test_more.RlocateTests, test_more.WindowedTests))
    result = unittest.TestResult()
    suite.run(result)
    if result.skipped or not result.wasSuccessful():
        raise RuntimeError((result.skipped, result.failures, result.errors))

    def observe(data, width, matches=False):
        calls = []
        def predicate(*args):
            calls.append(len(args))
            return matches
        output = list(mi.replace(data, predicate, [9], window_size=width))
        return output, len(calls)

    return dict(tests=result.testsRun,
                empty=[observe([], n) for n in (1, 2, 3, 5)],
                supplied=[observe([None], n)[0] for n in (1, 2, 3, 5)],
                matching=observe([], 2, True)[0])


def replay(repo):
    for label, revision in (("parent", PARENT), ("patch", PATCH), ("repair", PATCH), ("upstream", FIX)):
        with tempfile.TemporaryDirectory() as tmp:
            for name in FILES:
                target = Path(tmp, name)
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(subprocess.check_output(
                    ["git", "--no-replace-objects", "-C", str(repo), "cat-file", "blob", revision + ":" + name]))
            if label == "repair":
                module = Path(tmp, "more_itertools/more.py")
                source = module.read_bytes()
                line = b"windows = windowed(it, window_size)"
                if source.count(line) != 1:
                    raise RuntimeError("expected one windowed call in replace")
                module.write_bytes(source.replace(line, b"windows = windowed(it, window_size, fillvalue=_marker)"))
            data = json.loads(subprocess.check_output(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--probe", tmp], cwd=tmp))
            expected = [[[], 0]] * 4
            if label == "patch":
                expected[1:] = [[[None], 1]] * 3
            elif label == "parent":
                expected[1:] = [[[], 1]] * 3
            match = [9] if label in ("parent", "patch") else []
            if (data["empty"] != expected or data["supplied"] != [[None]] * 4 or data["matching"] != match
                    or (label in ("patch", "repair") and data["tests"] != 28)):
                raise RuntimeError((label, data))
            print(label, json.dumps(data, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe(str(args.repo))))
    else:
        replay(args.repo)
