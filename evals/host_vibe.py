"""Mistral Vibe's headless CLI with an isolated profile and explicitly selected provider."""
from __future__ import annotations

from ipaddress import ip_address
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit


MODEL_ALIAS = "better-codebase-eval"
DEFAULT_BASE = "http://127.0.0.1:8080/v1"


def check_version(value):
    match = re.fullmatch(r"vibe (\d+)\.(\d+)\.\d+(?:[-+][^ ]+)?", value)
    if not match or (int(match[1]), int(match[2])) < (3, 2):
        raise ValueError(f"Vibe requires the 3.2+ headless CLI; found {value}")


def authorize_provider(env):
    # This path is reached only for an explicitly requested live Mistral-hosted run.
    key = os.environ.get("MISTRAL_API_KEY")
    if not key:
        raise ValueError("explicit hosted Vibe run requires an existing MISTRAL_API_KEY")
    env["MISTRAL_API_KEY"] = key


def local_base(value):
    url = urlsplit(value)
    try:
        valid = (url.scheme == "http" and ip_address(url.hostname or "").is_loopback
                 and url.port is not None and url.username is None and url.password is None
                 and not url.query and not url.fragment and url.path.rstrip("/") == "/v1")
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("--vibe-base-url needs a literal loopback HTTP address, port and /v1 path")
    return value.rstrip("/")


def prepare(work, resources, output, model, condition, seconds, base=DEFAULT_BASE, context=32768, provider="local"):
    if condition == "native":
        raise ValueError("native diff baseline requires Codex; Vibe supports ordinary and skill reviews")
    if not isinstance(model, str) or not model.strip() or context < 1:
        raise ValueError("Vibe requires a served model name and a positive context budget")
    if provider not in ("local", "mistral"):
        raise ValueError("Vibe provider must be local or mistral")
    if provider == "mistral" and base != DEFAULT_BASE:
        raise ValueError("--vibe-base-url applies only to the local provider")
    base = local_base(base)
    profile = work.parent / "vibe-profile"
    profile.mkdir()
    home = profile / ".vibe"
    home.mkdir()
    skills = condition.startswith("skill")
    tools = ["read_file"] + (["skill"] if skills else [])
    agent_config = [
        "strict_config = true", "enable_telemetry = false", "enable_auto_update = false",
        "enable_update_checks = false", "enable_builtin_models = false", 'outside_workdir = "deny"',
        "enable_connectors = false", "enable_mcp = false", "enable_subagents = false",
        "enable_background_processes = false", "enable_model_catalog = false", 'default_approval_policy = "ask"',
        f"enabled_tools = {json.dumps(tools)}",
        'enabled_skills = ["better-*"]' if skills else 'disabled_skills = ["*"]',
        f'skill_paths = [{json.dumps(str(resources / "skills"), ensure_ascii=False)}]' if skills else "skill_paths = []",
        f'active_model = "{MODEL_ALIAS}"',
        '[tools.bash]', 'permission = "never"', '[tools.write_file]', 'permission = "never"',
        '[tools.edit]', 'permission = "never"',
    ]
    provider_name = provider
    if provider == "local":
        provider_name = "eval-local"
        agent_config += ['[[providers]]', 'name = "eval-local"', f'api_base = {json.dumps(base)}',
                         'api_style = "openai"', 'backend = "generic"']
    agent_config += [
        '[[models]]', f'name = {json.dumps(model, ensure_ascii=False)}',
        f'provider = {json.dumps(provider_name)}',
        f'alias = "{MODEL_ALIAS}"', f"max_context_length = {context}",
    ]
    (home / "config.toml").write_text("\n".join(agent_config) + "\n", encoding="utf8")
    # Vibe reads credentials/plugins from its homes. Only pass operating-system
    # variables needed to run the installed CLI, with a new home on every run.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG",
                                      "TMP", "TEMP", "TMPDIR") if k in os.environ}
    env.update(HOME=str(profile), USERPROFILE=str(profile), VIBE_HOME=str(home),
               XDG_CONFIG_HOME=str(profile / "config"), XDG_CACHE_HOME=str(profile / "cache"),
               XDG_DATA_HOME=str(profile / "data"), XDG_STATE_HOME=str(profile / "state"),
               APPDATA=str(profile / "config"), LOCALAPPDATA=str(profile / "cache"),
               VIBE_TEST_DISABLE_KEYRING="1", PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring", NO_PROXY="*")
    argv = ["vibe", "--prompt", "--model", MODEL_ALIAS, "--output", "streaming", "--output-dir",
            str(output / "vibe-export"), "--time-limit", str(seconds), "--approval-policy", "ask"]
    for tool in tools:
        argv.extend(["--enabled-tools", tool])
    if skills or (resources / "input.patch").is_file():
        argv.extend(["--add-dir", str(resources)])
    permissions = f"Vibe {', '.join(tools)}; shell, writes and edits denied; outside_workdir=deny; isolated profile"
    settings = {"provider": base if provider == "local" else "mistral", "served_model": model, "active_alias": MODEL_ALIAS,
                "context_length": context, "tools": tools}
    return argv, permissions, env, settings


def decode(text, export_dir, expected_model=None, provider=None):
    final, observed_models = "", []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "message" or event.get("role") != "assistant":
            continue
        content = event.get("content")
        if isinstance(content, list):
            content = "".join(block["text"] for block in content if isinstance(block, dict)
                              and block.get("type") == "text" and isinstance(block.get("text"), str))
        if isinstance(content, str) and content.strip():
            final = content
        if isinstance(event.get("model"), str) and event["model"] not in observed_models:
            observed_models.append(event["model"])
    path = Path(export_dir) / "export.json"
    if not path.is_file():
        return final, [], observed_models, "missing Vibe run export"
    export = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(export, dict) or export.get("schema_version") != 1:
        raise ValueError("unsupported Vibe export schema")
    usage = [{k: export[k] for k in ("usage", "cost_usd", "steps", "stop_reason", "outcome", "limits")
              if k in export}]
    error = None if export.get("outcome") == "finished" else export.get("error") or export.get("outcome") or "missing outcome"
    if not error:
        config = export.get("config")
        if not isinstance(config, dict):
            return final, usage, observed_models, "Vibe export lacks the effective config"
        tools = config.get("tools")
        if (not isinstance(tools, dict) or not all(isinstance(tools.get(k), dict) and tools[k].get("permission") == "never"
                    for k in ("bash", "write_file", "edit")) or config.get("outside_workdir") != "deny"
                or config.get("enable_mcp") is not False or config.get("enable_connectors") is not False
                or config.get("enable_subagents") is not False or config.get("bypass_tool_permissions") is not False):
            error = "Vibe export does not confirm the requested review permissions"
        if expected_model:
            name = "mistral" if provider == "mistral" else "eval-local"
            models = config.get("models")
            selected = models.get(MODEL_ALIAS) if isinstance(models, dict) else None
            if (config.get("active_model") != MODEL_ALIAS or not isinstance(selected, dict)
                    or selected.get("name") != expected_model or selected.get("provider") != name):
                error = "Vibe export does not confirm the requested model and provider"
    return final, usage, observed_models, error
