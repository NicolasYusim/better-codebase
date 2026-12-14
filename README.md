# Better Codebase

[<picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/media/cover.jpg"><img src="assets/media/replay.webp" width="100%" alt="Both patches passed. One was wrong. Test charge(-1) in the interactive demo."></picture>](https://nicolasyusim.github.io/better-codebase/)

**Both passed. One was wrong.**

Two patches cut the same eight lines down to four. Only one still rejected negative quantities.

Better Codebase helps you decide how much of an AI-generated diff to keep. **Diff Diet keeps declared test inputs and replays them against later patches.** Even a case that passed stays in the comparison.

**[Try the interactive demo ↗](https://nicolasyusim.github.io/better-codebase/#experiment)**　·　[Watch the 30s film](https://nicolasyusim.github.io/better-codebase/media.html#launch)　·　[Install](#install)

Codex · Claude Code · Mistral Vibe · Google Antigravity

[See a review on more-itertools](evals/results/0.3.3-more-itertools/README.md) · 28 tests passed. Why did an empty list turn into `[None]`?

## Diff Diet in one checkout

An agent adds a private helper to reject nonpositive quantities. You can inline the helper. Can you also simplify the condition?

```diff
-    if quantity < 1:
+    if quantity == 0:
         raise ValueError("quantity must be positive")
```

| Candidate | Test 3 and 0 | Also test −1 |
| --- | --- | --- |
| Inline the helper and keep the guard | Accepted | Accepted |
| Reject only zero | Accepted | Rejected |
| Remove the guard | Rejected | Rejected |

The second patch passes both initial checks. Yet `charge(-1)` returns `-2` instead of raising `ValueError`. **Accepted means the patch passed the agreed checks.** In the demo, flag the missing negative case for patch B. Both checks still pass, but the patch becomes **Unverified**. Running the missing check in a fresh capture reveals the regression and B becomes **Rejected**.

### What happens if the next test gets a different input?

A guard that rejects just −1 and zero passes the third check. Try −2 and the same function returns −4. With a [declared case file](skills/better-codebase/references/diff-diet.md#replay-failing-inputs), Diff Diet retains the failing input and retries it on later candidates. A later failure can also suspend an earlier selection. Run [`diet recheck`](skills/better-codebase/references/diff-diet.md#recheck-the-selection) to test that selection without submitting another patch. A real repair can pass both inputs.

Within a capture, the gap follows the resulting Git tree, even when a reviewer rejects the patch before checks run. Resubmitting the same code without the warning leaves it **Unverified**. A gap recorded after acceptance blocks application and report validation for that selection. You can still inspect the history and restore the original. A comment or formatting change still requires a separate review of the exact replacement against the recorded gaps. To verify the missing case, start a new capture and run the stronger checks on both the original and the candidate.

[Explore the original call graph](https://nicolasyusim.github.io/better-codebase/report.html) · [Inspect all seven runs](examples/diff-diet/results.json) · [Reproduce locally](#replay-the-demo)

After installing, try this in Codex on your own change.

```text
$better-codebase diet preview my checkout change. Keep the existing public errors and explain which edits I can drop.
```

A review is read-only by default. A preview tests candidates in disposable trees. Only an explicit `diet apply` writes the selected reduction to your checkout. Keeping the original patch is a valid result.

[Getting started](docs/wiki/Getting-Started.md) · [Client guides](docs/wiki/Client-Guides.md) · [Evidence guide](docs/wiki/Understanding-Evidence.md)

## Install

**Requirements** · Git and Python 3.10 or later for the local runtime. The `npx` commands also require Node.js and npm.

The Skills CLI installs the main skill, its local runtime and all seven specialists. From the project you want to review, select your client in the installer.

```sh
npx skills add NicolasYusim/better-codebase --skill '*'
```

To select Mistral Vibe or Antigravity explicitly, run this from the project you want to review. Keep the agent identifiers you use.

```sh
npx skills@1.10.0 add NicolasYusim/better-codebase --agent mistral-vibe antigravity antigravity-cli --skill '*' --yes
```

For a local installation, replace `NicolasYusim/better-codebase` with the path to your clone.

### Claude Code

Run these commands inside Claude Code.

```text
/plugin marketplace add NicolasYusim/better-codebase
/plugin install better-codebase@better-codebase
```

Start a review with `/better-codebase:better-codebase`. After a plugin update, run `/reload-plugins` or start a new session.

### Codex

Run these commands in a terminal.

```sh
codex plugin marketplace add NicolasYusim/better-codebase
codex plugin add better-codebase@better-codebase
```

Then open the repository you want to review in Codex and enter `$better-codebase` in the chat.

### Mistral Vibe

Open Vibe in the trusted project where you installed the skills. Run `/skills` to see the eight entries and enter `/better-codebase full src/billing/` to start a review. Run `/reload` if the session predates installation. [Vibe skills](https://docs.mistral.ai/vibe/code/cli/skills)

For a project-scoped native plugin, copy the checkout’s `plugin.json`, `LICENSE` and entire `skills/` directory into `.vibe/plugins/better-codebase/` in the target project. Run `/reload-plugins`, confirm the package in `/plugins` and invoke `/better-codebase:better-codebase`. Choose one install method per project so each skill appears once. [Vibe plugins](https://docs.mistral.ai/vibe/code/cli/plugins)

### Google Antigravity

The project install puts all eight skills under `.agents/skills/`. In the Antigravity app or CLI, enter `/better-codebase full src/billing/`. Use `/skills reload` in an existing CLI session. In the standalone IDE, open **Customizations** in the agent side panel to inspect installed skills and ask the agent to use `better-codebase` on the desired scope. [Antigravity skills](https://antigravity.google/docs/skills)

For a native plugin install across projects, point `agy` at your local checkout. The listing includes the enabled plugin, its version and the bundled skill names. Invoke the installed plugin with `/better-codebase:better-codebase`. [Antigravity plugins](https://antigravity.google/docs/plugins)

```sh
agy plugin install "/absolute/path/to/better-codebase"
agy plugin list --json
```

The four clients use the same review instructions and runtime. The host's sandbox and permission settings determine which files and commands a session can access.

## Use

Choose the scope first. A bare invocation starts a quick, read-only review. For a larger repository, naming a complete subsystem makes the coverage easier to judge.

- `quick` covers the requested scope or a complete slice chosen by risk. It reports up to seven high- or medium-impact findings.
- `full` covers the whole stated scope across the available specialists. It allows up to twenty findings and can include low-impact issues. If the entire repository is too large to inspect, the report names the boundary it actually covered.

For a quick chat review, the agent can capture a short inventory without building a graph or saving a report. It still checks that the source snapshot stayed stable and inspects callers directly.

Depth is separate from permission to edit. This Codex request reviews the billing subsystem.

```text
$better-codebase full src/billing/
```

Once you have a report, you can ask for a plan. The agent orders the selected changes, identifies what to check at each step and records where you could roll back. Planning stays read-only.

```text
$better-codebase plan findings 1, 3, and 4
```

To apply the findings you’ve chosen, request them explicitly.

```text
$better-codebase implement findings 1 and 3
```

Implementation is limited to selected findings or a change scope you’ve approved. A bare `implement` with no earlier report or clear scope stops after review and planning. The implementation protocol calls for preserving public contracts and rerunning the relevant checks after each material change. The same arguments work with the invocation for your client above. [Implementation protocol](skills/better-codebase/references/safe-implementation.md)

<a id="the-10-second-difference"></a>

## Why it is different

**A payment retry that can charge twice.** In the payment fixture, the gateway can accept a charge and time out before the caller receives a receipt. The retry loop creates a fresh idempotency key on each attempt. From the gateway’s point of view, the second attempt can look like a new payment. The existing test passes because its first request fails *before* the gateway accepts it. [Retry loop, lines 32–42](evals/cases/overengineering/payment-retries/repo/src/payment/retry.ts#L32-L42) · [Existing test](evals/cases/overengineering/payment-retries/repo/test/payment/retry.test.ts#L10-L26)

The expected review recommends reusing one key for the order. To verify the fix, let the gateway accept the first charge but time out before returning a receipt. Retry and check that only one charge was recorded. Splitting the payment service would still leave the key in the wrong place. [Expected finding and rejected refactors](evals/cases/overengineering/payment-retries/oracle.json)

**Two pricing functions worth keeping separate.** A customer discount and a supplier-funded rebate both use rates of 5% and 10%. One depends on years of loyalty and has a cap of 75. The other depends on quarterly volume and has a cap of 500. The rules have different owners. A shared calculator would make independent policy changes touch the same code. The expected review has zero actionable findings. [Customer discount](evals/cases/duplication/discount-policies/repo/src/pricing/customer_discount.py) · [Partner rebate](evals/cases/duplication/discount-policies/repo/src/pricing/partner_rebate.py) · [Expected decision](evals/cases/duplication/discount-policies/oracle.json)

## How it works

The [main skill](skills/better-codebase/SKILL.md) starts with the repository’s own instructions and checks. It records the baseline so that someone reading the report can tell which failures were already present. Quick review routes to owners using inspected contracts and risks. Full review accounts for every domain. The reviewer records inspected, inapplicable, unexamined or blocked areas and groups related observations under one root cause. A domain marked `Clear` was inspected and yielded no actionable finding.

<details>
<summary>What the seven specialists look for</summary>

- [Testing](skills/better-testing/SKILL.md) checks whether the tests protect the behaviour a change could break. A passing assertion on a mock can still leave the outcome untested.
- [Architecture](skills/better-architecture/SKILL.md) follows dependency direction and the boundaries a change crosses.
- [Maintainability](skills/better-maintainability/SKILL.md) traces local control flow and side effects that make a change hard to reason about.
- [Duplication](skills/better-duplication/SKILL.md) asks whether repeated code represents one rule that must stay in sync or separate rules with different owners.
- [Dependencies](skills/better-dependencies/SKILL.md) weighs the need for a package or upgrade against compatibility and migration cost.
- [Performance](skills/better-performance/SKILL.md) looks for measurements or an established complexity problem that justifies further work.
- [Simplicity](skills/better-simplicity/SKILL.md) challenges each proposed change, including abstractions suggested by the other specialists.

Each specialist can also be invoked on its own.

</details>

Each finding cites the relevant `file:line` and describes what the current code does. Related symptoms share one entry when the same fix would resolve them. The report ranks findings by impact first and rates reach, confidence and change risk separately. Confidence tells you how strong the diagnosis is. Change risk tells you what might break while acting on it.

Evidence has its own labels. A reproduced failure can justify `PROVEN`. A finding backed by a dependency path or by several locations in the code can qualify as `SUPPORTED` when the reviewer explains how the fault arises. An `INFERRED` risk belongs only in a full review and needs a concrete verification step. `PREFERENCE` covers matters of taste and is excluded from findings. If there’s too little evidence to justify a change, the reviewer can leave a question open or suggest what to measure. [Evidence and prioritisation rules](skills/better-codebase/references/evidence-model.md)

The final recommendation is `Implement now` when a high-confidence change has a safe, verified path. `Plan first` signals that the work needs more evidence or coordination. `No change` means there is no actionable finding in the inspected scope.

## Diff, map and local report

Ask the installed skill to review a diff, inspect callers or reduce a patch. For example:

```text
$better-codebase diff HEAD~1
$better-codebase map src/billing
$better-codebase diet preview the billing change and preserve its retry contract
```

For direct use, set `BC` to the installed orchestrator’s absolute `runtime/bc.py` path and `PROJECT` to the Git checkout. In a clone, the entry point is [skills/better-codebase/runtime/bc.py](skills/better-codebase/runtime/bc.py).

For quick routing in chat, run `python3 "$BC" review --repo "$PROJECT" --diff --brief`. The output includes the snapshot, counts, up to 12 paths, owner hints and coverage limits. The agent still needs to inspect the source and verify any finding.

For a saved report, set `RUN` to a dedicated directory outside the checkout.

```sh
python3 "$BC" review --repo "$PROJECT" --base HEAD --diff --graph build --out "$RUN"
python3 "$BC" query --report "$RUN/report.json" --operation impact
python3 "$BC" recheck --repo "$PROJECT" --report "$RUN/report.json"
```

The first command captures the diff and builds the graph together. Keep this directory for the same review. A standalone `map` writes its own reports, so give it a separate directory. Use the short command output to select owners and check traversal bounds. The host then reads the relevant code, records coverage and findings in a snapshot-bound observations file, and reruns review with `--observations`. Open `report.html` directly in a browser. In **Structure**, select a file to explore its module, then select a function to trace its incoming and outgoing relationships. Use the relation filter to isolate calls or imports, inspect the source lines on the right, and use **Back** to return to the previous map. The **Diff impact** view opens the same explorer around changed paths and affected consumers. Select **Present** to hide the panels and pin connections without moving nodes. Choose **Image** for a PNG or SVG preview. Names are hidden by default, but the structure and any caption you type remain visible. Check the preview before sharing.

**Explore the original checkout** · [Orbit](https://nicolasyusim.github.io/better-codebase/report.html#mode=orbit) rotates the local neighborhood around a selected function. [Trace](https://nicolasyusim.github.io/better-codebase/report.html#mode=trace) follows one static path through the source evidence. Inspect possible calls before relying on them.

[![The checkout dependency map in presentation mode, with possible calls highlighted and an unresolved reference to ValueError.](assets/dependency-map.png)](https://nicolasyusim.github.io/better-codebase/report.html)

For a Python project with additional import directories, add `--python-root path/to/modules` to `review` or `map`. Repeat it for each repository-relative root. Inspect ambiguous imports against the actual entry point. [Graph coverage and limits](skills/better-codebase/references/graph.md)

Choose **Export ZIP** to preview the archive. **Download summary** shares only counts as HTML and JSON. It separates review checks, baselines, independent checks, budget used, initial verdicts and later confirmations. **Download full report** includes the interactive HTML and its entire snapshot JSON. Keep it private. Paths, branches, patches, source, check output and reviewer notes can identify your project. Markdown stays beside the local report. Omit `--out` for stdout and no persistent cache. [Runtime and input format](skills/better-codebase/references/workflow.md) · [Interactive report](https://nicolasyusim.github.io/better-codebase/report.html)

Better Codebase builds its own directed graph from the captured source. The Python analyzer uses the standard library. Language adapters can use a local syntax parser to resolve imports, definitions and potential calls. Auto reuses a matching cache and map forces a rebuild. The report records which files the analyzers handled, along with unresolved targets and parser failures. [Supported languages, setup and queries](skills/better-codebase/references/graph.md)

Diff Diet freezes the original code and independent checks, then tests patches in disposable trees. Only explicit `diet apply` changes source files.

**Spotted a missing test after the final attempt?** Use the full `selected_snapshot` from the preview you reviewed.

```sh
python3 "$BC" diet flag --session "$SESSION" --snapshot "$SNAPSHOT" \
  --reason "Negative quantities remain untested"
```

The attempt stays **Accepted** in the history. The selection becomes **Unverified** and application is blocked. A flag costs no attempts or checks. Add `--requirement negative` if your contract defines that ID. A replacement needs [independent review evidence](skills/better-codebase/references/diff-diet.md#review-a-replacement). Cosmetic edits alone leave the gap open.

If a replacement passed every check and awaits only independent review, [confirm it with `diet resolve`](skills/better-codebase/references/diff-diet.md#confirm-a-checked-replacement) even after both budgets run out.

If you spot a gap on a pending replacement, pass its ID with `diet flag --candidate candidate-2` and its full candidate snapshot. A check that both passes and fails on the same snapshot blocks that snapshot. Investigate the inputs and capture again before trusting a retry.

**Using an earlier session** · Open earlier journals directly. Start a fresh format 8 capture to retain additional verified cases and retry unfinished declared inputs. A changed input can block application and live report export. Use `diet show` to inspect current gaps and the estimated recheck cost. A preflight checks Git conversions against the approved bytes before writing. Keep the checkout idle while applying.

**Apply only the preview you approved.** In **Variants → Changes to apply**, inspect the exact edit from the captured checkout to the final tree. Save `selected_snapshot`, `journal_revision` and `approval_sha256` from that preview as `SNAPSHOT`, `REVISION` and `APPROVAL`. Version 0.2.9 also requires the intended checkout root. Set `PROJECT` independently of the session. Run `diet show` on older sessions and review the new preview before applying.

```sh
python3 "$BC" diet apply --session "$SESSION" --expect-repo "$PROJECT" \
  --expect-snapshot "$SNAPSHOT" --expect-revision "$REVISION" --expect-approval "$APPROVAL"
```

Export a review with `--exclude` separately from a full Diff Diet comparison. On the matching checkout, use `review --diet-session "$SESSION"` to check the journal at export time. Add `--diet-result "$EXPORT"` to reject a stale comparison. On its own, a saved export only describes the past. [Candidate lifecycle and commands](skills/better-codebase/references/diff-diet.md) · [Replay the checkout example](examples/diff-diet/replay.py)

### Replay the demo

From a clone, choose new output paths and run the following with Python 3.10+ and Git. The first command reproduces the table above and flags B after both budgets run out. The second runs a separate three-attempt reduction with all three checks. The last builds a local copy of the demo from the published results. Open the resulting `index.html` in a browser.

```sh
python3 examples/diff-diet/matrix.py /tmp/bc-results.json
python3 examples/diff-diet/replay.py --report /tmp/bc-checkout-example
python3 scripts/build_pages.py /tmp/bc-demo
```

In [Variants](https://nicolasyusim.github.io/better-codebase/report.html#view=variants), a guard that lists only −1 and zero passes three checks. A reviewer flags the missing −2 case. Removing the guard fails, then the third attempt restores the original range check inline. The output directory contains the local review in `report/` and a copy for sharing in `publish/` that uses paths relative to the fixture. [Source graph](examples/review/graph.json) · [Review](examples/review/report.md) · [Original patch](examples/diff-diet/original.patch) · [Reduced patch](examples/diff-diet/reduced.patch) · [Changes to apply](examples/diff-diet/application.patch) · [Decisions](examples/diff-diet/decisions.json)

## Reproducible evals

| Question | What we observed | Limit |
| --- | --- | --- |
| [Could a passing patch still break a library?](evals/results/0.3.3-more-itertools/README.md) | 28 tests passed. One installed-skill review found an empty input returning `[None]`. | One guided historical review |
| [Can a test disappear between edits?](evals/results/0.3.2-inputs/README.md) | Six replay protocols passed, including an interrupted check. | Synthetic checkout and simulated timeout |
| [Did agents make smaller edits?](evals/results/0.3.0-reductions/README.md) | All 18 patches passed. All three groups had a two-line median. | Six small tasks, extra verification time |

[Experiments and reproduction steps](docs/wiki/Experiments.md) · [Research archive](evals/history.md) · [Evaluation protocol](evals/README.md)

## Project resources

[Guides for this release](docs/wiki/Home.md) · [Wiki](https://github.com/NicolasYusim/better-codebase/wiki) · [Offline demo](https://github.com/NicolasYusim/better-codebase/releases/download/v0.3.3/better-codebase-demo-0.3.3.zip) · [Films](https://nicolasyusim.github.io/better-codebase/media.html) · [Changelog](CHANGELOG.md)

[![Validate](https://github.com/NicolasYusim/better-codebase/actions/workflows/validate.yml/badge.svg)](https://github.com/NicolasYusim/better-codebase/actions/workflows/validate.yml)
[![Version](https://img.shields.io/badge/version-0.3.3-006553)](CHANGELOG.md)
[![MIT license](https://img.shields.io/badge/license-MIT-335867)](LICENSE)

## Development

The skills use the tools available to the host agent. Repository validation uses PyYAML 6 or the system Ruby Psych parser. The installed runtime uses Python 3.10+ and Git. To check a change to this collection, run these commands from its root.

```sh
python3 scripts/check_repo.py
python3 -m unittest discover -s tests -v
```

The validator checks the skill definitions and their links, the plugin metadata and the evaluation fixtures. For changes to a review rule, the contribution guide identifies which specialist owns it. [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT licence](LICENSE) · [Third-party notices for the evaluation code and fonts](THIRD_PARTY_NOTICES.md)
