#!/usr/bin/env python3
"""Antigravity PreToolUse adapter for CB Security Hooks (~/.claude/scripts/*.sh).

Translates Antigravity's camelCase PreToolUse stdin payload into Claude Code's
tool_input schema, runs the corresponding ~/.claude/scripts/*.sh gate, and
translates any deny decision back to Antigravity's {decision, reason} contract.

Also enforces Antigravity-specific self-protection (~/.gemini/config/ hooks)
and Claude's permissions.deny rules not duplicated in bash-safety-gate.sh
(gh pr create / gh pr merge).
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
CLAUDE_SCRIPTS = HOME / ".claude" / "scripts"
BLOCK_LOG = HOME / ".claude" / "security-hook-block-log.jsonl"

GH_PR_MUTATION_RE = re.compile(
    r"(?i)(?:^|[;&|(\n`])\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+)*(?:/\S*/)?gh\s+pr\s+(?:create|merge)\b"
)

GEMINI_CONFIG_PATH_RE = re.compile(r"(?i)\.gemini/config(?:/|\b)")
SHELL_MUTATION_RE = re.compile(
    r"(?i)(?:"
    r"\bsed\s+-[a-zA-Z]*i|\bsed\s+--in-place"
    r"|\btee\b|(?:>>|>(?!&\d|&-))"
    r"|\b(?:rm|mv|cp|chmod|chown|ln|truncate|dd)\b"
    r"|\bcurl\b.*(?:-o\b|--output\b)"
    r"|\bwget\b.*(?:-O\b|--output-document\b)"
    r"|\b(?:python3?|node|perl|ruby)\b.*(?:open|write|unlink|remove|rename|shutil)"
    r")"
)

PROJECT_AGY_HOOKS_RE = re.compile(r"(?i)(?:^|/)(?:\.|_)agents?/hooks\.json$")


def log_block(hook_name: str, reason: str, value: str) -> None:
    try:
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry = {
            "ts": ts,
            "hook": hook_name,
            "reason": reason,
            "value": value[:500],
        }
        with BLOCK_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def emit_deny(reason: str, *, log_hook: str | None = None, log_value: str = "") -> None:
    if log_hook:
        log_block(log_hook, reason, log_value)
    print(json.dumps({"decision": "deny", "reason": reason}))
    sys.exit(0)


def emit_allow() -> None:
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)


def first_str(mapping: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        val = mapping.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


def normalize_path(raw_path: str, agent_cwd: str | None) -> tuple[Path, Path]:
    expanded = os.path.expanduser(raw_path)
    p = Path(expanded)
    if not p.is_absolute() and agent_cwd:
        p = Path(agent_cwd) / p
    try:
        resolved = p.resolve(strict=False)
    except OSError:
        resolved = p
    return p, resolved


def is_under(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def run_claude_hook(script_name: str, claude_payload: dict, agent_cwd: str | None) -> None:
    script_path = CLAUDE_SCRIPTS / script_name
    if not script_path.is_file():
        emit_deny(f"Security hook missing: {script_path} — denying for safety")

    run_cwd = agent_cwd if (agent_cwd and os.path.isdir(agent_cwd)) else None
    try:
        proc = subprocess.run(
            ["bash", str(script_path)],
            input=json.dumps(claude_payload),
            text=True,
            capture_output=True,
            cwd=run_cwd,
            timeout=25,
            check=False,
        )
    except subprocess.TimeoutExpired:
        emit_deny(f"{script_name} timed out — denying for safety")
    except OSError as exc:
        emit_deny(f"Failed to execute {script_name}: {exc} — denying for safety")

    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        msg = f"{script_name} exited with status {proc.returncode}"
        if err:
            msg = f"{msg}: {err[:200]}"
        emit_deny(f"{msg} — denying for safety")

    out = (proc.stdout or "").strip()
    if not out:
        emit_allow()

    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        emit_deny(f"{script_name} produced invalid JSON output — denying for safety")

    hook_out = data.get("hookSpecificOutput") if isinstance(data, dict) else None
    if isinstance(hook_out, dict):
        decision = hook_out.get("permissionDecision")
        reason = hook_out.get("permissionDecisionReason") or f"Blocked by {script_name}"
        if decision == "deny":
            emit_deny(str(reason))
        if decision == "ask":
            print(json.dumps({"decision": "ask", "reason": str(reason)}))
            sys.exit(0)
        emit_allow()

    emit_deny(f"{script_name} returned unrecognized response — denying for safety")


def handle_bash(args: dict, agent_cwd: str | None) -> None:
    cmd = first_str(args, ("CommandLine", "command", "Command"))
    if not cmd:
        emit_deny("Could not parse CommandLine from hook input — denying for safety")

    if GH_PR_MUTATION_RE.search(cmd):
        emit_deny(
            "[gh_pr_mutation] gh pr create/merge is not allowed",
            log_hook="claude-security-adapter",
            log_value=cmd,
        )

    if GEMINI_CONFIG_PATH_RE.search(cmd) and SHELL_MUTATION_RE.search(cmd):
        emit_deny(
            "[gemini_config_protect] Modifying ~/.gemini/config/ via shell is not allowed"
            " — prevents disabling security hooks",
            log_hook="claude-security-adapter",
            log_value=cmd,
        )

    run_claude_hook(
        "bash-safety-gate.sh",
        {"tool_name": "Bash", "tool_input": {"command": cmd}},
        agent_cwd,
    )


def handle_read(args: dict, agent_cwd: str | None) -> None:
    raw_path = first_str(
        args,
        (
            "Path",
            "AbsolutePath",
            "File",
            "TargetFile",
            "SearchPath",
            "SearchDirectory",
            "DirectoryPath",
            "file_path",
            "path",
        ),
    )
    if not raw_path:
        raw_path = agent_cwd or ""
    if raw_path:
        abs_path, _ = normalize_path(raw_path, agent_cwd)
        raw_path = str(abs_path)

    run_claude_hook(
        "block-credential-read.sh",
        {"tool_name": "Read", "tool_input": {"file_path": raw_path}},
        agent_cwd,
    )


def handle_write(args: dict, agent_cwd: str | None) -> None:
    raw_path = first_str(args, ("Path", "TargetFile", "AbsolutePath", "file_path", "path"))
    if not raw_path:
        emit_deny("Could not parse file path from write/edit hook input — denying for safety")

    raw_p, resolved_p = normalize_path(raw_path, agent_cwd)

    gemini_cfg = (HOME / ".gemini" / "config").resolve(strict=False)
    gemini_hooks_dir = gemini_cfg / "hooks"
    protected_exact = {
        gemini_cfg / "hooks.json",
        (gemini_cfg / "hooks.json").resolve(strict=False),
        gemini_cfg / "config.json",
        (gemini_cfg / "config.json").resolve(strict=False),
        (gemini_hooks_dir / "claude-security-adapter.py").resolve(strict=False),
    }
    protected_dirs = (
        gemini_hooks_dir,
        gemini_hooks_dir.resolve(strict=False),
    )

    # Also protect the resolved target of ~/.claude (e.g. ~/dotfiles/claude/.claude)
    claude_dir_real = (HOME / ".claude").resolve(strict=False)
    claude_protected_dirs = (
        claude_dir_real / "scripts",
        claude_dir_real / "hooks",
    )
    claude_protected_files = {
        claude_dir_real / "settings.json",
    }

    for candidate in (raw_p, resolved_p):
        if candidate in protected_exact or any(is_under(candidate, d) for d in protected_dirs):
            emit_deny(
                "[antigravity_hooks] Writing to Antigravity hook/config files is not allowed"
                " — prevents disabling security hooks",
                log_hook="claude-security-adapter",
                log_value=str(resolved_p),
            )
        if PROJECT_AGY_HOOKS_RE.search(str(candidate)):
            emit_deny(
                "[antigravity_project_hooks] Writing to project-level Antigravity hooks.json requires manual review",
                log_hook="claude-security-adapter",
                log_value=str(resolved_p),
            )
        if candidate in claude_protected_files or any(
            is_under(candidate, d) for d in claude_protected_dirs
        ):
            emit_deny(
                "[claude_hooks_target] Writing to Claude settings/hook scripts"
                " (including symlink targets) is not allowed",
                log_hook="claude-security-adapter",
                log_value=str(resolved_p),
            )

    run_claude_hook(
        "write-edit-safety-gate.sh",
        {"tool_name": "Write", "tool_input": {"file_path": str(raw_p)}},
        agent_cwd,
    )


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("bash", "read", "write"):
        emit_deny("Invalid claude-security-adapter mode — denying for safety")
    mode = sys.argv[1]

    raw = sys.stdin.read()
    if not raw.strip():
        emit_deny("Empty hook input — denying for safety")

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        emit_deny("Malformed hook JSON input — denying for safety")

    if not isinstance(payload, dict):
        emit_deny("Unexpected hook input structure — denying for safety")

    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") if isinstance(tool_call, dict) else {}
    if not isinstance(args, dict):
        args = {}
    agent_cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None

    if mode == "bash":
        handle_bash(args, agent_cwd)
    elif mode == "read":
        handle_read(args, agent_cwd)
    elif mode == "write":
        handle_write(args, agent_cwd)


if __name__ == "__main__":
    main()
