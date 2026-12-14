# Read a decision

An attempt records what happened at one moment. A selection describes what the session can support now. A previously accepted attempt can remain in the history after a reviewer suspends its selection.

| Result | Meaning | Next step |
| --- | --- | --- |
| Accepted | The candidate met the recorded contract | Inspect the current selection and application patch |
| Unverified | Evidence is missing, incomplete or inconsistent | Resolve the gap or verify the input before applying |
| Rejected | A check failed or the proposal was declined | Read the reason, then test a repair |

## Two different failures

- [Compare patches](https://nicolasyusim.github.io/better-codebase/#patch=B&step=extended). The input is −1. Patch B returns −2.
- [Replay a retained input](https://nicolasyusim.github.io/better-codebase/#patch=B&step=basic&chapter=replay&case=3). A different patch rejects −1 but returns −4 for −2. The latter input must survive the next recheck.

Matching results apply only to the cases exercised. A timeout leaves a question open. Contradictory outcomes on identical declared inputs require investigation. A failure on a different input can be a deterministic boundary error.

## Sharing

A complete report may include private code, paths and verification output. Inspect any export. The counts-only summary omits source and command output. An image can still reveal topology or a typed caption even with labels hidden. A saved report describes a snapshot. Recheck the live session before making an application decision.

Read [Troubleshooting](Troubleshooting.md) for stale evidence and recovery.

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.2)
