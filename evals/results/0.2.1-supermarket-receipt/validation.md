# Release and study validation

The starting point was Better Codebase 0.2.0. The signed-in CLI reported GPT-6.2-Sol supports medium and defaults to low. Every scored session requests medium explicitly and checks its own host turn context. The provider supplied neither an immutable model revision nor a price.

| Change | Reproduction on 0.2.0 | Release verification |
| --- | --- | --- |
| Diff impact | A changed module with 50 starting nodes exhausted the 40-node traversal before external callers. A deleted path had no current node. The rendered report lost this information. | Exercise seed, depth and edge budgets, deleted-only and mixed diffs, small complete graph and empty diff. Chromium verified the visible warning before and after exporting and reopening the report. Graph-off replay preserved direct observations and findings. |
| Diff Diet ignore visibility | Removing an unignore rule hid a captured file. Apply changed the checkout before reporting a mismatch. | Reconstruct retained paths from the saved Git trees. Test apply twice, restore both variants, pre-write drift/revealed-file refusal, nested rules, original index, staged and unstaged changes. |
| Check process lifetime | A child and grandchild wrote delayed markers after the timed-out parent exited. | Real handshakes for ordinary and TERM-ignoring descendants, an unrelated live sentinel, bounded logs and stable selected candidate. Stress testing exposed EPERM for zombie-only groups. The corrected cleanup passed 100 mixed timeout trials and the full integration suite. Windows Job Object execution remains unverified in this study. |
| Python named imports | An explicit package re-export and a same-named module incorrectly resolved a named import to the file. | Exercise direct definitions, re-exports, aliases, relative and qualified paths, namespace packages, conditional/dynamic bindings, cycles and fallback. Rebuilt an actual cache created by 0.2.0, then verified warm reuse. Calls continue to carry static uncertainty. |
| Eval source integrity | An unquoted README could be changed, and a zero-judgment ballot could still score. | Ballot, scoring and compare recompute the entire inventory and bind it to the response and capture. Test edits, new/deleted files, swapped inventories, symlinks, post-score tampering and valid empty review. The experiment separately verifies modes, before/after trees and patch replay. |
| Codex stream completion | A final-looking message plus process exit 0 could become a capture without a completed turn. | Check sequential turn boundaries, JSON integrity, process status and CLI final-message file. Test timeout, terminal failure, empty final, incomplete last turn and valid completion without usage. Preserve raw and partial evidence. |

Final checks passed repository validation, all 85 unittest cases (zero skips), and all four fast fixture suites. All 54 study phase records verified, all seven independent grades validated and all 14 exported code patches passed replay and fresh acceptance. The Codex plugin install smoke discovered eight skills and exercised the installed graph and HTML renderer. The integration runs also exercised Ruby, TypeScript, Mistral Vibe, Antigravity, skills CLI, Chromium with Playwright, and axe. The three-OS CI matrix remains in the repository. There was no remote CI invocation for this local release preparation.

## Technical model calls before scoring

| Check | Result | Time, seconds | Input incl. cached | Output |
| --- | --- | ---: | ---: | ---: |
| Neutral login/model banner | Correct sentinel, explicit medium | Unrecorded | CLI reported 4,104 tokens used without this breakdown | — |
| Initial neutral skill workflow | Completed. Participant needed a local Git config workaround. | 44.449 | 190,988 | 1,195 |
| Canary evidence rehearsal | Workflow completed. Required evidence of the denied read was missing. Excluded. | 41.051 | 150,302 | 1,140 |
| Final preflight | Graph-off observations, report, recheck and source/index/HEAD stability verified. Actual participant-shell canary read denied. | 47.712 | 166,432 | 1,258 |

The calls above used a separate, synthetic `price.py` project. Their usage is outside the A/B/C and grader totals. Raw technical captures and unsuccessful permission probes are retained locally. See the [machine-readable validation record](validation.json) and the [pinned study procedure](../../experiments/supermarket-receipt/README.md).
