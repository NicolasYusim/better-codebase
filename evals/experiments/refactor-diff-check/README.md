# Reproduce the shared-review refactor comparison

The [frozen design](design.md) defines the primary old-versus-new comparison, ordinary Sol control, sample size, judge eligibility, ties and masking. Read the common [checkout review](reviews/receipt.md) or [printing review](reviews/diagram.md) to see the actual material supplied to all three treatments on that fixture. The [judging instruction](prompts/judge.md) asks for concrete evidence from each submitted patch.

## Local replay

Use the kata Python environment with the [locked dependencies](../supermarket-receipt/requirements.lock). From the repository root, run the following after the result bundle is available. This uses the bundled patches and acceptance checks and requires no model calls.

```sh
python -B evals/experiments/refactor-diff-check/export_results.py \
  --replay evals/results/refactor-diff-check/data
```

## New live series

Use a sandbox that supports the study runner, the Codex CLI, an authenticated profile with access to the model in the design, and the locked Python environment above. Start in a full clone containing the `v0.2.1` tag. The following commands prepare a separate checkout and leave the source repository untouched.

The baseline uses the v0.2.1 skills with the safe implementation reference from v0.2.0. The temporary checkout below reconstructs that combination. Its inventory must match the recorded baseline before any model calls. The published protocol omits the host environment and records the digest of its original private copy.

```sh
set -e
RUN=$(mktemp -d)
git clone --quiet --no-local --single-branch --branch v0.2.1 . "$RUN/repo"
cd "$RUN/repo"
REF=skills/better-codebase/references/safe-implementation.md
git restore --source=v0.2.0 --staged -- "$REF"
BASE=$(git -c user.name=Fixture -c user.email=fixture@example.invalid commit-tree "$(git write-tree)" -m "Study baseline")
git restore --source=HEAD --staged -- "$REF"
git replace -f fa9295a74bf51c83bcb6ed680dfe2716bc2daee0 "$BASE"

STUDY=evals/experiments/refactor-diff-check
SERIES=.local-evals/my-shared-review-series
python -B "$STUDY/protocol.py" freeze "$SERIES"
python -B - "$SERIES/protocol.json" <<'PY'
import json
import sys
from pathlib import Path

archived = json.loads(Path("evals/results/refactor-diff-check/data/protocol.json").read_bytes())
fresh = json.loads(Path(sys.argv[1]).read_bytes())
expected_inputs = {**archived["inputs"], **archived.get("published_input_sha256", {})}
if fresh["inputs"] != expected_inputs:
    raise SystemExit("Study input mismatch.")
for field in ("skills", "source"):
    if fresh[field] != archived[field]:
        raise SystemExit(f"Mismatch in {field}. Stop before starting the live series.")
PY
python -B "$STUDY/implement.py" "$SERIES" receipt
python -B "$STUDY/implement.py" "$SERIES" diagram
python -B "$STUDY/blind.py" "$SERIES" receipt
python -B "$STUDY/blind.py" "$SERIES" diagram
python -B "$STUDY/export_results.py" "$SERIES" /tmp/my-shared-review-bundle
```

The two kata streams may run concurrently. Each stream runs its 18 submissions in frozen order. Each judge sees one kata block with its own balanced alias order. The salted alias commitment is written at freeze. The exporter verifies both batches of sealed ballots before releasing the key and decoding the rankings. Use a fresh export destination. Keep the private series directory if you need the traces after the temporary checkout expires. They contain host-specific paths and belong outside the distributable bundle.
