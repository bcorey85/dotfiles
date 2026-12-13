"""The deny decision a gate prints, and the `[name]` tag its reason opens with. Python 3.9 stdlib only.

A gate imports this module in place of hook_input, so a Bash call that no gate blocks never loads script_utils.
hook_input re-exports these names for the callers that already import it.
"""

import json
import os
import re
import sys

# A gate tag: lowercase letters, digits, hyphens and underscores (`[git_force_push]`), then a space.
GATE_TAG = re.compile(r"\[[a-z0-9_-]+\] ")


def hook_name():
    """The name stderr messages open with; it also supplies the block reason's [name] tag.

    Scripts are snake_case files; the name stays the kebab-case hook id.
    """
    script_stem = os.path.splitext(os.path.basename(sys.argv[0] or "hook"))[0]
    return script_stem.replace("_", "-")


def refusal_reason(reason):
    """A block reason that opens with the gate's `[name]` tag, so a block names the gate that made it."""
    if GATE_TAG.match(reason):
        return reason
    return f"[{hook_name()}] {reason}"


def decision_line(decision, reason):
    """The one-line PreToolUse permission decision JSON, as `jq -nc` prints it. A block reason opens with its tag."""
    if decision == "deny":
        reason = refusal_reason(reason)
    encoded = json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return encoded.replace("\x7f", "\\u007f") + "\n"


def emit_decision(decision, reason):
    sys.stdout.buffer.write(decision_line(decision, reason).encode("utf-8", "replace"))
    sys.stdout.buffer.flush()
