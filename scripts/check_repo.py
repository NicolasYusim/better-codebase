#!/usr/bin/env python3
"""Validate the Better Codebase repository including its YAML authoring metadata."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from xml.etree import ElementTree
from pathlib import Path, PurePosixPath, PureWindowsPath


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


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if not isinstance(key, str) or key in result:
            raise ValueError(f"expected a unique string key: {key!r}")
        result[key] = value
    return result


def yaml_object(source: str) -> dict:
    try:
        import yaml
    except ImportError:
        # macOS ships Psych with Ruby. Keep contributor checks usable without
        # changing system Python packages. Both paths disable object creation.
        script = """
require 'psych'
require 'json'
text = STDIN.read
def check(node)
  if node.is_a?(Psych::Nodes::Mapping)
    keys = node.children.each_slice(2).map { |k, _| k.value }
    abort 'duplicate YAML key' unless keys.uniq == keys
  end
  Array(node.children).each { |c| check(c) }
end
tree = Psych.parse_stream(text)
abort 'expected one YAML document' unless tree.children.length == 1
check(tree)
puts JSON.generate(Psych.safe_load(text))
"""
        try:
            result = subprocess.run(["ruby", "-e", script], input=source, text=True,
                                    capture_output=True, encoding="utf8", timeout=10)
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise ValueError("install PyYAML 6.x to validate YAML metadata") from exc
        if result.returncode:
            raise ValueError(f"invalid YAML: {result.stderr.splitlines()[0]}")
        data = json.loads(result.stdout)
    else:
        class UniqueLoader(yaml.SafeLoader):
            pass

        def mapping(loader, node):
            return unique_keys(loader.construct_pairs(node))
        UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
        try:
            data = yaml.load(source, Loader=UniqueLoader)
        except yaml.YAMLError as exc:
            raise ValueError(f"invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("expected YAML mapping at root")
    return data


def frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError("missing opening YAML delimiter")
    raw, delimiter, body = text[4:].partition("\n---\n")
    if not delimiter:
        raise ValueError("missing closing YAML delimiter")
    return yaml_object(raw), body


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate_agent(name, source):
    data = yaml_object(source)
    interface = data.get("interface")
    if not isinstance(interface, dict) or not all(nonempty(interface.get(key)) for key in
                                                  ("display_name", "short_description", "default_prompt")):
        raise ValueError("interface must contain display_name, short_description and default_prompt strings")
    if not re.search(rf"\${re.escape(name)}(?![\w-])", interface["default_prompt"]):
        raise ValueError(f"default_prompt must mention ${name}")
    policy = data.get("policy", {})
    if not isinstance(policy, dict) or ("allow_implicit_invocation" in policy and
                                        type(policy["allow_implicit_invocation"]) is not bool):
        raise ValueError("policy.allow_implicit_invocation must be boolean")
    if name == "better-codebase" and policy.get("allow_implicit_invocation") is not False:
        raise ValueError("orchestrator must require explicit invocation")


def load_json(path: Path, errors: list[str]) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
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
            errors.append(f"{path.relative_to(ROOT).as_posix()}: link escapes repository: {target}")
            continue
        if not resolved.exists():
            errors.append(f"{path.relative_to(ROOT).as_posix()}: broken relative link: {target}")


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
        if line_count >= 500:
            errors.append(f"{name}: SKILL.md has {line_count} lines; must be below 500")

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
        if not isinstance(description, str) or len(description) < 80:
            errors.append(f"{name}: description is too short to define triggers and boundaries")
        if not body.strip():
            errors.append(f"{name}: empty instruction body")

        try:
            validate_agent(name, metadata_file.read_text(encoding="utf8"))
        except ValueError as exc:
            errors.append(f"{name}: agents/openai.yaml: {exc}")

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


def validate_listing(interface, errors):
    """Check the directory limits and the square SVGs used by this plugin."""
    for key, limit in (("displayName", 30), ("shortDescription", 30), ("longDescription", 4000),
                       ("developerName", 80), ("websiteURL", 1024)):
        value = interface.get(key)
        if not nonempty(value) or len(value) > limit:
            errors.append(f"Codex listing: {key} needs 1 to {limit} characters")
    prompts = interface.get("defaultPrompt")
    if isinstance(prompts, list) and all(isinstance(s, str) for s in prompts):
        if len(prompts) > 3 or len(set(prompts)) != len(prompts) or any(len(s) > 128 for s in prompts):
            errors.append("Codex listing: use up to three unique prompts of at most 128 characters")
    for key in ("composerIcon", "composerIconDark", "logo", "logoDark"):
        name = interface.get(key)
        if not isinstance(name, str) or not re.fullmatch(r"\./assets/brand/[\w-]+\.svg", name):
            errors.append(f"Codex listing: invalid {key} path")
            continue
        path = ROOT / name
        try:
            if path.resolve() != path or path.stat().st_size > 5 * 1024 * 1024:
                raise ValueError("expected a regular SVG up to 5 MiB")
            svg = ElementTree.parse(path).getroot()
            size = int(svg.get("width", "0"))
            if (svg.tag != "{http://www.w3.org/2000/svg}svg" or size < 48 or
                    svg.get("height") != str(size) or svg.get("viewBox") != f"0 0 {size} {size}"):
                raise ValueError("expected a square SVG with a matching viewBox of at least 48 units")
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            errors.append(f"Codex listing: cannot use {key} ({exc})")


def validate_manifests(errors: list[str]) -> None:
    manifests = {
        "Codex": load_json(ROOT / ".codex-plugin/plugin.json", errors),
        "Claude": load_json(ROOT / ".claude-plugin/plugin.json", errors),
        "Vibe/Antigravity": load_json(ROOT / "plugin.json", errors),
    }
    codex_market = load_json(ROOT / ".agents/plugins/marketplace.json", errors)
    market = load_json(ROOT / ".claude-plugin/marketplace.json", errors)

    versions = set()
    for label, manifest in manifests.items():
        if not manifest:
            errors.append(f"{label} manifest: empty or missing manifest")
            continue
        if manifest.get("name") != "better-codebase":
            errors.append(f"{label} manifest: incorrect name")
        if not nonempty(manifest.get("description")):
            errors.append(f"{label} manifest: missing description")
        version = manifest.get("version", "")
        if not isinstance(version, str) or not SEMVER.fullmatch(version):
            errors.append(f"{label} manifest: invalid semantic version {version!r}")
        else:
            versions.add(version)
        if label in ("Codex", "Claude") and manifest.get("skills") != "./skills/":
            errors.append(f"{label} manifest: skills must be ./skills/")
        if manifest.get("license") != "MIT":
            errors.append(f"{label} manifest: license must be MIT")
        author = manifest.get("author", {})
        if not isinstance(author, dict) or author.get("name") != "Better Codebase contributors":
            errors.append(f"{label} manifest: incorrect anonymized author")
    if len(versions) > 1:
        errors.append(f"plugin manifest versions differ: {sorted(versions)}")
    if manifests["Vibe/Antigravity"].get("$schema") != "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json":
        errors.append("Vibe/Antigravity manifest: expected Agent Plugins 1.0 schema")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    latest = re.search(r"^## \[([^\]]+)\](?:\s|$)", changelog, re.MULTILINE)
    for version in versions:
        if latest is None or latest.group(1) != version:
            errors.append(f"plugin version {version} must match latest release in CHANGELOG.md")

    codex = manifests["Codex"]
    if codex:
        interface = codex.get("interface", {})
        if not isinstance(interface, dict):
            errors.append("Codex manifest: interface must be an object")
        else:
            validate_listing(interface, errors)
            if not nonempty(interface.get("category")):
                errors.append("Codex manifest: interface.category requires text")
            for key in ("capabilities", "defaultPrompt"):
                entries = interface.get(key)
                if not isinstance(entries, list) or not entries or not all(map(nonempty, entries)):
                    errors.append(f"Codex manifest: interface.{key} requires a non-empty list of strings")

    codex_plugins = codex_market.get("plugins", []) if codex_market else []
    if codex_market and codex_market.get("name") != "better-codebase":
        errors.append("Codex marketplace: incorrect name")
    if not isinstance(codex_plugins, list) or len(codex_plugins) != 1 or not isinstance(codex_plugins[0], dict):
        errors.append("Codex marketplace: expected exactly one plugin entry")
    else:
        entry = codex_plugins[0]
        source = entry.get("source", {})
        policy = entry.get("policy", {})
        if entry.get("name") != "better-codebase":
            errors.append("Codex marketplace: incorrect plugin name")
        if source != {"source": "local", "path": "./"}:
            errors.append("Codex marketplace: source must target repository root")
        if not isinstance(policy, dict) or not all(nonempty(policy.get(k)) for k in ("installation", "authentication")):
            errors.append("Codex marketplace: incomplete policy")
        if not nonempty(entry.get("category")):
            errors.append("Codex marketplace: missing category")

    plugins = market.get("plugins", []) if market else []
    if market and market.get("name") != "better-codebase":
        errors.append("Claude marketplace: incorrect name")
    if not isinstance(plugins, list) or len(plugins) != 1 or not isinstance(plugins[0], dict):
        errors.append("Claude marketplace: expected exactly one plugin entry")
    else:
        entry = plugins[0]
        if entry.get("name") != "better-codebase" or entry.get("source") != "./":
            errors.append("Claude marketplace: plugin name/source must target repository root")
        if versions and (not isinstance(entry.get("version"), str) or entry["version"] not in versions):
            errors.append("Claude marketplace: version must match plugin manifests")


def validate_evals(errors: list[str]) -> None:
    evals_dir = ROOT / "evals"
    for relative in ("README.md", "prompt.md", "results/template.md"):
        if not (evals_dir / relative).is_file():
            errors.append(f"missing evals/{relative}")

    cases = evals_dir / "cases"
    actual = sorted(p for p in cases.glob("*/*") if p.is_dir())
    for relative in EVAL_CASES:
        if cases / relative not in actual:
            errors.append(f"missing fast eval case: {relative}")
    for case_dir in actual:
        if not case_dir.resolve().is_relative_to(cases.resolve()) or case_dir.is_symlink():
            errors.append(f"{case_dir.relative_to(ROOT)}: fixture directory cannot escape the cases root")
            continue
        repo_dir = case_dir / "repo"
        oracle_path = case_dir / "oracle.json"
        if not (case_dir / "README.md").is_file():
            errors.append(f"{case_dir.relative_to(ROOT)}: missing README.md")
        if not repo_dir.is_dir() or not any(path.is_file() for path in repo_dir.rglob("*")):
            errors.append(f"{case_dir.relative_to(ROOT)}: empty repo fixture")
        oracle = load_json(oracle_path, errors)
        for error in oracle_errors(oracle, repo_dir, case_dir.name):
            errors.append(f"{oracle_path.relative_to(ROOT)}: {error}")


def oracle_errors(oracle, repo_dir, case):
    if repo_dir.is_symlink():
        yield "repo fixture root cannot be a symlink"
        return
    if oracle.get("case") != case:
        yield "case must match directory"
    rejected = oracle.get("reject")
    if not isinstance(rejected, list) or not rejected or not all(map(nonempty, rejected)):
        yield "reject must contain non-empty strings"
    findings = oracle.get("findings")
    if not isinstance(findings, list):
        yield "findings must be a list"
        return
    ids = set()
    for finding in findings:
        if not isinstance(finding, dict):
            yield "finding must be an object"
            continue
        for key in ("id", "mechanism", "smallest_safe_change", "verification"):
            if not nonempty(finding.get(key)):
                yield f"finding requires non-empty {key}"
        finding_id = finding.get("id")
        if isinstance(finding_id, str):
            if finding_id in ids:
                yield f"duplicate finding id {finding_id}"
            ids.add(finding_id)
        if finding.get("impact") not in ("HIGH", "MEDIUM", "LOW"):
            yield "impact must be HIGH, MEDIUM or LOW"
        evidence = finding.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            yield "evidence must be a non-empty list of locations"
            continue
        for location in evidence:
            match = EVIDENCE_LOCATION.fullmatch(location) if isinstance(location, str) else None
            if not match:
                yield f"invalid evidence {location!r}"
                continue
            name, number = match.groups()
            path = PurePosixPath(name)
            source = repo_dir / path
            try:
                if (path.is_absolute() or PureWindowsPath(name).anchor or "\\" in name or ".." in path.parts
                        or not source.resolve().is_relative_to(repo_dir.resolve()) or not source.is_file()):
                    yield f"invalid fixture evidence path: {name}"
                    continue
                lines = source.read_text(encoding="utf8").splitlines()
                offset = int(number) - 1
                if offset < 0 or offset >= len(lines) or not lines[offset].strip():
                    yield f"evidence must identify a non-empty source line: {location}"
            except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
                yield f"unreadable evidence {location!r}: {exc}"


def validate_repository_docs(errors: list[str]) -> None:
    required = (
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "CHANGELOG.md",
        "AGENTS.md",
        ".claude/CLAUDE.md",
        ".github/workflows/validate.yml",
        ".github/pull_request_template.md",
    )
    for relative in required:
        if not (ROOT / relative).is_file():
            errors.append(f"missing {relative}")

    if (ROOT / "CLAUDE.md").exists():
        errors.append("CLAUDE.md at the plugin root triggers a Claude Code warning. Use .claude/CLAUDE.md.")
    instructions = ROOT / ".claude" / "CLAUDE.md"
    if instructions.is_file() and instructions.read_text(encoding="utf-8").strip() != "@../AGENTS.md":
        errors.append(".claude/CLAUDE.md must import the shared contributor instructions with @../AGENTS.md")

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
        license_bytes = license_path.read_bytes()
        for name in SKILLS:
            notice = ROOT / "skills" / name / "LICENSE"
            if notice.is_symlink() or not notice.is_file() or notice.read_bytes() != license_bytes:
                errors.append(f"skills/{name}/LICENSE: expected a regular file identical to the root LICENSE")

    for path in ROOT.rglob("*.md"):
        if ".git" not in path.parts and not path.is_relative_to(ROOT / ".local-evals"):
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
        "OK: 8 skills, 7 owner links, eval cases, Claude/Codex/Vibe/Antigravity manifests, "
        "marketplaces, metadata, references, documentation, and MIT license"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
