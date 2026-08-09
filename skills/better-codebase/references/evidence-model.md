# Evidence and prioritization model

Use this model to decide whether an observation deserves to become a finding and how to rank it.

## Finding gate

Accept a finding only when all five questions have credible answers:

1. **Evidence:** Where is the exact implementation or observed behavior?
2. **Mechanism:** How does the implementation produce the problem?
3. **Impact:** What becomes incorrect, risky, slow, or expensive to change?
4. **Intervention:** What is the smallest safe correction?
5. **Verification:** How will the correction be proven?

If any answer is missing, keep the item as a question, measurement proposal, or rejected candidate. Do not present it as a confirmed defect.

## Evidence strength

| Strength | Examples | Reporting rule |
| --- | --- | --- |
| `PROVEN` | Reproduced failure, failing test, trace, profile, benchmark, published advisory, demonstrated dependency cycle | May support any impact when scope matches the evidence |
| `SUPPORTED` | Multiple code locations, dependency path, inconsistent implementations, change history, documented constraint | Report with explicit reasoning and remaining uncertainty |
| `INFERRED` | A credible risk derived from one code path without runtime confirmation | Report only in `full`, use lower confidence, and provide a verification step |
| `PREFERENCE` | Naming taste, pattern preference, aesthetic symmetry, arbitrary metric threshold | Exclude from findings |

Do not inflate repeated weak observations into strong evidence.

## Rating dimensions

### Impact

- `HIGH`: threatens correctness, data integrity, a public contract, a critical change path, or creates repeated system-wide maintenance cost.
- `MEDIUM`: materially increases change cost, defect likelihood, comprehension time, or operational waste in a meaningful scope.
- `LOW`: isolated friction or cleanup with limited consequence. Include only in `full`.

### Reach

- `SYSTEMIC`: crosses multiple subsystems, a shared boundary, or a dependency hub.
- `MODULE`: affects one cohesive subsystem or repeated workflow.
- `LOCAL`: confined to a small implementation area.

### Confidence

- `HIGH`: the mechanism and impact are directly demonstrated.
- `MEDIUM`: evidence supports the mechanism but runtime or historical proof is incomplete.
- `LOW`: the risk is plausible but requires targeted verification.

### Change risk

- `HIGH`: changes public contracts, persistence, concurrency, framework versions, broad dependency direction, or weakly tested critical behavior.
- `MEDIUM`: changes multiple callers or internal boundaries with adequate but incomplete protection.
- `LOW`: local, reversible, behavior-preserving, and covered by focused verification.

## Priority rules

Do not calculate a fake numeric score. Rank judgmentally:

1. Prefer demonstrated correctness and contract risks over code aesthetics.
2. Prefer systemic root causes over repeated leaf symptoms.
3. Prefer high-confidence findings over speculative high-impact claims.
4. Prefer changes with strong leverage and a safe verification path.
5. Demote changes whose migration risk exceeds their verified benefit.

## Evidence citations

Cite the smallest useful location as `path/to/file.ext:line`. For a systemic finding, cite the defining location first and list representative affected locations. Include commands, output excerpts, or runtime steps when they establish the finding.

Do not claim runtime behavior from source alone when configuration, data, scheduling, rendering, or deployment determines the outcome.

## Root-cause consolidation

Group observations when one intervention would resolve them together. Keep them separate when they merely look similar or require different decisions.

Example: three controllers duplicating the same authorization rule are one repeated-knowledge finding. Three controllers with similar parsing code for different protocols may be three intentional implementations and a rejected abstraction candidate.

## Verification gaps

Report missing access, unavailable tools, absent fixtures, failing baselines, or insufficient production data under verification. Do not convert a gap into evidence for a defect.
