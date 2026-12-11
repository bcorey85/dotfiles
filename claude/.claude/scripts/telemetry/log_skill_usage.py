#!/usr/bin/env python3
"""Skill usage telemetry for Claude Code: one review_scope row per skill invocation.

UserPromptSubmit carrying a `<command-name>` writes {skill, via: "user"}; a PostToolUse on the Skill
tool writes {skill, via: "model"}. Rows go through append-jsonl-row review_scope, which adds ts,
session and repo and defaults via to "agent" — the input row merges last, so this hook's via wins.
Writes nothing while the metrics switch is off (CLAUDE_TOOLKIT_TELEMETRY=1). Exits 5 on a payload that
is not valid JSON, like log_agent_usage.py; every other failure exits 0 without writing.
"""

import json
import os
import pathlib
import re
import subprocess
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import script_utils

COMMAND_NAME = re.compile(r"<command-name>\s*/?([^<]+?)\s*</command-name>")
APPEND_ROW = pathlib.Path(__file__).resolve().parent / "append-jsonl-row"


def skill_and_via(document):
    """(skill, via) for a skill invocation payload, or None when the payload names no skill."""
    if not isinstance(document, dict):
        return None
    event = document.get("hook_event_name")
    if event == "UserPromptSubmit":
        match = COMMAND_NAME.search(str(document.get("prompt") or ""))
        if match:
            return match.group(1).strip(), "user"
        return None
    if document.get("tool_name") == "Skill":
        tool_input = document.get("tool_input")
        if isinstance(tool_input, dict):
            skill = tool_input.get("skill") or tool_input.get("command")
            if skill:
                return str(skill).strip().lstrip("/"), "model"
    return None


def main():
    text = sys.stdin.read()
    try:
        document = json.loads(text) if text.strip() else {}
    except ValueError:
        sys.stderr.write("jq: error (at <stdin>:1): parse error\n")
        return 5
    found = skill_and_via(document)
    if found is None:
        return 0
    if not script_utils.telemetry_switch_on():
        return 0
    skill, via = found
    try:
        subprocess.run(
            [str(APPEND_ROW), "review_scope"],
            input=json.dumps({"skill": skill, "via": via}),
            text=True,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
