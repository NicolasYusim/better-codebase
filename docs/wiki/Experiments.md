# What the experiments establish

Start with the claim you want to test. The first two studies are deterministic runtime checks. The other studies report historical agent sessions.

| Study | Result | Limit |
| --- | --- | --- |
| [Retaining verified inputs](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/evals/results/0.3.2-inputs/README.md) | Six protocols passed, including timeout recovery and budget preflight | Synthetic checkout, injected timeout |
| [Selection rechecks](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/evals/results/0.3.1-retention/README.md) | 12 seeded regressions blocked and 12 correct controls retained | Constructed Python tasks |
| [Patch reduction](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/evals/results/0.3.0-reductions/README.md) | 18 patches passed. All three groups had the same median change size | Verification took extra time |
| [Quick Review](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/evals/results/0.2.3-quick-review/README.md) | Median time fell from 75.1 to 47.7 seconds. The ordinary agent took 35.3 seconds | Six tasks per group |
| [Six-item offer](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/evals/results/0.2.2-six-for-amount/README.md) | All 24 follow-up changes passed | One business rule |

## Reproduce locally

From the v0.3.2 checkout, use Git and Python 3.10 or later.

```sh
python3 -B evals/experiments/verified_inputs.py
python3 -B evals/experiments/retain_case.py fixtures
```

These commands use temporary repositories and require no model account. Compare their output to the linked control files. The historical measurements describe those runs only. A passing suite cannot establish equivalence on unknown inputs.

[All published studies](https://github.com/NicolasYusim/better-codebase/blob/v0.3.2/README.md#reproducible-evals)

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.2)
