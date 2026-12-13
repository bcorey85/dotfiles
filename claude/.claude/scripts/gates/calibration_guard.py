#!/usr/bin/env python3
"""SessionStart hook: report an unrestored calibration or mutation seed.

mutation-tester (through tools/mutation_lock.py) writes the one lock,
owned by lib/calibration_lock.py; this guard reads it at SessionStart;
the lock's path, legacy fallback and fields are documented there. The lock is deleted only after the restore
is verified, so a lock that survives into a new session means the restore never happened, unless the run is
still going: the lock also records worktree (absolute path) and owner_pid. A lock younger than the run timeout
whose owner process still exists (or that names no owner) only gets a note with no restore instruction.
Otherwise this hook prints the absolute paths needed to fix it. A lock with no parseable ts is stale. No lock:
no seed output. Exits 0, except with `--live`, which prints nothing and exits 0 only when the lock is live (no lock
or a stale one: 1).
`--session-pid <pid>`, with or without `--live`, also calls a lock stale when its `writer` is "calibrate" and its
owner_pid is that pid: the caller's session wrote it and, being single-threaded, is no longer inside that /calibrate
step.
Second job, outside `--live`: before the lock is read it prints deny_rule_check.print_report(), the deny rules the
tracked settings hold and the live settings file lacks. Fails open: a failed import of it leaves the seed guard running.
"""

import os
import sys
import time

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import calibration_lock

GRAMMAR_WARNING = (
    "bash grammar missing: run install/tree-sitter-bash — git-discipline-gate rules are off until it is installed."
)


def print_deny_rule_report():
    """Print the deny rule report. Fails open: the seed guard must run even when the deny rule check cannot load."""
    try:
        from deny_rule_check import print_report
    except Exception as import_error:
        print(f"calibration_guard: deny_rule_check did not load ({type(import_error).__name__})", file=sys.stderr)
        return
    print_report()


def print_grammar_warning():
    """Warn once at SessionStart when no bash grammar is installed.

    Fails open: a failed import or parse prints one stderr line and no warning.
    """
    try:
        import bash_ast
    except Exception as import_error:
        print(f"calibration_guard: bash_ast did not load ({type(import_error).__name__})", file=sys.stderr)
        return
    try:
        grammar_missing = bash_ast.parse_bash("true") is None
    except Exception as parse_error:
        print(f"calibration_guard: bash_ast parse failed ({type(parse_error).__name__})", file=sys.stderr)
        return
    if grammar_missing:
        print(GRAMMAR_WARNING)


def session_pid_argument(arguments):
    """The pid after `--session-pid` in the command line, or "" when the caller gave none."""
    if "--session-pid" not in arguments:
        return ""
    position = arguments.index("--session-pid") + 1
    if position >= len(arguments):
        return ""
    return arguments[position]


def main():
    live_only = sys.argv[1:2] == ["--live"]
    session_pid = session_pid_argument(sys.argv[1:])
    if not live_only:
        print_deny_rule_report()
        print_grammar_warning()
    lock = calibration_lock.find_lock()
    if lock is None:
        return 1 if live_only else 0
    text = calibration_lock.read_lock_text(lock)
    view = calibration_lock.read_lock_view(text)

    is_live = calibration_lock.lock_is_live(view.stamp, view.owner_pid, time.time(), view.writer, session_pid)
    if live_only:
        return 0 if is_live else 1

    if is_live:
        notice = calibration_lock.live_notice(view.kind, view.file, view.worktree, view.owner_pid)
        sys.stdout.buffer.write(notice.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
        return 0

    message = calibration_lock.unrestored_message(view, lock)
    sys.stdout.buffer.write(message.encode("utf-8", "replace"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
