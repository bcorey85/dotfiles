#!/usr/bin/env python3
"""PreToolUse hook on Write: the code-fork agent writes only files inside a run folder.

code-fork runs the /code and /fix steps. A coder makes every repo edit; the fork writes only its own
handoff, findings, run notes and stop files in the run folder, `git rev-parse --git-path code-phase`: a
`code-phase` directory whose parent is a git directory (it holds a HEAD file). A shell heredoc cannot carry that
text, because the safety gate reads a heredoc's body as command text. Any other agent, and the main session, passes
this check immediately.

Its stop.md Write is denied when the run is a /code resume whose source changed with no review loop started
(code/resume_review_gate.py). A changed tree is denied once; an unreadable resume record or an unfingerprintable tree
is denied on every try until the review loop starts.

The fork also cannot write review-stop.md of the run folder while the fix state holds
`asks_launch_pending`: the fix run that asks-done printed has not launched yet.

Fail-closed: a crash in the gate's own imports exits 2 and names the gate, for every Write. Any crash while judging a
code-fork call exits 2 too. hook_input loads only for a code-fork call: its imports triple the hook's time, and every
Write in every session runs this hook.
"""
import json
import os
import pathlib
import sys

LIB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")
sys.path.insert(0, LIB_DIR)
import import_guard

GATE_NAME = "fork-write-scope"
import_guard.guard(GATE_NAME, __name__, tool="Write")
from agent_names import FORK_AGENT_TYPE

RUN_FOLDER_NAME = "code-phase"
DENY_TEXT = (f"[{GATE_NAME}] code-fork writes only files in its run folder, the path `git rev-parse "
             "--path-format=absolute --git-path code-phase` prints. {file_path} is outside it. Send any other edit "
             "to a coder.")
UNREADABLE_RESUME_TEXT = (f"[{GATE_NAME}] the resume record {{resume_file}} cannot be checked ({{error}}), so stop.md "
                          "cannot be written. Run step 5 (review_driver.py ... --base <phase base>, the sha "
                          "phase_start.py printed) on the resume diff; stop.md can be written once that review "
                          "loop has started - denied.")


def git_dir_folder(file_path, folder_name):
    """The ancestor folder of file_path named `folder_name` whose parent holds a git HEAD file (so the parent is a git
    dir), or None."""
    resolved = pathlib.Path(file_path).expanduser().resolve()
    for ancestor in resolved.parents:
        if ancestor.name != folder_name:
            continue
        if (ancestor.parent / "HEAD").is_file():
            return ancestor
    return None


def in_run_folder(file_path):
    """True when file_path sits under a `code-phase` directory whose parent holds a git HEAD file."""
    return git_dir_folder(file_path, RUN_FOLDER_NAME) is not None


def resume_review_reason(file_path):
    """The deny text when file_path is stop.md of the run folder and a /code resume changed source with no review loop
    started, else None. Fail-open with no resume record (the run is not a resume). An unreadable record or a tree that
    cannot be fingerprinted is fail-closed here: the text names the review to run. Any other crash propagates to main,
    which fails closed and names the gate."""
    import stop_file_names
    resolved = pathlib.Path(file_path).expanduser().resolve()
    if resolved.name != stop_file_names.STOP_FILE or resolved.parent.name != RUN_FOLDER_NAME:
        return None
    sys.path.insert(0, os.path.join(os.path.dirname(LIB_DIR), "code"))
    import resume_review_gate
    import script_utils
    try:
        return resume_review_gate.resume_deny_reason(resolved)
    except (resume_review_gate.ResumeRecordError, script_utils.GitCallError) as error:
        # Fail-closed: the Write is denied, and the text names the review that keeps the check.
        resume_file = resolved.parent / resume_review_gate.RESUME_FILE
        return UNREADABLE_RESUME_TEXT.format(resume_file=resume_file, error=error)


def write_deny_reason(payload, hook_input):
    """The deny text for a code-fork Write outside a run folder, or for stop.md of a /code resume
    whose source changed with no review loop started, else None."""
    tool_input = hook_input.tool_input_of(payload) or {}
    file_path = hook_input.edited_file_path(tool_input)
    if file_path and in_run_folder(file_path):
        return resume_review_reason(file_path)
    return DENY_TEXT.format(file_path=file_path or "The Write names no file and")


def main():
    if os.environ.get("CLAUDE_SKIP_HOOKS"):
        return 0
    stdin_text = sys.stdin.buffer.read().decode("utf-8", "replace")
    payload = json.loads(stdin_text)
    if not isinstance(payload, dict):
        return 0
    if payload.get("agent_type") != FORK_AGENT_TYPE:
        return 0

    try:
        import hook_input
        reason = write_deny_reason(payload, hook_input)
        if reason:
            hook_input.emit_decision("deny", reason)
    except Exception as error:
        # Fail-closed: any crash on the code-fork path blocks the Write and names the gate.
        sys.stderr.write(import_guard.crash_line(GATE_NAME, error, before_read=False))
        return 2
    return 0


if __name__ == "__main__":
    # The gate's imports and the code-fork path fail closed (exit 2); an unreadable stdin fails open (exit 0 with a
    # stderr line).
    try:
        exit_code = main()
    except Exception as crash:
        sys.stderr.write(f"{GATE_NAME}: could not read the hook input ({crash})\n")
        exit_code = 0
    sys.exit(exit_code)
