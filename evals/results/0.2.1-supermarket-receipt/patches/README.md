# Participant patches

These 14 byte-identical Git patches contain every nonempty edit from the series. Six A refactors and one B refactor reached the HTML follow-up. The eleven timed-out reviews produced no source edits. A refactor patch applies to the prepared fixture. Its follow-up patch applies to that trajectory's refactored tree. The [manifest](manifest.json) names both Git trees and SHA-256 values.

To inspect the prespecified first block's completed A trajectory, run from the Better Codebase checkout. Use a fresh destination.

```sh
ROOT="$PWD"
P="$ROOT/evals/results/0.2.1-supermarket-receipt/patches"
cp -R "$ROOT/evals/cases/refactoring/supermarket-receipt/repo" /tmp/receipt-block-01-A
cd /tmp/receipt-block-01-A
git init -q
git -c core.autocrlf=false add -f .
git apply --index --binary "$P/block-01-A-refactor.patch"
git write-tree
git apply --index --binary "$P/block-01-A-followup.patch"
git write-tree
```

Compare the two tree IDs with the manifest. The [study record](../README.md) covers all arms and the first-block B and C timeouts.

To verify all 14 patches, recreate the pinned venv from the study procedure and run the following from the Better Codebase checkout. The post-study verifier reconstructs each expected Git tree and repeats all public and independent checks on disposable copies. It uses no model services or private transcripts.

```sh
/tmp/receipt-study-venv/bin/python -B evals/results/0.2.1-supermarket-receipt/patches/replay.py --out /tmp/receipt-patch-verification
```
