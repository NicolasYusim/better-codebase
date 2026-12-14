"""Run the six named public checkout experiments without a model or a network."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_diet import DietTest


def main():
    names = [name for name in unittest.defaultTestLoader.getTestCaseNames(DietTest)
             if name.startswith(tuple(f"test_{letter}_" for letter in "abcdef"))]
    if len(names) != 6:
        raise ValueError("expected six paired protocols")
    for name in names:
        result = DietTest(name).run()
        if not result.wasSuccessful() or result.skipped:
            raise AssertionError(result.errors + result.failures + result.skipped)
        print(name[5:], "passed", flush=True)


if __name__ == "__main__":
    main()
