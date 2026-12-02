"""Google Antigravity CLI adapter. Native primary agent with source-inspection tools only."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

AGENT = "better-codebase-eval-reviewer"
READ_TOOLS = ("view_file", "list_dir", "find_by_name", "grep_search")
# Antigravity can supply finish and send_message to custom agents automatically.
ALLOWED_TOOLS = frozenset((*READ_TOOLS, "finish", "send_message", "ask_permission"))


def profile_env(profile, inherited):
    profile.mkdir(parents=True, exist_ok=True)
    # Set the child process's real profile location. Do not source personal customizations.
    keys = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL", "TMP", "TEMP", "TMPDIR",
            "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "AGY_ADC_AUTH", "GOOGLE_APPLICATION_CREDENTIALS",
            "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_QUOTA_PROJECT", "GOOGLE_CLOUD_LOCATION"}
    env = {k: v for k, v in inherited.items() if k.upper() in keys or k.startswith("GIT_")}
    env.update(HOME=str(profile), USERPROFILE=str(profile), XDG_CONFIG_HOME=str(profile / "config"),
               XDG_CACHE_HOME=str(profile / "cache"), XDG_DATA_HOME=str(profile / "data"),
               APPDATA=str(profile / "AppData/Roaming"), LOCALAPPDATA=str(profile / "AppData/Local"),
               AGY_CLI_DISABLE_AUTO_UPDATE="true")
    return env


def prepare(work, resources, model, seconds, env):
    work, resources = Path(work).resolve(), Path(resources).resolve()
    if not model.strip() or type(seconds) is not int or seconds < 1:
        raise ValueError("Antigravity requires a model and positive timeout")
    # A fixture's own hooks or agents could change the treatment and run local processes.
    if any((work / p).exists() for p in (".agents", ".agent", "_agents", "_agent", ".mcp.json")):
        raise ValueError("fixture includes Antigravity customizations; isolate them before running the review")
    profile = work.parent / "antigravity-profile"
    child_env = profile_env(profile, env)
    config = profile / ".gemini/config"
    if (resources / "skills").is_dir():
        shutil.copytree(resources / "skills", config / "skills")
    agents = config / "agents"
    agents.mkdir(parents=True)
    fields = "\n".join("  - " + tool for tool in READ_TOOLS)
    (agents / (AGENT + ".md")).write_text(
        f"---\nname: {AGENT}\ndescription: Inspect repository source for the supplied review task.\n"
        f"mainAgent: true\nsubagent: false\ncommandExecutionPolicy: \"off\"\ntools:\n{fields}\n---\n"
        "Read the supplied source and report the requested findings.\n", encoding="utf-8")
    settings = dict(toolPermission="strict", allowNonWorkspaceAccess=False, enableTelemetry=False,
                    useG1Credits=False, permissions={"deny": ["command(*)", "write_file(*)"]})
    runner = env.get("BETTER_CODEBASE_AGY") or shutil.which("agy", path=env.get("PATH")) or "agy"
    if env.get("BETTER_CODEBASE_AGY") and not Path(runner).is_absolute():
        raise ValueError("BETTER_CODEBASE_AGY must be an absolute path")
    argv = [runner, "--agent", AGENT, "--model", model, "--mode", "plan", "--sandbox",
            "--settings", json.dumps(settings, separators=(",", ":")), "--add-dir", str(resources),
            "--print-timeout", f"{seconds}s", "--input-format", "stream-json", "--output-format", "stream-json"]
    return argv, "read/search-only primary agent; strict permissions; no command or write tools; disposable profile", child_env


def encode_input(prompt):
    return (json.dumps({"event": "user", "message": {"content": prompt}}, ensure_ascii=False) + "\n").encode("utf-8")


def decode_trace(trace):
    usage, models = [], []
    error = None
    init = None
    result = None
    conversation_ids = set()
    active_tools = set()
    for line in trace.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        event = record.get("event")
        payload = record.get(event) if isinstance(event, str) else None
        if not isinstance(payload, dict):
            continue
        for part in (record, payload):
            if "conversation_id" in part:
                value = part["conversation_id"]
                if isinstance(value, str) and value:
                    conversation_ids.add(value)
                else:
                    error = "invalid Antigravity conversation ID"
        if event == "init":
            if init is not None or result is not None:
                error = "unexpected additional or late Antigravity initialization"
                continue
            init = payload
            if isinstance(init.get("model"), str) and init["model"] not in models:
                models.append(init["model"])
            if init.get("agent") != AGENT or init.get("permission_mode") != "request-review":
                error = "Antigravity did not report the requested restricted primary agent"
            advertised = init.get("tools")
            if not isinstance(advertised, list) or not advertised or any(
                    not isinstance(tool, str) or tool not in ALLOWED_TOOLS for tool in advertised):
                error = "Antigravity did not report a source-inspection-only tool set"
            else:
                active_tools = set(advertised)
                if not {"view_file", "grep_search"} <= active_tools:
                    error = "Antigravity reviewer lacks source reading or text search"
        elif event == "step_update":
            if result is not None:
                error = "Antigravity emitted steps after its terminal result"
            if payload.get("step_type") == "tool":
                name = payload.get("tool_name")
                if not isinstance(name, str) or name not in active_tools:
                    error = f"unexpected Antigravity tool in review: {name}"
        elif event == "result":
            if result is not None:
                error = "multiple Antigravity terminal results for one review prompt"
                continue
            result = payload
    if len(conversation_ids) > 1:
        error = error or "Antigravity stream mixes conversation IDs"
    if result is None:
        return "", usage, models, error or "missing Antigravity terminal result"
    usage.append({k: result[k] for k in ("usage", "duration_seconds", "num_turns") if k in result})
    if result.get("status") != "SUCCESS":
        return "", usage, models, result.get("error") or f"Antigravity status {result.get('status')}"
    if init is None:
        error = error or "missing Antigravity initialization record"
    if "num_turns" in result and (type(result["num_turns"]) is not int or result["num_turns"] != 1):
        error = error or "Antigravity returned a different number of turns for one review prompt"
    response = result.get("response")
    if not isinstance(response, str) or not response.strip():
        error = error or "missing Antigravity final response"
    return response if isinstance(response, str) else "", usage, models, error
