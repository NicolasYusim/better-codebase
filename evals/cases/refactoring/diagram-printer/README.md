# DiagramPrinter refactoring fixture

The fixture uses the Python version of Emily Bache's refactoring exercise on the `with_tests` branch at commit `3ac55fd8966b290989aa63c938fce0fa4260237d`. The upstream instructions identify `DiagramPrinter.print_diagram` and `DiagramPhysicalPrinter.do_print` as the two methods to improve. The application exercises the `DiagramPrinter` public methods. The simulated external libraries include methods that raise when used directly in a unit test. [Pinned upstream source](https://github.com/emilybache/DiagramPrinter-Refactoring-Kata/tree/3ac55fd8966b290989aa63c938fce0fa4260237d/python) · [Upstream instructions](repo/KATA.md) · [MIT license](repo/LICENSE)

All 16 tracked files in the upstream `python/` subtree appear at the root of `repo/`. The study also copies the upstream root `LICENSE` and `README.md` verbatim as `repo/LICENSE` and `repo/KATA.md`. All participants receive the same 18-file baseline. The Python source and tests required no preparation patch. The public suite comprises eight pytest tests, including PDF and spreadsheet routing and a physical print through injected spies. Each passed on both a fresh upstream extraction and the prepared fixture with Python and pytest.

| Snapshot | Identity |
| --- | --- |
| Upstream `python/` Git tree | `367c4330f52b66b47da0a99175910a3697c79586` |
| Upstream `python/` file inventory, SHA-256 | `fa252ac7b8743c16c3eaee8e1fe05e3b918fcb7c3e886e6d3bceff8fe6b3aeba` |
| Prepared 18-file inventory, SHA-256 | `74d531b09272f6d7f6e5f5dd33c094a87298ea743f233cfc08de1a98241cc727` |

The SHA-256 values use the sorted path-to-file-digest map serialized by [the inventory helper](../../../inventory.py). To reproduce the prepared tree, run these commands from the Better Codebase repository root in the study's Python environment.

```sh
STUDY_TMP=$(mktemp -d)
REV=3ac55fd8966b290989aa63c938fce0fa4260237d
git clone --single-branch --branch with_tests https://github.com/emilybache/DiagramPrinter-Refactoring-Kata.git "$STUDY_TMP/upstream"
mkdir "$STUDY_TMP/fixture"
git -C "$STUDY_TMP/upstream" archive "${REV}:python" | tar -x -C "$STUDY_TMP/fixture"
git -C "$STUDY_TMP/upstream" show "${REV}:LICENSE" > "$STUDY_TMP/fixture/LICENSE"
git -C "$STUDY_TMP/upstream" show "${REV}:README.md" > "$STUDY_TMP/fixture/KATA.md"
(cd "$STUDY_TMP/fixture" && python -B -m pytest -p no:cacheprovider -q tests)
PYTHONPATH=evals python -B -c 'import sys; from inventory import file_map, fingerprint; print(fingerprint(file_map(sys.argv[1])))' "$STUDY_TMP/fixture"
```
