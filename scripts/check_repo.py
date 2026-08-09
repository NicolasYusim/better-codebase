#!/usr/bin/env python3
"""Validate the Better Codebase repository without third-party dependencies."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "better-codebase",
    "better-architecture",
    "better-simplicity",
    "better-duplication",
    "better-maintainability",
    "better-dependencies",
    "better-testing",
    "better-performance",
)
OWNERS = SKILLS[1:]
EVAL_CASES = (
    "architecture/tenant-context",
    "duplication/discount-policies",
    "overengineering/payment-retries",
    "testing/session-expiry",
)
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
EVIDENCE_LOCATION = re.compile(r"^(.+):(\d+)$")


def frontmatter(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError("missing opening YAML delimiter")

    parts = text.split("\n---\n", 1)
    if len(parts) != 2:
        raise ValueError("missing closing YAML delimiter")

    raw = parts[0][4:]
    body = parts[1]
    keys: dict[str, str] = {}
    lines = raw.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if line.startswith((" ", "\t")):
            raise ValueError(f"unexpected indented frontmatter line: {line!r}")
        match = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not match:
            raise ValueError(f"invalid frontmatter line: {line!r}")
        key, value = match.groups()
        if key in keys:
            raise ValueError(f"duplicate frontmatter key: {key}")
        if value in {">", ">-", "|", "|-"}:
            block: list[str] = []
            index += 1
            while index < len(lines) and (
                not lines[index].strip() or lines[index].startswith((" ", "\t"))
            ):
                block.append(lines[index].strip())
                index += 1
            keys[key] = " ".join(part for part in block if part)
            continue
        keys[key] = value.strip().strip('"').strip("'")
        index += 1

    return keys, body


def load_json(path: Path, errors: list[str]) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{path.relative_to(ROOT)}: invalid JSON: {exc}")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{path.relative_to(ROOT)}: root must be a JSON object")
        return {}
    return value


def check_markdown_links(path: Path, errors: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    for target in MARKDOWN_LINK.findall(text):
        target = target.strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        file_part = target.split("#", 1)[0]
        if not file_part:
            continue
        resolved = (path.parent / file_part).resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            errors.append(f"{path.relative_to(ROOT)}: link escapes repository: {target}")
            continue
        if not resolved.exists():
            errors.append(f"{path.relative_to(ROOT)}: broken relative link: {target}")


def validate_skills(errors: list[str]) -> None:
    skills_dir = ROOT / "skills"
    actual = sorted(path.name for path in skills_dir.iterdir() if path.is_dir())
    expected = sorted(SKILLS)
    if actual != expected:
        errors.append(f"skills/: expected {expected}, found {actual}")

    seen_names: set[str] = set()
    for name in SKILLS:
        folder = skills_dir / name
        skill_file = folder / "SKILL.md"
        metadata_file = folder / "agents" / "openai.yaml"
        if not skill_file.is_file():
            errors.append(f"{name}: missing SKILL.md")
            continue
        if not metadata_file.is_file():
            errors.append(f"{name}: missing agents/openai.yaml")
            continue

        text = skill_file.read_text(encoding="utf-8")
        if "TODO" in text:
            errors.append(f"{name}: contains TODO placeholder")
        line_count = len(text.splitlines())
        if line_count > 500:
            errors.append(f"{name}: SKILL.md has {line_count} lines; maximum is 500")

        try:
            metadata, body = frontmatter(skill_file)
        except ValueError as exc:
            errors.append(f"{name}: {exc}")
            continue

        if set(metadata) != {"name", "description"}:
            errors.append(
                f"{name}: frontmatter keys must be name and description, found {sorted(metadata)}"
            )
        if metadata.get("name") != name:
            errors.append(f"{name}: frontmatter name is {metadata.get('name')!r}")
        if name in seen_names:
            errors.append(f"{name}: duplicate skill name")
        seen_names.add(name)
        description = metadata.get("description", "")
        if len(description) < 80:
            errors.append(f"{name}: description is too short to define triggers and boundaries")
        if not body.strip():
            errors.append(f"{name}: empty instruction body")

        openai = metadata_file.read_text(encoding="utf-8")
        for key in ("display_name", "short_description", "default_prompt"):
            if not re.search(rf"^\s*{key}:\s*\"[^\"]+\"\s*$", openai, re.MULTILINE):
                errors.append(f"{name}: agents/openai.yaml missing quoted {key}")
        if f"${name}" not in openai:
            errors.append(f"{name}: default_prompt must mention ${name}")
        if name == "better-codebase" and "allow_implicit_invocation: false" not in openai:
            errors.append("better-codebase: orchestrator must require explicit invocation")

        check_markdown_links(skill_file, errors)

    orchestrator = (skills_dir / "better-codebase" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    for owner in OWNERS:
        if f"`{owner}`" not in orchestrator:
            errors.append(f"better-codebase: missing owner {owner}")
    for reference in ("references/evidence-model.md", "references/safe-implementation.md"):
        if reference not in orchestrator:
            errors.append(f"better-codebase: missing direct reference to {reference}")


def validate_manifests(errors: list[str]) -> None:
    codex_path = ROOT / ".codex-plugin" / "plugin.json"
    codex_market_path = ROOT / ".agents" / "plugins" / "marketplace.json"
    claude_path = ROOT / ".claude-plugin" / "plugin.json"
    market_path = ROOT / ".claude-plugin" / "marketplace.json"
    for path in (codex_path, codex_market_path, claude_path, market_path):
        if not path.is_file():
            errors.append(f"missing {path.relative_to(ROOT)}")

    codex = load_json(codex_path, errors) if codex_path.is_file() else {}
    codex_market = (
        load_json(codex_market_path, errors) if codex_market_path.is_file() else {}
    )
    claude = load_json(claude_path, errors) if claude_path.is_file() else {}
    market = load_json(market_path, errors) if market_path.is_file() else {}

    versions = set()
    for label, manifest in (("Codex", codex), ("Claude", claude)):
        if not manifest:
            continue
        if manifest.get("name") != "better-codebase":
            errors.append(f"{label} manifest: incorrect name")
        version = manifest.get("version", "")
        if not isinstance(version, str) or not SEMVER.match(version):
            errors.append(f"{label} manifest: invalid semantic version {version!r}")
        else:
            versions.add(version)
        if manifest.get("skills") != "./skills/":
            errors.append(f"{label} manifest: skills must be ./skills/")
        if manifest.get("license") != "MIT":
            errors.append(f"{label} manifest: license must be MIT")
        author = manifest.get("author", {})
        if not isinstance(author, dict) or author.get("name") != "Better Codebase contributors":
            errors.append(f"{label} manifest: incorrect anonymized author")
    if len(versions) > 1:
        errors.append(f"plugin manifest versions differ: {sorted(versions)}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for version in versions:
        if f"## [{version}]" not in changelog:
            errors.append(f"plugin version {version} is missing from CHANGELOG.md")

    if codex:
        interface = codex.get("interface", {})
        required = {
            "displayName",
            "shortDescription",
            "longDescription",
            "developerName",
            "category",
            "capabilities",
            "defaultPrompt",
        }
        missing = required - set(interface) if isinstance(interface, dict) else required
        if missing:
            errors.append(f"Codex manifest: missing interface fields {sorted(missing)}")

    codex_plugins = codex_market.get("plugins", []) if codex_market else []
    if codex_market and codex_market.get("name") != "better-codebase":
        errors.append("Codex marketplace: incorrect name")
    if len(codex_plugins) != 1 or not isinstance(codex_plugins[0], dict):
        errors.append("Codex marketplace: expected exactly one plugin entry")
    else:
        entry = codex_plugins[0]
        source = entry.get("source", {})
        policy = entry.get("policy", {})
        if entry.get("name") != "better-codebase":
            errors.append("Codex marketplace: incorrect plugin name")
        if source != {"source": "local", "path": "./"}:
            errors.append("Codex marketplace: source must target repository root")
        if not isinstance(policy, dict) or not {
            "installation",
            "authentication",
        }.issubset(policy):
            errors.append("Codex marketplace: incomplete policy")
        if not entry.get("category"):
            errors.append("Codex marketplace: missing category")

    plugins = market.get("plugins", []) if market else []
    if market and market.get("name") != "better-codebase":
        errors.append("Claude marketplace: incorrect name")
    if len(plugins) != 1 or not isinstance(plugins[0], dict):
        errors.append("Claude marketplace: expected exactly one plugin entry")
    else:
        entry = plugins[0]
        if entry.get("name") != "better-codebase" or entry.get("source") != "./":
            errors.append("Claude marketplace: plugin name/source must target repository root")
        if versions and entry.get("version") not in versions:
            errors.append("Claude marketplace: version must match plugin manifests")


def validate_evals(errors: list[str]) -> None:
    evals_dir = ROOT / "evals"
    for relative in ("README.md", "prompt.md", "results/template.md"):
        if not (evals_dir / relative).is_file():
            errors.append(f"missing evals/{relative}")

    actual = tuple(
        sorted(
            str(path.parent.relative_to(evals_dir / "cases"))
            for path in (evals_dir / "cases").glob("*/*/oracle.json")
        )
    )
    if actual != EVAL_CASES:
        errors.append(f"evals/cases/: expected {EVAL_CASES}, found {actual}")
    if not 3 <= len(actual) <= 5:
        errors.append("evals/: comparative suite must contain 3 to 5 focused cases")

    for relative in EVAL_CASES:
        case_dir = evals_dir / "cases" / relative
        repo_dir = case_dir / "repo"
        readme_path = case_dir / "README.md"
        oracle_path = case_dir / "oracle.json"
        if not readme_path.is_file():
            errors.append(f"{case_dir.relative_to(ROOT)}: missing README.md")
        if not repo_dir.is_dir() or not any(path.is_file() for path in repo_dir.rglob("*")):
            errors.append(f"{case_dir.relative_to(ROOT)}: empty repo fixture")
        if not oracle_path.is_file():
            errors.append(f"{case_dir.relative_to(ROOT)}: missing oracle.json")
            continue

        oracle = load_json(oracle_path, errors)
        findings = oracle.get("findings")
        rejected = oracle.get("reject")
        if not isinstance(findings, list):
            errors.append(f"{oracle_path.relative_to(ROOT)}: findings must be a list")
            continue
        if not isinstance(rejected, list) or not rejected:
            errors.append(f"{oracle_path.relative_to(ROOT)}: reject must be non-empty")

        for finding in findings:
            if not isinstance(finding, dict):
                errors.append(f"{oracle_path.relative_to(ROOT)}: invalid finding")
                continue
            for key in (
                "id",
                "impact",
                "evidence",
                "mechanism",
                "smallest_safe_change",
                "verification",
            ):
                if not finding.get(key):
                    errors.append(
                        f"{oracle_path.relative_to(ROOT)}: finding missing {key}"
                    )
            evidence = finding.get("evidence", [])
            if not isinstance(evidence, list):
                continue
            for location in evidence:
                match = EVIDENCE_LOCATION.match(location) if isinstance(location, str) else None
                if not match:
                    errors.append(
                        f"{oracle_path.relative_to(ROOT)}: invalid evidence {location!r}"
                    )
                    continue
                file_part, line_text = match.groups()
                evidence_path = repo_dir / file_part
                if not evidence_path.is_file():
                    errors.append(
                        f"{oracle_path.relative_to(ROOT)}: missing evidence file {file_part}"
                    )
                    continue
                evidence_lines = evidence_path.read_text(encoding="utf-8").splitlines()
                line_count = len(evidence_lines)
                line_number = int(line_text)
                if line_number < 1 or line_number > line_count:
                    errors.append(
                        f"{oracle_path.relative_to(ROOT)}: evidence line out of range "
                        f"{location} (file has {line_count} lines)"
                    )
                elif not evidence_lines[line_number - 1].strip():
                    errors.append(
                        f"{oracle_path.relative_to(ROOT)}: evidence points to blank line "
                        f"{location}"
                    )


def validate_repository_docs(errors: list[str]) -> None:
    required = (
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "CHANGELOG.md",
        "AGENTS.md",
        "CLAUDE.md",
        ".github/workflows/validate.yml",
        ".github/pull_request_template.md",
    )
    for relative in required:
        if not (ROOT / relative).is_file():
            errors.append(f"missing {relative}")

    readme_path = ROOT / "README.md"
    if readme_path.is_file():
        readme = readme_path.read_text(encoding="utf-8")
        for name in SKILLS:
            if f"skills/{name}/SKILL.md" not in readme:
                errors.append(f"README.md: missing link to {name}")
        check_markdown_links(readme_path, errors)

    license_path = ROOT / "LICENSE"
    if license_path.is_file():
        license_text = license_path.read_text(encoding="utf-8")
        if not license_text.startswith("MIT License\n"):
            errors.append("LICENSE: must use MIT license text")
        if "Copyright (c) 2026 Better Codebase contributors" not in license_text:
            errors.append("LICENSE: incorrect anonymized copyright")

    for path in ROOT.rglob("*.md"):
        if ".git" not in path.parts:
            check_markdown_links(path, errors)


def main() -> int:
    errors: list[str] = []
    validate_skills(errors)
    validate_manifests(errors)
    validate_evals(errors)
    validate_repository_docs(errors)

    if errors:
        print("Repository validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(
        "OK: 8 skills, 7 owner links, 4 eval cases, Claude/Codex manifests, "
        "marketplaces, metadata, references, documentation, and MIT license"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
