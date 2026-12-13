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

Install PyYAML 6 for the repository validator or use the system Ruby Psych fallback. The installed review runtime uses the Python standard library and Git.

For comparative runs, follow [evals/README.md](evals/README.md). Give the model
only a case's `repo/` directory and keep `oracle.json` hidden until scoring.
Keep the original captures privately. When publishing summary numbers, include
the reviewed outputs from both conditions and identify any redactions.

## Validate the repository

```bash
python3 scripts/check_repo.py
python3 -m unittest discover -s tests -v
```

If the official skill creator is available, also validate every changed skill:

```bash
python3 /path/to/skill-creator/scripts/quick_validate.py skills/<skill-name>
```

For Claude Code plugin changes, run `claude plugin validate . --strict` when
Claude Code is installed. Keep contributor instructions in [AGENTS.md](AGENTS.md).
[.claude/CLAUDE.md](.claude/CLAUDE.md) imports them for work in this checkout.
In a fresh Claude Code session, use `/context all` to confirm the import under
Memory files. Installed users get their instructions from the eight skills.

For Codex plugin changes, run the current plugin validator before publishing.

Mistral Vibe and Google Antigravity both discover the eight skills from
the root [Agent Plugins 1.0 manifest](plugin.json) and `skills/`. Keep the
version in sync with the Claude and Codex manifests and the changelog.
To exercise project installation with a local Skills CLI, run
`python3 scripts/smoke_skills_install.py --skills-cli /path/to/node_modules/skills/bin/cli.mjs`
under Node 24. The script uses a temporary profile, verifies the installed
files and builds a cross-file graph through each client’s installation path.
Run `python -I -B scripts/smoke_vibe_install.py` with a Python environment
containing Mistral Vibe 3.2.0 to exercise Vibe’s native plugin loader offline.
For Antigravity, run `python3 scripts/smoke_antigravity_install.py --agy /path/to/agy`.
The CLI validates and installs the plugin under a temporary home and lists the skills it discovered.

## Pull requests

Keep each pull request focused on one decision-quality improvement. Explain:

- the behavior or failure mode being improved;
- the skill that owns it;
- prompts or artifacts used for testing;
- rejected alternatives;
- validation results.

Do not combine a skill rule change with unrelated wording, metadata, and
repository-wide formatting.

## Prepare the public demo

Regenerate the [checkout example](README.md#replay-the-demo) with the release runtime. Copy only the portable files from the replay's `publish/` directory into the matching `examples/` directories. Compare the seven new matrix results with `examples/diff-diet/results.json` and review any changes before replacing it. Keep local reports, sessions, machine paths, tool fingerprints and private study captures out of the release. Preserve required [third-party notices](THIRD_PARTY_NOTICES.md).

Build with `python3 -B scripts/build_pages.py /tmp/bc-pages` using a new directory. Inspect the demo, preview image, report, results and replay ZIP. The [Pages workflow](.github/workflows/pages.yml) publishes those five files after **Validate** succeeds on a push to `main`. Push the release commit and its matching version tag together. The tag must resolve to the current main commit. If the tag arrived later, dispatch the workflow from `main` after checking CI. Keep the Pages environment restricted to `main`. Before the first deployment, select **GitHub Actions** as the [Pages source](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages). Verify the deployed demo, report and downloads before listing the demo as the repository website.

To refresh the screenshots, run `node scripts/capture_demo.cjs /tmp/bc-pages /tmp/bc-images` with Playwright and Chromium available as in the browser tests. Check the public example before copying `diff-diet.png` and `dependency-map.png` to `assets/`.

The same script uses `demo/social.css` to compose separate social images from the recorded example. Check both outcomes at a feed width of 400 pixels. Copy `linkedin.png` to `assets/preview.png` for the shared link preview. Use `original-code.png` as a second slide showing the call path before either reduction. Keep `github.png` for the repository social preview. Rebuild Pages to pick up the new image. The HTML files include the [font licenses](THIRD_PARTY_NOTICES.md#embedded-fonts) and work offline.

Render both release clips with `node scripts/record_demo.cjs /tmp/bc-pages /tmp/bc-clips` in a new output directory with Playwright, Chromium and FFmpeg (libx264). Inspect the title, evidence, final URL and rotation in each aspect ratio. Use only the public fixture. Keep videos in the GitHub Release.

## Prepare a Codex directory package

Run `python3 scripts/check_repo.py` on the release checkout, then `python3 -B scripts/build_plugin.py /tmp/better-codebase-codex.zip`. The ZIP includes the Codex manifest, light and dark icons, license and tracked skill paths with their runtime and notices. Review the contents and confirm the version before uploading. The demo replay ZIP serves a different purpose.

[OpenAI submission](https://developers.openai.com/plugins/deploy/submission) is a separate step. Check the verified publisher name that the directory will display and review automated findings before submitting. Keep account details, verification records and credentials outside the package and repository.
