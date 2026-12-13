#!/usr/bin/env python3
"""One headless review-loop call and its role file. Pi reads the prompt on stdin and returns text.

Claude Code and Antigravity share this interface:
  <claude|agy> -p <prompt> --output-format json [--json-schema <schema>] [--model <model>] [--effort <effort>]
claude alone also takes [--tools <names>] and [--append-system-prompt <text>].
claude runs lean: no MCP servers and no skills.
"""

import json
import os
import pathlib
import subprocess
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in ("../lib",)]
import format_files
import script_utils

HARNESS_PROTECTED_FILES = {
    "claude": (*sorted(format_files.PROMPT_MARKDOWN_NAMES), "settings.json"),
    "agy": ("AGENTS.md", "GEMINI.md"),
    "pi": (
        *sorted(format_files.PROMPT_MARKDOWN_NAMES),
        "settings.json",
        "AGENTS.override.md",
        "AGENTS.MD",
        "CLAUDE.MD",
        ".pi/SYSTEM.md",
        ".pi/APPEND_SYSTEM.md",
    ),
}

HARNESS_REVIEW_FLAGS = {
    "agy": ("--mode", "plan"),
}

HARNESS_LEAN_FLAGS = {
    "claude": ("--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands"),
}


def read_role_file(agents_dir, role):
    """The raw text of the role's agent file, or "" with no agents dir or no such file."""
    if not agents_dir:
        return ""
    role_path = os.path.join(agents_dir, f"{role}.md")
    if not os.path.isfile(role_path):
        return ""
    with open(role_path, encoding="utf-8") as handle:
        return handle.read()


def role_body(agents_dir, role):
    """The role's agent file without its frontmatter, or "" with no such file."""
    return script_utils.FRONTMATTER.sub("", read_role_file(agents_dir, role), count=1)


def load_role_tools(agents_dir, role):
    tools_value = script_utils.frontmatter_value(read_role_file(agents_dir, role), "tools")
    if not tools_value:
        return None
    names = [part.strip() for part in tools_value.split(",") if part.strip()]
    return ",".join(names) if names else None


def preloaded_skills(agents_dir, role):
    """The skills the agent's frontmatter preloads, as live hands them to `claude -p --agent`."""
    if not agents_dir:
        return ""
    claude_home = pathlib.Path(agents_dir).resolve().parent
    return script_utils.preloaded_skills_prompt(role, claude_home=claude_home)


def invoke_pi(repo, prompt, schema_json, model, effort, read_only, system_append, timeout, tools):
    """Run Pi in print mode. A structured reply must parse before the loop can use it."""
    cmd = ["pi", "-p", "--mode", "text", "--no-session", "--model", model]
    allowed = ["read", "grep", "find", "ls"]
    if read_only:
        cmd += ["--no-approve", "--no-extensions", "--no-mcp"]
    else:
        names = set(tools.split(",")) if tools else {"Bash", "Edit", "Write"}
        allowed.extend(name.lower() for name in ("Bash", "Edit", "Write") if name in names)
    cmd += ["--tools", ",".join(allowed)]
    if effort:
        cmd += ["--thinking", effort]
    if system_append:
        cmd += ["--append-system-prompt", system_append]
    if schema_json:
        prompt += f"\nReturn only a JSON object matching this schema:\n{schema_json}"
    proc = subprocess.run(cmd, input=prompt, cwd=repo, capture_output=True, text=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(f"pi failed (rc={proc.returncode}): {proc.stderr.strip()}")
    return harness_reply({"result": proc.stdout.strip()}, schema_json)


def invoke_harness(
    harness,
    repo,
    prompt,
    schema_json=None,
    model=None,
    effort=None,
    tools=None,
    skip_permissions=False,
    read_only=False,
    system_append="",
    timeout=None,
):
    if harness == "pi":
        return invoke_pi(repo, prompt, schema_json, model, effort, read_only, system_append, timeout, tools)
    if system_append and harness != "claude":
        prompt = f"{system_append}\n\n---\n\n{prompt}"
    cmd = [harness, "-p", prompt, "--output-format", "json", *HARNESS_LEAN_FLAGS.get(harness, ())]
    if system_append and harness == "claude":
        cmd += ["--append-system-prompt", system_append]
    cmd += option_flags(harness, schema_json, model, effort, tools)
    if read_only:
        cmd += list(HARNESS_REVIEW_FLAGS.get(harness, ()))
    if skip_permissions:
        cmd += ["--dangerously-skip-permissions"]
    print(
        f"review_driver: {harness} call: prompt {len(prompt)} chars, system append {len(system_append)} chars",
        file=sys.stderr,
        flush=True,
    )
    harness_env = {**os.environ, "CLAUDE_CODE_ENTRYPOINT": "dotfiles-review"}
    proc = subprocess.run(cmd, cwd=repo, env=harness_env, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        stdout_error = harness_error_text(proc.stdout)
        raise RuntimeError(f"{harness} failed (rc={proc.returncode}): {proc.stderr.strip()} {stdout_error}".strip())
    raw = json.loads(proc.stdout)
    return harness_reply(raw, schema_json)


def harness_error_text(stdout):
    """What a failed harness run printed to stdout: its JSON reply's errors and result, else the raw tail."""
    try:
        raw = json.loads(stdout)
    except json.JSONDecodeError:
        return stdout.strip()[-2000:]
    if not isinstance(raw, dict):
        return stdout.strip()[-2000:]
    errors = raw.get("errors") if isinstance(raw.get("errors"), list) else []
    parts = [*errors, raw.get("result")]
    return "; ".join(str(part) for part in parts if part)


def option_flags(harness, schema_json, model, effort, tools):
    flags = []
    if schema_json:
        flags += ["--json-schema", schema_json]
    if model:
        flags += ["--model", model]
    if effort:
        flags += ["--effort", effort]
    if harness == "claude" and tools:
        flags += ["--tools", tools]
    return flags


def harness_reply(raw, schema_json):
    """The structured output of a harness reply, else its result text: as text with no schema, else parsed as JSON."""
    if not isinstance(raw, dict):
        return raw
    if isinstance(raw.get("structured_output"), dict):
        return raw["structured_output"]
    result = raw.get("result")
    if not isinstance(result, str):
        return raw
    if not schema_json:
        return result
    try:
        return json.loads(result)
    except json.JSONDecodeError:
        return {"text": result}
