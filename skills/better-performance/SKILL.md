---
name: better-performance
description: >-
  Investigate and improve software performance using profiling, benchmarks, traces, production metrics, query plans, bundle analysis, or clearly established complexity issues. Use for latency, throughput, memory, CPU, bundle size, N+1 queries, repeated network calls, blocking I/O, unbounded collections, redundant serialization, repeated computation, or resource leaks. Never claim an improvement from intuition alone.
---

# Improve performance only where evidence points

Optimize against an explicit workload, constraint, or established complexity problem. Protect correctness and clarity while reducing a measured cost.

## Own proven performance problems

Own latency, throughput, CPU, memory, allocation, I/O, query, network, serialization, bundle, and scaling findings supported by measurement or a clearly established complexity issue.

Do not own general code cleanliness, dependency freshness, or architectural preference. Route those root causes to their owning skills and mention performance only as a secondary effect when it is not measured.

## Evidence gate

Accept a performance finding only with at least one:

- profiler, trace, query plan, bundle report, or production metric tied to the scope;
- reproducible benchmark using a representative workload;
- observed call or query count that establishes repeated work;
- demonstrated resource growth or leak;
- a complexity argument with realistic unbounded or sufficiently large input;
- a documented latency, memory, throughput, or size budget that the current result exceeds.

Source-code suspicion without one of these becomes a **measurement candidate**, not a finding.

## Review workflow

### 1. Define the performance contract

Identify the workload, input size, concurrency, environment, warm or cold state, cache state, percentile or aggregate, and required budget. State what users or systems experience when the budget is missed.

If no contract exists, define a measurement question instead of inventing a target.

### 2. Establish the baseline

Use existing benchmarks, observability, profilers, database tooling, browser tooling, or package analyzers where available. Keep measurement safe and proportionate.

Record:

- exact command or interaction;
- environment and representative fixture;
- repetitions, warmup, and variance when meaningful;
- baseline time, memory, count, throughput, or size;
- important exclusions and noise sources.

Never run destructive load tests against shared or production systems without explicit authorization.

### 3. Investigate the dominant cost

Use evidence to inspect:

- N+1 queries or network calls;
- sequential I/O that can safely be concurrent;
- blocking work on latency-sensitive event loops or request threads;
- repeated parsing, serialization, compression, or transformation;
- repeated computation with stable inputs;
- missing batching, pagination, bounds, streaming, or backpressure;
- collections, queues, caches, listeners, or resources that grow without release;
- queries with poor access paths, unnecessary rows, or excessive round trips;
- excessive client bundle or startup work attributable to specific modules;
- unnecessary copies, allocations, or retained object graphs in a proven hot path;
- cache behavior whose invalidation, scope, or hit rate defeats its cost.

Prioritize dominant costs. Ignore cold code and micro-optimizations below measurement noise.

### 4. Choose the smallest intervention

Prefer removing work, reducing frequency, bounding data, batching calls, selecting less data, streaming, or using a better algorithm before introducing caches, concurrency, background systems, or native extensions.

Account for correctness, consistency, invalidation, ordering, rate limits, memory, failure semantics, and operational complexity.

### 5. Measure the result

Compare before and after using the same workload and environment. Report absolute and relative values, variance, and any tradeoff in memory, complexity, correctness risk, or cold-start behavior.

If the signal is inconclusive, say so. Do not retain added complexity for an unproven gain.

## Complexity findings

An asymptotic issue can qualify without a profiler when:

- the algorithmic behavior is directly established;
- input is realistically large or unbounded;
- the worse complexity dominates meaningful work;
- the proposed alternative preserves behavior;
- a focused scale test can verify the claim.

Do not report nested loops automatically; bounded small collections may be the clearest solution.

## Evidence requirements

For each finding, provide:

- exact hot-path locations;
- evidence source and baseline;
- mechanism producing the cost;
- affected workload and budget;
- smallest intervention and tradeoffs;
- confidence and change risk;
- comparable verification plan.

## Implementation rules

When asked to implement:

- preserve the baseline benchmark or trace;
- change one dominant mechanism at a time;
- keep correctness tests alongside performance checks;
- bound concurrency, queues, caches, and collections;
- document invalidation and failure semantics when adding caching or parallelism;
- revert complexity that produces no meaningful, repeatable improvement;
- report regressions in secondary metrics.

## Standalone review output

When invoked directly, return:

1. **Performance contract and baseline** — workload, environment, measurement, and result.
2. **Findings** — hot path, mechanism, evidence, smallest intervention, tradeoffs, confidence, and change risk.
3. **Measurement candidates** — credible suspicions that still require profiling or benchmarks.
4. **Optimizations rejected** — changes below noise or not worth their complexity.
5. **Verification** — comparable before/after commands and results.

If no bottleneck crosses the evidence gate, state `No evidence-backed performance findings.`

## Guardrails

- Never claim a performance improvement without evidence, profiling, benchmarks, or a clearly established complexity issue.
- Never optimize a path merely because it looks inefficient.
- Never use a microbenchmark to claim end-to-end user impact.
- Never add caching without defining scope, invalidation, memory bounds, and failure behavior.
- Never add unbounded concurrency or parallelize order-dependent effects.
- Never trade correctness or maintainability for a result within measurement noise.
- Never generalize fixture results beyond their stated workload and environment.
