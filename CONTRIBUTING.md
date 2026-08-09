# Contributing to Better Codebase

Better Codebase should make agent decisions more disciplined, not make prompts
longer for their own sake. Contributions must preserve the collection's
evidence-first and anti-overengineering character.

## Before changing a skill

1. Identify the one skill that owns the rule.
2. Describe a realistic request that should trigger it.
3. Describe a nearby request that should not trigger it.
4. Provide an observable failure mode the instruction prevents.
5. Prefer a concise decision rule over a broad catalog of advice.

The orchestrator owns only scope, cross-domain coordination, evidence,
prioritization, safe implementation, verification, and consolidated output.
Do not copy specialist rules into `better-codebase`.

## Ownership boundaries

| Concern | Owner |
| --- | --- |
| Cross-module structure and dependency direction | `better-architecture` |
| Unnecessary complexity and proposal challenge | `better-simplicity` |
| Repeated knowledge and abstraction decisions | `better-duplication` |
| Local clarity, state, effects, and control flow | `better-maintainability` |
| Package health, compatibility, and migrations | `better-dependencies` |
| Behavioral protection and test design | `better-testing` |
| Measured cost and established complexity | `better-performance` |

When a symptom touches several domains, assign it to the owner of the root
cause and describe secondary effects there.

## Skill authoring rules

- Keep frontmatter to `name` and `description` only.
- Front-load the description with the primary use case and trigger terms.
- Write instructions in imperative form.
- Keep each `SKILL.md` below 500 lines.
- Keep detailed conditional material in `references/` and link it directly.
- Require exact code or runtime evidence for findings.
- Include conditions that reject false positives and needless refactors.
- Keep standalone skills useful without the orchestrator.
- Do not require a specific language, framework, or architecture style.
- Do not add scripts unless deterministic behavior is repeatedly needed.

## Test the behavior

Exercise at least these prompt classes:

1. Explicit invocation with a well-bounded scope.
2. An implicit request that should trigger a specialist.
3. A nearby request that should not trigger it.
4. A repository with no actionable finding.
5. A tempting but wrong abstraction or modernization proposal.
6. An implementation request with and without selected findings.
7. Missing tools, external data, or verification evidence.

Forward tests should receive raw repositories, diffs, logs, or prompts—not the
expected findings.

For comparative runs, follow [evals/README.md](evals/README.md). Give the model
only a case's `repo/` directory, keep `oracle.json` hidden until scoring, and
publish both raw condition outputs before publishing summary numbers.

## Validate the repository

```bash
python3 scripts/check_repo.py
python3 -m unittest discover -s tests -v
```

If the official skill creator is available, also validate every changed skill:

```bash
python3 /path/to/skill-creator/scripts/quick_validate.py skills/<skill-name>
```

For Claude Code plugin changes, run `claude plugin validate .` when Claude Code
is installed. For Codex plugin changes, run the current plugin validator before
publishing.

## Pull requests

Keep each pull request focused on one decision-quality improvement. Explain:

- the behavior or failure mode being improved;
- the skill that owns it;
- prompts or artifacts used for testing;
- rejected alternatives;
- validation results.

Do not combine a skill rule change with unrelated wording, metadata, and
repository-wide formatting.
