#!/usr/bin/env python3
"""PreToolUse hook on Skill: block overlapping `code` runs from this session.

Block a start when another session holds the target checkout (the plan's checkout, else the start checkout),
or when this session's code-fork still runs on the named plan. A pathless resume checks code-forks on named plans in
the current checkout instead; any other start without a plan path skips only the running code-fork check. The
code-fork block names the running code-fork's agent id and says how to message or replace it. A subagent's call is
exempt.

Fail-open: any error exits 0 with no decision and names the gate on stderr, because a false block stops a start.
"""

import functools
import json
import os
import pathlib
import sys

_SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(_SCRIPT_DIR), "lib")]
import gate_refusal
import script_utils
from code_fork_runs import code_forks, fork_is_running, is_code_skill, parse_launch_args
from plan_format import repo_root_for_plan
from session_registry import checkout_holder_refusal, process_start_epoch

DENY_TEXT = (
    "code-fork {ids} from this session still runs on {plan}. Send it the ruling or feedback with "
    "SendMessage to that agent id; do not start a second run. To replace it, SendMessage it `stop` and "
    "wait for its stop, run python3 ~/.claude/scripts/code/fork_children.py <its id> (it names live "
    "agents and stops its /code review loop), TaskStop each agent it names (for a dispatch with no agent "
    "id yet, rerun it once it names one), then TaskStop the code-fork, then start the run."
)


def running_forks(event, plan, checkout):
    """This session's live code-forks on `plan`, or on named plans in `checkout` for a pathless resume."""
    process_start = process_start_epoch(event.get("session_id"))
    if process_start is None:
        return []
    session_transcript = event["transcript_path"]

    @functools.cache
    def checkout_for_plan(path):
        plan_file = pathlib.Path(path)
        owner = repo_root_for_plan(plan_file)
        if owner is not None:
            return owner
        folder = pathlib.Path(script_utils.nearest_existing_folder(plan_file.parent))
        return repo_root_for_plan(folder / plan_file.name)

    running = []
    for agent_id, fork_plan in code_forks(session_transcript):
        if plan is not None and fork_plan != plan:
            continue
        fork_transcript = script_utils.subagent_transcript_path(session_transcript, agent_id)
        if not fork_is_running(fork_transcript, process_start):
            continue
        if plan is None and checkout_for_plan(fork_plan) != checkout:
            continue
        running.append(agent_id)
    return running


def second_launch_reason(event):
    """Return the checkout-holder or overlapping code-fork block for this Skill call, or None if neither applies."""
    if os.environ.get("CLAUDE_SKIP_HOOKS"):
        return None
    if event.get("tool_name") != "Skill" or event.get("agent_id"):
        return None
    tool_input = event.get("tool_input") or {}
    if not is_code_skill(tool_input.get("skill")):
        return None
    cwd = event.get("cwd")
    launch = parse_launch_args(tool_input.get("args"), cwd)
    plan = launch.plan
    repo = repo_root_for_plan(plan) if plan and os.path.isfile(plan) else None
    if repo is None and cwd:
        repo = script_utils.repo_root(cwd)
    if repo is not None:
        holder_reason = checkout_holder_refusal(repo, event.get("session_id"), "code_launch_gate")
        if holder_reason:
            return holder_reason
    checkout = None
    if plan is None:
        if not launch.resume or launch.explicit_checkout or repo is None:
            return None
        checkout = repo.resolve()
    ids = running_forks(event, plan, checkout)
    if not ids:
        return None
    return DENY_TEXT.format(ids=", ".join(ids), plan=plan or checkout)


def main():
    try:
        event = json.loads(sys.stdin.read())
        reason = second_launch_reason(event)
        if reason:
            gate_refusal.emit_decision("deny", reason)
    except Exception as error:  # fail-open: a gate bug never blocks a start
        sys.stderr.write(f"code_launch_gate: {type(error).__name__}: {error}\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
