---
name: better-codebase
description: >-
  Coordinate an evidence-based codebase review, plan or implement selected findings, map local code dependencies, trace diff impact, or reduce a change with Diff Diet. Use when explicitly asked for Better Codebase or a holistic audit with scoped coverage, verification and rejected alternatives. Support quick and full reviews and standalone specialist skills.
---

# Review the requested change in context

Resolve action, depth, scope, source state and available capabilities independently. Preserve existing behavior and unrelated edits. Use the host to reason about the code. Use the [bundled runtime](runtime/bc.py) for source identity, evidence, graph queries, reports and reversible candidate checks. Resolve the script from the installed skill directory.

## Resolve the request

- Default to a quick, read-only review of the specified repository, subsystem, files, commit or diff. Record base, head, worktree and dirty overlay. Name a complete slice when the requested scope exceeds the available budget.
- Use `full` for systematic coverage of the entire stated scope. Account for missing owners, unread files, dynamic boundaries and omitted checks.
- Use `plan` to order verified findings with dependencies, rollback points and checks. Use `implement` only for selected findings or a clearly authorized scope. Treat bare implement without a prior report or scope as review plus plan.
- Use `map` for explicit graph build/refresh. Use `diff BASE` for the base-to-working-tree comparison (or name a commit for an immutable comparison). Use `diet preview` to build isolated candidates and `diet apply` to apply the selected candidate to the authorized source scope.
- Accept prior finding numbers by mapping them through the specific earlier report to stable IDs. State the mapping before acting.

Accept the same request after the host’s invocation. For example, use `$better-codebase full src/billing/` in Codex, `/better-codebase:better-codebase full src/billing/` with the Claude Code, Vibe or Antigravity native plugin, and `/better-codebase full src/billing/` with project skills in Vibe or Antigravity. Resolve bundled resources relative to the loaded skill even when its command includes a plugin namespace.

## Quick review in chat

For a quick review without requested artifacts or graph analysis, run `python3 <skill-dir>/runtime/bc.py review --repo . --brief` with the requested scope or diff. Use its snapshot, sampled paths, owner hints and limitations. Inspect actual callers directly. Combine related reads, load each relevant owner once and keep a single evidence record in the answer. Skip report assembly and format references in this path. Switch to the workflow below for saved reports, graph queries, commit comparisons, plans or implementation.

## Inspect before routing

1. Read repository instructions and identify relevant entry points, callers, tests, manifests, resolver settings, conventions and dirty paths. Establish which tools and read/write permissions the host actually grants. Run safe baseline checks in isolation when they write artifacts. Record each command, outcome and pre-existing failure.
2. Capture the snapshot once before recording observations. For reports use the [runtime and observation contract](references/workflow.md). Review and plan preserve sources, Git index, HEAD and settings. Use stdout or an explicit external output directory. If a tool is unavailable, continue with direct evidence and record the limitation.
3. For quick, use bounded reconnaissance to select owners by the contracts and failure paths that could change. Refine the runtime's initial hints using source evidence. For full, inspect each applicable domain across the whole scope. Record an explicit coverage reason for every owner. Keep quick to seven medium/high findings and full to twenty.
4. Delegate independent inspections when this saves time or a high-impact finding merits a second reading. Give the reviewer the actual code, contract and checks. Work sequentially when that serves the task.

| Owner | Route when inspecting |
| --- | --- |
| `better-architecture` | Cross-module boundaries, callers or public contracts |
| `better-simplicity` | Indirection, excess diff or contested abstractions |
| `better-duplication` | Knowledge repeated across change sites |
| `better-maintainability` | Local control flow, state and effects |
| `better-dependencies` | Package necessity, compatibility or migration |
| `better-testing` | Behavioral protection and verification gaps |
| `better-performance` | Observed cost or established complexity |

Load each selected specialist once. Share source spans and check results across owners on the same snapshot. Reopen evidence when it changes or needs independent confirmation. Keep unavailable applicable owners blocked. Use reviewed only for completed inspection, not_applicable for an explained mismatch, and not_reviewed for an unexamined area. Render a reviewed domain without actionable findings as Clear.

## Investigate and challenge

Trace representative paths. For [graph and impact analysis](references/graph.md), request bounded neighborhoods with origin, direction, source locations and coverage. Verify important relationships in source, including consumers outside a diff. Fall back to repository search when the graph is unavailable, partial or stale.

Use the [evidence model](references/evidence-model.md). Bind each finding to a stable contract/mechanism key, one owner, a snapshot and exact source spans. Explain the mechanism, consequence, impact, reach, confidence, change risk, smallest safe change and observable verification. Consolidate cases with one root cause. Challenge each proposal against its requirement, added concepts and a smaller alternative. Revisit the code independently for high-risk decisions. Record genuine rejected candidates and unresolved questions with reasons. Allow an empty list.

For [Diff Diet](references/diff-diet.md), route acceptance checks to `better-testing` before capture and when a proposal exposes a new risk. Record unresolved scenarios in the contract or proposal. For a gap discovered after selection, run `diet flag` with the reviewed snapshot and reason even if no attempts remain. For a pending replacement, add `--candidate` and use its exact snapshot. Investigate conflicting checks before starting a fresh capture. Inspect consumers and run each reduction through the candidate manager. Require separate reviewer evidence for recorded gaps. Use `diet resolve` for a checked replacement awaiting only review. Use `diet recheck` when later checks expose a missing input on the retained selection. Inspect the application patch. Pin the intended checkout with `--expect-repo`. Apply only with `--expect-snapshot`, `--expect-revision` and `--expect-approval` from the approved preview. On mismatch, stop and request review of the new proposal. Preserve all three patches and the decision journal. Retain the original when no candidate earns acceptance.

## Return or act on results

Record the snapshot, baseline, coverage, findings with verification, gaps, rejected alternatives, sequence and recommendation once. Keep full reports private. Use the count-only summary for sharing unless the recipient is authorized to see the evidence. When delivering saved reports, link the JSON and offline HTML and summarize the decision, key evidence and uncertainty in chat. Keep a chat-only review self-contained.

Before implementation use [the safe implementation protocol](references/safe-implementation.md) and run `recheck`. Re-read the current mechanism and relevant consumers even when fingerprints match. Close resolved findings, withdraw unsupported ones and rebind revised findings to the current bytes. Preserve the user's selection and run the relevant checks after each material change.

Recommend Implement now for a confirmed improvement with a safe, verified path, Plan first for work needing evidence or coordination, or No change for an inspected scope with no actionable finding. Leave an unassessed inventory as Review pending.
