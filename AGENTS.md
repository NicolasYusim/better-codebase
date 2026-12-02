# Better Codebase repository instructions

Treat this repository as an installable collection of agent skills.

## Required principles

- Preserve the evidence-first, behavior-preserving, anti-overengineering purpose.
- Keep `better-codebase` orchestration-only; place each domain rule in one owner skill.
- Use exact evidence, explicit uncertainty, smallest-safe-change guidance, and rejected alternatives.
- Never add dogmatic architecture, style, coverage, version, or performance rules.

## Skill structure

- Keep skill folders under `skills/<skill-name>/`.
- Keep YAML frontmatter to `name` and `description` only.
- Keep each `SKILL.md` below 500 lines and use imperative instructions.
- Update `agents/openai.yaml` when the skill name, purpose, or default prompt changes.
- Link any supporting reference directly from the owning `SKILL.md`.

## Cross-platform metadata

- Keep `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`,
  `.codex-plugin/plugin.json`, and `.agents/plugins/marketplace.json` aligned
  with `plugin.json`, the shared Mistral Vibe and Google Antigravity manifest.
- Keep version numbers synchronized across plugin manifests and `CHANGELOG.md`.
- Preserve the standard `skills/<name>/SKILL.md` layout.

## Verification

Run before completion:

```bash
python3 scripts/check_repo.py
python3 -m unittest discover -s tests -v
```

Do not edit generated or unrelated user files to make validation pass.
