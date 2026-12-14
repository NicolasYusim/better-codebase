# Follow one change through its callers

Open the [checkout report](https://nicolasyusim.github.io/better-codebase/report.html). The map represents the original checkout. The reduction history is a separate recorded comparison.

| View | Try this |
| --- | --- |
| [Map](https://nicolasyusim.github.io/better-codebase/report.html) | Select `pricing.py`, then `total()`. Filter the connections by relation. |
| [Orbit](https://nicolasyusim.github.io/better-codebase/report.html#mode=orbit) | Rotate the neighborhood of the focused symbol and inspect its neighbors. |
| [Trace](https://nicolasyusim.github.io/better-codebase/report.html#mode=trace&step=2) | Follow `charge()` to `total()`. Verify the call at `checkout.py:5`. |
| [Module atlas](https://nicolasyusim.github.io/better-codebase/universe.html) | Select a runtime module and follow an import to its source line. |

## Build a local report

Set `BC` to the absolute path of the [entry point](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/skills/better-codebase/runtime/bc.py) and `PROJECT` to a trusted checkout with an uncommitted diff.

```sh
RUN="$(mktemp -d)"
python3 "$BC" review --repo "$PROJECT" --base HEAD --diff --graph build --out "$RUN"
python3 "$BC" query --report "$RUN/report.json" --operation impact
python3 "$BC" recheck --repo "$PROJECT" --report "$RUN/report.json"
```

Open `report.html` in that directory. Give standalone maps their own output directories. Check unresolved calls, inventory-only files, extraction limits and traversal bounds before concluding that a caller is unaffected. A static relationship is a lead. Validate runtime behavior through public callers.

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.2)
