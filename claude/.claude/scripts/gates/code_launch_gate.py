#!/usr/bin/env python3
"""PreToolUse hook on Skill: deny a `code` launch on a plan whose code fork from this session still runs.

A second run on one plan works beside the first on the same files. The deny names the running fork's agent id and
says how to message or replace it. Subagent calls are exempt. A launch without a plan path skips only the
running-fork check; the checkout-holder check still applies to the launch checkout.

Fail-open: any error exits 0 with no decision and names the gate on stderr, because a false deny blocks a launch.
"""
import json
import os
import pathlib
import sys

_SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(_SCRIPT_DIR), "lib")]
import gate_refusal
import script_utils
from code_fork_runs import code_forks, fork_is_running, is_code_skill, plan_path
from plan_checkout import repo_root_for_plan
from session_registry import checkout_holder_refusal, process_start_epoch

DENY_TEXT = ("code-fork {ids} from this session still runs on {plan}. Send it the ruling or feedback with "
             "SendMessage to that agent id; do not launch a second run. To replace it, SendMessage it `stop` and "
             "wait for its stop, run python3 ~/.claude/scripts/code/fork_children.py <its id> (it names live "
             "agents and stops its /code review loop), TaskStop each agent it names (for a launch with no agent "
             "id yet, rerun it once it names one), then TaskStop the fork, then launch.")


def running_forks(event, plan):
    """The agent ids of this session's code forks on `plan` whose transcript shows them running."""
    process_start = process_start_epoch(event.get("session_id"))
    if process_start is None:
        return []
    session_transcript = event["transcript_path"]
    running = []
    for agent_id, fork_plan in code_forks(session_transcript):
        if fork_plan != plan:
            continue
        fork_transcript = script_utils.subagent_transcript_path(session_transcript, agent_id)
        if fork_is_running(fork_transcript, process_start):
            running.append(agent_id)
    return running


def second_launch_reason(event):
    """Return the checkout-holder refusal, the same-session running-fork refusal, or None."""
    if os.environ.get("CLAUDE_SKIP_HOOKS"):
        return None
    if event.get("tool_name") != "Skill" or event.get("agent_id"):
        return None
    tool_input = event.get("tool_input") or {}
    if not is_code_skill(tool_input.get("skill")):
        return None
    cwd = event.get("cwd")
    plan = plan_path(tool_input.get("args"), cwd)
    repo = repo_root_for_plan(pathlib.Path(plan)) if plan and os.path.isfile(plan) else None
    if repo is None and cwd:
        repo = script_utils.repo_root(cwd)
    if repo is not None:
        holder_reason = checkout_holder_refusal(repo, event.get("session_id"), "code_launch_gate")
        if holder_reason:
            return holder_reason
    if plan is None:
        return None
    ids = running_forks(event, plan)
    if not ids:
        return None
    return DENY_TEXT.format(ids=", ".join(ids), plan=plan)


def main():
    try:
        event = json.loads(sys.stdin.read())
        reason = second_launch_reason(event)
        if reason:
            gate_refusal.emit_decision("deny", reason)
    except Exception as error:  # fail-open: a gate bug never blocks a launch
        sys.stderr.write(f"code_launch_gate: {type(error).__name__}: {error}\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
