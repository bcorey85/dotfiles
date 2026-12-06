"""Hand-back gate for coder subagents. Run set and clear from inside the repo.

  coder_gate.py set [--env NAME=value]... <command>...
                                  store the check commands the gate runs, each one shell command from the repo root,
                                  and the variables each one runs with. The gate covers any coder.
  coder_gate.py summary           print each coder's last gate result
  coder_gate.py clear             print each coder's last gate result, then delete the gate
  coder_gate.py finish            run from the repo root right after the coder returns. No gate: prints "none set".
                                  A coder handed back through the hook: acts as `clear`. No coder did (it ended its
                                  turn without calling SubagentHandback, so the hook never ran): runs the stored
                                  commands now, stores the run under "finish", and on a pass, timeout, setup fault or
                                  command error prints the summary and deletes the gate. On a real failure it keeps
                                  the gate, prints the failing tests and output tails, and exits 1 with a last line
                                  that tells the caller to send that output to the coder and run `finish` again.
                                  After MAX_DENIES failing runs of the same gate it prints the failures, deletes the
                                  gate and exits 0, so the review handoff lists the failure under `flagged`.
  coder_gate.py hook              PreToolUse hook on SubagentHandback. With CLAUDE_CODE_SESSION_ID set, `set` also
                                  writes a pointer to its gate file; when the event's session_id has a pointer, the
                                  hook reads that gate and runs it in the repo root it was set in (the file is gone:
                                  allow, run nothing); with no pointer it reads the gate of the event's cwd. `clear`
                                  removes the pointer. One pointer per session, the last `set` wins: a stale pointer (a
                                  run that died before `clear`, or a second concurrent run in the same session) gates
                                  every later coder hand-back of that session with that gate until `clear` or
                                  MAX_GATE_AGE_SECONDS.
                                  A /code fork (agent type code-fork) is not a coder: the hook denies its hand-back
                                  while its transcript shows a coder dispatch with no review and no stop.md write
                                  after it, or a /fix fork with no launch, no packet or an unmarked all-refused
                                  hand-back (fork_review.py), or a close pass its coders ticked with no /close-branch
                                  call or a counted criteria box open (fork_close_pass.py), and reads no gate file.
  coder_gate.py bash-hook         PreToolUse hook on Bash: refuses a coder's whole-package check

A command may hold {files}, or {files:.ts,.tsx} to keep only those suffixes, and {tests} or {tests:.ts,.tsx} to keep
only test-named files; {jest-tests} also keeps the script files under __tests__/, which jest runs. At every hand-back
the gate fills it with the files the coder changed: tracked changes against HEAD plus untracked files, relative to the
directory of a leading `cd <dir> &&` or of a package manager's folder flag (`pnpm -C`, `npm --prefix`,
`yarn --cwd`), else the repo root. A command whose list is empty is skipped, never passed or
failed.

set and bash-hook refuse a command that runs a whole test suite, lints a whole package or runs a build, also when
a make target or a docker exec or run call runs it (make is read from the Makefile text; a NAME=value argument, a
missing Makefile or a missing target lets the call through, and make -n, -q, -t or -h runs no recipe line except one
marked `+` or one that names `$(MAKE)`, which is not judged). The gate runs at every hand-back and a coder runs its
checks after every edit, and the review loop runs the full check command once, at its end.

The hook runs the stored commands when a coder calls SubagentHandback. If any command fails, it refuses the call
and returns the output tail of each failed command to the coder, at most 3 times per coder. A command that hits the
timeout (1200 s) gave no test result: it is stored as timed_out, apart from failed, and never denies the call. A run
with no failures and a timed-out command has the result "timeout". On a pass, a timeout or the cap, it appends the
gate result to the hand-back message, so the caller reads the report as final. The stamp names each timed-out command
with the last 600 characters of its output, and says that the gate got no result from it: the command is too broad,
or a test hangs. The whole run has a time budget (GATE_BUDGET_SECONDS) under the hook's own timeout, so a slow run
still ends with a verdict: a command gets at most the budget left, and one that cannot start in what is left is stored
as not-started, apart from failed, and never denies the call (a run with no failure, command error or setup fault then
has the result "timeout"). A failure that shows the environment cannot run the check (exit 126 or 127, a runner that
cannot start the program, no package manifest where it ran, a run that found no test to run, an exit 0 from a test
command or from a command that names `manage.py test`, with `Ran 0 tests` or no tests ran output, a
package-manager or engine version mismatch, a missing module
from outside the repo with no failed test, or, under pytest, a Django settings error with no failed test unless the
coder changed a settings module or an app config, or a test-database collision that repeats on its one retry 30 s
later, or that the budget leaves no time to retry) is a setup fault: it never denies the call or counts toward the
cap, a run with only setup faults has the result "setup-fault", and the stamp names each one with its output tail.
Two exit-0 runs still deny: one whose runner summary counts failures, and a filtered run that matched no test. A
denial lists the failing tests above the output tail. With no gate, a gate older than 6 hours, or another agent type,
the hand-back goes through untouched. Parallel coders take turns.
A failure whose output names a path that does not exist where the command ran (pytest's `file or directory not
found`, python's `can't open file`, a shell or `cd` error) is a command error: the command is wrong, not the code. It
never denies the call or counts toward the cap, a run whose only failures are command errors has the result
"command-error", and the stamp names each one with its missing-path line."""
import fcntl
import json
import os
import pathlib
import re
import shlex
import sys
import time

# collections.namedtuple, not typing.NamedTuple: this hook runs on every Bash call, and typing adds to its start-up.
from collections import namedtuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / folder) for folder in ("lib", "telemetry")]
import import_guard

# Fail-closed on a broken import (exit 2, the call does not run). After the imports the hook verbs run inside
# hook_input.run_gate, which blocks on a judging crash; the `set`, `summary` and `clear` CLI verbs keep their traceback.
guarded_tool = "SubagentHandback" if sys.argv[1:2] == ["hook"] else "Bash"
release_import_guard = import_guard.guard("coder-gate", __name__, tool=guarded_tool)
import check_output
import check_scope
import collision_retry
import fork_close_pass
import fork_review
import gate_env
import hook_input
import memory_cap_scope
import script_utils
import shell_command
import shell_command_words
import test_run_output
from agent_names import FORK_AGENT_TYPE
from ansi_text import strip_ansi
from check_output import (
    failing_test_lines,
    failing_test_quote,
    is_django_settings_fault,
    is_setup_fault,
    missing_path,
    tail_with_failing_tests,
)
from check_scope import names_django_test_run, scanned_command
from script_utils import changed_files
from source_paths import is_runnable_test_file

USAGE = "usage: coder_gate.py set [--env NAME=value]... <command>... | summary | clear | finish | hook | bash-hook"
MAX_DENIES = 3
# The /code skill clears the gate after its coder hands back, and again at its start, which drops a gate a crashed
# run left behind. The age is the backstop: it stops such a gate from outliving a working day.
MAX_GATE_AGE_SECONDS = 6 * 3600
COMMAND_TIMEOUT_SECONDS = 1200
# The timeout of the SubagentHandback hook that runs the gate (settings.json). Claude Code kills the hook at it and the
# hand-back then passes with no verdict.
HOOK_TIMEOUT_SECONDS = 3600
# The whole gate run's budget, counted from the hook's entry: the hook timeout less 10 minutes for the git calls, the
# output sort and the state write, so the hook finishes on its own. The age check runs before the lock and the
# lock wait comes off the budget.
GATE_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - 600
MIN_COMMAND_SECONDS = collision_retry.MIN_COMMAND_SECONDS
TAIL_CHARS = 6000
TIMEOUT_TAIL_CHARS = 600
GATE_LOG = pathlib.Path.home() / ".claude/coder-gate.jsonl"
# The gate's state file, kept in the repo's git dir.
CODER_GATE_FILE = "coder-gate.json"
# The folder under the home's .claude that holds one pointer file per session: the gate file its `set` wrote.
SESSION_POINTER_DIR = ".claude/coder-gate-sessions"
STALE_PROSE_SCRIPT = "stale_prose.py"
# The outcome of a stale-prose command that found a hit, and the scoped result of a run that passed.
HIT_OUTCOME = "exit 1"
SCOPED_PASSED = "passed"

WHOLE_PACKAGE_REASON = ("This command runs a whole test suite, lints a whole package or runs a build. Run the "
                        "typecheck, and lint and tests for only the files you changed. The review loop runs the full "
                        "check once, at its end.")
FILES_PLACEHOLDER = re.compile(r"\{(files|tests|jest-tests)(?::([^{}]*))?\}")
# What a command did at the gate. A coder's stored "commands" map holds {command: {"outcome": ..., "detail": ...}} for
# each command that did not pass: the detail is the output tail of a timeout or setup fault, the missing-path line of a
# command error, else "".
FAILED = "failed"
TIMED_OUT = "timed-out"
SETUP_FAULT = "setup-fault"
COMMAND_ERROR = "command-error"
SKIPPED = "skipped"
# The gate's time budget ran out before the command could start: it gave no test result, as a timeout gives none.
NOT_STARTED = "not-started"
NOT_STARTED_DETAIL = "the gate's time budget was used up before this command could start"
# The leads of a scoped result that gave no test result: a command timed out, or the budget ran out before it started.
SCOPED_NOT_RUN_TIMEOUT = "not run (timeout)"
SCOPED_NOT_RUN_BUDGET = "not run (time budget used up)"
# The outcome of a whole gate run, in the result vocabulary the coder stores.
RESULT_FAILED = "failed"
RESULT_COMMAND_ERROR = "command-error"
RESULT_SETUP_FAULT = "setup-fault"
RESULT_TIMEOUT = "timeout"
RESULT_PASS = "pass"
# The command outcomes that clear prints after a coder's result, each with its label, in print order.
CLEAR_COMMAND_OUTCOMES = ((FAILED, "failed"), (TIMED_OUT, "timed out (no test result)"),
                          (SETUP_FAULT, "setup fault (no test result)"),
                          (COMMAND_ERROR, "command error (missing path)"),
                          (NOT_STARTED, "not started (time budget used up)"), (SKIPPED, "skipped"))
# The stamp section of each kind of command that gave no test result: (outcome, heading, closing advice, line format
# of one command). The heading fills {budget_seconds}; a line fills {command}, {detail} and, for a timeout,
# {timeout_seconds}, the timeout that command got, and, for a setup fault, {tool_note}, the missing program, the
# test-database collision and its fix, or "".
NO_RESULT_STAMP_SECTIONS = (
    (TIMED_OUT,
     "\nHAND-BACK GATE TIMEOUT: these commands timed out with no test result:",
     "\nThe gate got no result from these commands; they are not among the failures. The command is too broad for the "
     "gate, or a test hangs. Read the output tail for a failure printed before the hang.",
     "\n  `{command}`, timed out after {timeout_seconds} s, output tail:\n{detail}"),
    (SETUP_FAULT,
     "\nHAND-BACK GATE SETUP FAULT: these commands could not run the checks in this environment:",
     "\nThe gate got no test result from these commands; they are not among the failures. The command misses the "
     "repo's test runner or virtualenv, or a dependency is not installed, or no package manifest is where it ran, or "
     "it ran no test, or the package-manager or engine version does not match. Run the repo's own test command for "
     "these files.",
     "\n  `{command}`{tool_note}, output tail:\n{detail}"),
    (COMMAND_ERROR,
     "\nHAND-BACK GATE COMMAND ERROR: these commands name a path that does not exist where they ran:",
     "\nThe gate got no test result from these commands; they are not among the failures and spent no denial. The gate "
     "command is wrong, not the code. Run the repo's own test command for these files.",
     "\n  `{command}`: {detail}"),
    (NOT_STARTED,
     "\nHAND-BACK GATE TIME BUDGET: the gate ran out of its {budget_seconds} s budget, so these commands were not "
     "started:",
     "\nThe gate got no test result from these commands; they are not among the failures. The commands before them "
     "were too slow. Run the repo's own test command for these files.",
     "\n  `{command}`"),
)


def gate_path(cwd):
    return script_utils.git_path(cwd, CODER_GATE_FILE)


def session_pointer_dir():
    # Read at call time: the tests patch HOME.
    return pathlib.Path.home() / SESSION_POINTER_DIR


def session_pointer_path(session_id):
    return script_utils.session_state_path(session_pointer_dir(), session_id)


def write_session_pointer(session_id, gate_file):
    # Names the gate file a `set` wrote, so the hand-back hook finds it from any cwd. No session id, no
    # pointer: the hook then uses the cwd's gate.
    pointer = {"gateFile": str(pathlib.Path(gate_file).resolve())}
    script_utils.write_session_state(session_pointer_dir(), session_id, pointer)


def read_session_pointer(session_id):
    # The pointer dict of the session, or None when there is no session id or no pointer.
    # Fail-open: a pointer that cannot be read is reported on stderr and the cwd's gate is used, as with no pointer.
    pointer = script_utils.read_session_state(
        session_pointer_dir(), session_id, "coder-gate: unreadable session pointer")
    if pointer is None:
        return None

    if not isinstance(pointer.get("gateFile"), str):
        print(f"coder-gate: session pointer {session_pointer_path(session_id)} has no gateFile", file=sys.stderr)
        return None
    return pointer


def remove_session_pointer(session_id, gate_file):
    # Removes the session's pointer when it names this gate file.
    pointer = read_session_pointer(session_id)
    if pointer is None:
        return

    if pathlib.Path(pointer["gateFile"]) != pathlib.Path(gate_file).resolve():
        return
    session_pointer_path(session_id).unlink(missing_ok=True)


def hook_gate_file(event):
    # The gate file the hand-back hook reads: the one the session's last `set` named. When that file is gone the
    # gate was cleared, so the hook allows (None) and never reads the cwd's gate. Only with no usable pointer does
    # it use the gate of the event's cwd.
    pointer = read_session_pointer(event.get("session_id"))
    if pointer is None:
        return gate_path(event.get("cwd") or ".")

    gate_file = pathlib.Path(pointer["gateFile"])
    if not gate_file.exists():
        return None
    return gate_file


def whole_recipe_lines(scan):
    # One line for each make recipe command that runs a whole suite: the make call, the recipe command and its target.
    return [f"`{make_call}` runs `{recipe_command}` in target `{target}`."
            for make_call, target, recipe_command in dict.fromkeys(scan.whole_recipes)]


def whole_package_reason(command, cwd):
    # The refusal text for a command that runs a whole suite, else None.
    scan = scanned_command(command, cwd)
    if not scan.runs_whole():
        return None

    recipe_lines = whole_recipe_lines(scan)
    if not recipe_lines:
        return WHOLE_PACKAGE_REASON
    return "\n".join([WHOLE_PACKAGE_REASON, *recipe_lines,
                      "Run the targeted command from the recipe directly on the changed files."])


def set_gate(commands, gate_assignments=()):
    gate_file = gate_path(".")
    if gate_file is None:
        sys.exit("coder-gate: not inside a git repo")
    if not commands:
        sys.exit("coder-gate: set needs at least one command")

    # The gate runs each command from the repo root, so the commands are judged from there.
    repo_root = script_utils.git_output(".", "rev-parse", "--show-toplevel")
    if repo_root is None:
        sys.exit("coder-gate: set must run inside a git work tree")
    refused_lines = []
    for command in commands:
        scan = scanned_command(command, repo_root)
        if not scan.runs_whole():
            continue

        refused_lines.append(f"  {command}")
        refused_lines.extend(f"    {recipe_line}" for recipe_line in whole_recipe_lines(scan))
    if refused_lines:
        sys.exit("coder-gate: refused. These commands run a whole test suite, lint a whole package or run a build:\n"
                 + "\n".join(refused_lines) + "\nName the test files, test names or lint paths that the phase "
                 "changes, or use {files} or {tests}. The review loop runs the full check command once, at its end.")

    try:
        environment = script_utils.environment_from_assignments(gate_assignments)
    except ValueError as error:
        sys.exit(f"coder-gate: --env {error}")
    gate = {"repoRoot": repo_root, "commands": commands, "env": environment, "setAt": time.time(), "coders": {}}
    script_utils.write_text_atomically(gate_file, json.dumps(gate, indent=1))
    write_session_pointer(os.environ.get("CLAUDE_CODE_SESSION_ID"), gate_file)
    print(f"coder gate set: {len(commands)} command(s)")


def joined_commands(coder, outcome):
    # The coder's commands with this outcome as one comma-separated text, "none" when it has none. A coder stored
    # before the commands map existed has no commands.
    details = script_utils.details_with_outcome(coder.get("commands", {}), outcome)
    return ", ".join(details) or "none"


def print_gate_summary():
    # Prints each coder's last result and returns True, or prints "none set" and returns False.
    gate_file = gate_path(".")
    if gate_file is None or not gate_file.exists():
        print("coder gate: none set")
        return False

    gate = json.loads(gate_file.read_text())
    for coder in gate["coders"].values():
        command_lists = ", ".join(f"{label}: {joined_commands(coder, outcome)}"
                                  for outcome, label in CLEAR_COMMAND_OUTCOMES)
        print(f"coder gate: {coder['result']} after {coder['runs']} run(s), {command_lists}")
    if not gate["coders"]:
        print("coder gate: never ran, no coder handed back through it")
    return True


def clear_gate():
    if not print_gate_summary():
        return

    gate_file = gate_path(".")
    gate_file.unlink()
    gate_file.with_suffix(".lock").unlink(missing_ok=True)
    remove_session_pointer(os.environ.get("CLAUDE_CODE_SESSION_ID"), gate_file)


FINISH_KEY = "finish"


def _finish_under_lock(gate_file, checked_gate):
    # The report of the run, or None when the gate was cleared or set again during the lock wait.
    lock_path = gate_file.with_suffix(".lock")
    with lock_path.open("w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            gate = json.loads(gate_file.read_text())
        except FileNotFoundError:
            return None
        if gate["setAt"] != checked_gate["setAt"]:
            return None

        started = time.time()
        failures, skipped, timed_out, not_started, _summaries = run_commands(gate, GATE_BUDGET_SECONDS)
        seconds = round(time.time() - started)
        sorted_failures = sort_failures(failures, gate["repoRoot"])
        real_failures, setup_faults, command_errors = sorted_failures
        earlier = gate.get(FINISH_KEY, {})
        finish = {"runs": earlier.get("runs", 0) + 1, "denies": earlier.get("denies", 0), "result": "none",
                  "commands": command_outcomes(sorted_failures, timed_out, skipped, not_started)}
        outcome = gate_outcome(real_failures, command_errors, setup_faults, timed_out, not_started)
        _apply_outcome(finish, outcome)
        gate[FINISH_KEY] = finish
        script_utils.write_text_atomically(gate_file, json.dumps(gate, indent=1))
        counts = GateCounts(len(real_failures), len(timed_out), len(setup_faults), len(not_started))
        return GateRunReport(gate, finish, seconds, counts, real_failures)


def finish_gate():
    # Exit 1 only when the coder never handed back through the hook and the stored commands fail now.
    gate_file = gate_path(".")
    if gate_file is None or not gate_file.exists():
        print("coder gate: none set")
        return

    try:
        checked_gate = json.loads(gate_file.read_text())
    except FileNotFoundError:
        print("coder gate: none set")
        return

    if checked_gate["coders"]:
        clear_gate()
        return

    report = _finish_under_lock(gate_file, checked_gate)
    if report is None:
        print("coder gate: none set")
        return

    finish = report.coder
    log_gate_run(report.gate, finish, report.seconds, report.counts)
    command_lists = ", ".join(f"{label}: {joined_commands(finish, outcome)}"
                              for outcome, label in CLEAR_COMMAND_OUTCOMES)
    print(f"coder gate: no coder handed back through the hook; ran the stored commands: {finish['result']} after "
          f"{finish['runs']} run(s), {command_lists}")
    if finish["result"] == "deny":
        print(failure_text(report.failures))
        print("The coder ended without handing back through the gate, and these checks fail. SendMessage this output "
              "to the coder's agent id, wait for it to return, then run `coder_gate.py finish` again.")
        sys.exit(1)

    if finish["result"] == "cap":
        print(failure_text(report.failures))
        print(f"coder gate: still failing after {MAX_DENIES} sends to the coder; the review handoff lists it under "
              "`flagged`.")
    gate_file.unlink()
    gate_file.with_suffix(".lock").unlink(missing_ok=True)
    remove_session_pointer(os.environ.get("CLAUDE_CODE_SESSION_ID"), gate_file)


def command_directory(command, repo_root):
    # A leading `cd <dir> &&` or `cd <dir> ;`, or a package manager's folder flag (`pnpm -C <dir>`,
    # `npm --prefix <dir>`, `yarn --cwd <dir>`), sets the directory that {files} or {tests} is relative to.
    try:
        words = shlex.split(command)
    except ValueError:
        return repo_root
    if len(words) >= 3 and words[0] == "cd" and words[2] in ("&&", ";"):
        return str((pathlib.Path(repo_root) / words[1]).resolve())

    flag_folder, _ = check_scope.package_command_folder(shell_command.without_assignments(words))
    if flag_folder:
        return str((pathlib.Path(repo_root) / flag_folder).resolve())
    return repo_root


def fill_files(command, repo_root):
    # Returns the command with each {files}, {tests} or {jest-tests} filled, or None when a placeholder keeps no file.
    if not FILES_PLACEHOLDER.search(command):
        return command

    directory = command_directory(command, repo_root)
    changed_file_list = changed_files(directory)

    filled_command = command
    for match in FILES_PLACEHOLDER.finditer(command):
        keeps_only_tests = match.group(1) != "files"
        counts_jest_tests_folder = match.group(1) == "jest-tests"
        suffixes = tuple(suffix for suffix in (match.group(2) or "").split(",") if suffix)
        kept_files = [name for name in changed_file_list
                      if (not suffixes or name.endswith(suffixes))
                      and (not keeps_only_tests or is_runnable_test_file(name, counts_jest_tests_folder))]
        if not kept_files:
            return None
        quoted_files = " ".join(shlex.quote(name) for name in kept_files)
        filled_command = filled_command.replace(match.group(0), quoted_files, 1)
    return filled_command


# summaries: (command, the runner's own summary lines) of each command that ran to its end (not skipped, not timed out).
CommandRun = namedtuple("CommandRun", ["failures", "skipped", "timed_out", "not_started", "summaries"])


def _timeout_within_budget(budget_seconds, started):
    # The timeout for the next command, or None when too little budget is left for it to start.
    if budget_seconds is None:
        return COMMAND_TIMEOUT_SECONDS

    seconds_left = budget_seconds - (time.monotonic() - started)
    if seconds_left < MIN_COMMAND_SECONDS:
        return None
    return min(COMMAND_TIMEOUT_SECONDS, seconds_left)


GateFailure = namedtuple("GateFailure", ["command", "outcome", "output"])


def _failure_of(command, code, output, verdict):
    # The failure that a finished command's verdict makes, else None.
    if verdict == check_output.FAILED:
        return GateFailure(command, f"exit {code}", output)
    if verdict == check_output.FAILED_EXIT_ZERO:
        return GateFailure(command, "exit 0", output + check_output.SUMMARY_FAILURE_NOTE)
    if verdict == check_output.NO_TESTS_RAN:
        return GateFailure(command, "exit 0", output + check_output.NO_TEST_MATCHED_NOTE)
    if names_django_test_run(command) and check_output.NO_TESTS_RAN_OUTPUT.search(strip_ansi(output)):
        return GateFailure(command, "exit 0", output)
    return None


def _run_retrying_collision(command, repo_root, environment, command_timeout, budget_seconds, started):
    # (exit code, output, the timeout the last run used) of the command. A run that collided on a shared test
    # database waits and runs once more, in what the budget has left; when no time is left, or the retry collides
    # too, the collided output stands and sort_failures reads it as a setup fault.
    # Inside the shared capped slice where the machine has one; run_process takes a list as an argv, a string as shell.
    popen_command, _ = memory_cap_scope.shell_popen_args(command)
    code, stdout, stderr = script_utils.run_process(popen_command, repo_root, env=environment, timeout=command_timeout)
    output = stdout + stderr
    seconds_left = float("inf")
    if budget_seconds is not None:
        seconds_left = budget_seconds - (time.monotonic() - started)
    retry_seconds = collision_retry.collision_retry_seconds(code, output, seconds_left)
    if retry_seconds is None:
        return code, output, command_timeout

    collision_retry.wait_out_collision()
    retry_timeout = min(COMMAND_TIMEOUT_SECONDS, retry_seconds)
    # A fresh argv: each capped run names a scope unit of its own, and the first run's unit stays loaded when it failed.
    retry_command, _ = memory_cap_scope.shell_popen_args(command)
    code, stdout, stderr = script_utils.run_process(retry_command, repo_root, env=environment, timeout=retry_timeout)
    return code, stdout + stderr, retry_timeout


def run_commands(gate, budget_seconds=None, collect_summaries=False):
    # Only a caller that reads `summaries` sets collect_summaries: finding the summary lines costs a pass over each
    # command's output. A command that hit the timeout gave no test result, so timed_out holds (command, output so
    # far, the timeout it got), never failures. With a budget, each command gets at most the budget left, and a
    # command that cannot start with MIN_COMMAND_SECONDS left is in not_started: no command runs past the budget.
    run = CommandRun([], [], [], [], [])
    environment = gate_env.check_env(gate["repoRoot"], {**os.environ, **gate.get("env", {})})
    started = time.monotonic()
    for command in gate["commands"]:
        filled_command = fill_files(command, gate["repoRoot"])
        if filled_command is None:
            run.skipped.append(command)
            continue

        command_timeout = _timeout_within_budget(budget_seconds, started)
        if command_timeout is None:
            run.not_started.append(command)
            continue

        code, output, used_timeout = _run_retrying_collision(filled_command, gate["repoRoot"], environment,
                                                             command_timeout, budget_seconds, started)
        verdict = check_output.check_verdict(command, code, output)
        if verdict == check_output.NOT_RUN:
            run.timed_out.append((command, output, used_timeout))
            continue

        if collect_summaries:
            summary_lines = test_run_output.runner_summaries(output, limit=None)
            run.summaries.append((command, summary_lines))
        failure = _failure_of(command, code, output, verdict)
        if failure is not None:
            run.failures.append(failure)
    return run


def missing_path_line(command, output, repo_root):
    # The output line that names a path missing from the work tree where the command ran, else None.
    missing = missing_path(output.splitlines())
    if missing is None:
        return None

    line, path = missing
    directory = pathlib.Path(command_directory(command, repo_root))
    if (directory / path).exists():
        return None
    return line


SortedFailures = namedtuple("SortedFailures", ["real_failures", "setup_faults", "command_errors"])


SetupFault = namedtuple("SetupFault", ["command", "code", "output"])


def setup_fault_note(fault):
    # " (<tool> not found on PATH)" when the setup fault is an exit 127 that names a missing program, else "".
    # A test-database collision names the collision and the fix instead.
    if check_output.is_test_db_collision(fault.output):
        return f" ({check_output.TEST_DB_COLLISION_FAULT})"

    text = check_output.missing_tool_text(fault.code, fault.output)
    if text is None:
        return ""
    return f" ({text})"


def sort_failures(failures, repo_root):
    # A command error names a path that does not exist: the command is wrong, not the code.
    real_failures = []
    setup_faults = []
    command_errors = []
    changed_file_list = changed_files(repo_root) if failures else []
    for command, outcome, output in failures:
        code = int(outcome.removeprefix("exit "))
        error_line = missing_path_line(command, output, repo_root)
        if error_line:
            command_errors.append((command, error_line))
        elif (check_output.is_test_db_collision(output) or is_setup_fault(code, output, repo_root)
              or is_django_settings_fault(command, output, changed_file_list)):
            setup_faults.append(SetupFault(command, code, output))
        else:
            real_failures.append((command, outcome, output))
    return SortedFailures(real_failures, setup_faults, command_errors)


def gate_outcome(real_failures, command_errors, setup_faults, timed_out, not_started=()):
    # The one outcome of a gate run, worst first. A command error ranks above a setup fault: the command names a path
    # that does not exist, so the command is wrong whatever the environment is, and the fix is to correct the command.
    # A command that fails and also shows a setup fault was already sorted as a command error by sort_failures.
    if real_failures:
        return RESULT_FAILED
    if command_errors:
        return RESULT_COMMAND_ERROR
    if setup_faults:
        return RESULT_SETUP_FAULT
    if timed_out or not_started:
        return RESULT_TIMEOUT
    return RESULT_PASS


def command_outcomes(sorted_failures, timed_out, skipped, not_started=()):
    # The coder's {command: {"outcome": ..., "detail": ...}} map for every command that did not pass.
    outcomes = {}
    for command, _outcome, _output in sorted_failures.real_failures:
        outcomes[command] = {"outcome": FAILED, "detail": ""}
    for command, output, command_timeout in timed_out:
        outcomes[command] = {"outcome": TIMED_OUT, "detail": output[-TIMEOUT_TAIL_CHARS:],
                             "timeout_seconds": round(command_timeout)}
    for fault in sorted_failures.setup_faults:
        outcomes[fault.command] = {"outcome": SETUP_FAULT, "detail": fault.output[-TIMEOUT_TAIL_CHARS:],
                                   "tool_note": setup_fault_note(fault)}
    for command, missing_line in sorted_failures.command_errors:
        outcomes[command] = {"outcome": COMMAND_ERROR, "detail": missing_line}
    for command in not_started:
        outcomes[command] = {"outcome": NOT_STARTED, "detail": NOT_STARTED_DETAIL}
    for command in skipped:
        outcomes[command] = {"outcome": SKIPPED, "detail": ""}
    return outcomes


# unnamed_lines: the `not run:`, `command error:` and `setup fault:` lines of the commands that gave no result and
# that the result line does not already name; empty for none.
# gave_no_result: True when any command timed out, never started, errored or hit a setup fault, whatever the outcome.
# ran_nothing: True when every command was skipped (no changed file matched its placeholder) or no command was
# given, so no test ran.
ScopedRun = namedtuple("ScopedRun", ["result", "tails", "real_failures", "summaries",
                                     "unnamed_lines", "gave_no_result", "ran_nothing"], defaults=(False,))


def unnamed_result_lines(outcome, unrun, sorted_failures):
    # The lines for the no-result commands that scoped_result leaves out of its result line: a timeout result names
    # every unrun command; a failure result names none; a command-error result names the command errors only.
    lines = []
    if outcome != RESULT_TIMEOUT:
        lines += [f"not run: {command}" for command in unrun]
    if outcome == RESULT_FAILED:
        lines += [f"command error: {command}" for command, _line in sorted_failures.command_errors]
    if outcome in (RESULT_FAILED, RESULT_COMMAND_ERROR):
        lines += [f"setup fault: {fault.command}{setup_fault_note(fault)}"
                  for fault in sorted_failures.setup_faults]
    return lines


def scoped_run(repo_root, commands, gate_assignments, log_path, budget_seconds=None):
    # The ScopedRun of the scoped commands. real_failures holds the (command, outcome, output) of each real failure the
    # tails quote: empty unless the result is a failure. A budget_seconds bounds the whole run, as run_commands does.
    if not commands:
        return ScopedRun("not run (no scoped test commands)", [], [], [], [], False, True)

    gate ={"commands": commands, "repoRoot": repo_root,
            "env": script_utils.environment_from_assignments(gate_assignments)}
    # Without a budget no hook timeout bounds this run, so it starts every command.
    failures, skipped, timed_out, not_started, summaries = run_commands(gate, budget_seconds, collect_summaries=True)
    if failures or timed_out:
        timed_out_outputs = [(command, "timeout", output) for command, output, _timeout in timed_out]
        script_utils.write_command_outputs(log_path, failures + timed_out_outputs)
    sorted_failures = sort_failures(failures, repo_root)
    result, tails = scoped_result(sorted_failures, timed_out, skipped, commands, log_path, not_started)
    real_failures = sorted_failures.real_failures if tails else []
    unrun = [command for command, _output, _timeout in timed_out] + list(not_started)
    outcome = gate_outcome(sorted_failures.real_failures, sorted_failures.command_errors,
                           sorted_failures.setup_faults, timed_out, not_started)
    unnamed_lines = unnamed_result_lines(outcome, unrun, sorted_failures)
    gave_no_result = bool(unrun or sorted_failures.command_errors or sorted_failures.setup_faults)
    ran_nothing = len(skipped) == len(commands)
    return ScopedRun(result, tails, real_failures, summaries, unnamed_lines, gave_no_result, ran_nothing)


def scoped_result(sorted_failures, timed_out, skipped, commands, log_path, not_started=()):
    # (one-line result, the real failures' tails) of a sorted scoped run. A command that never started for want of
    # budget is no pass: the result names it.
    log_note = f"; full output: {log_path}"
    real_failures, setup_faults, command_errors = sorted_failures
    outcome = gate_outcome(real_failures, command_errors, setup_faults, timed_out, not_started)
    if outcome == RESULT_FAILED:
        return scoped_test_failure(real_failures, log_path)
    if outcome == RESULT_COMMAND_ERROR:
        command_error_text = "; ".join(f"{command} ({line})" for command, line in command_errors)
        return "command error: " + command_error_text + log_note, []
    if outcome == RESULT_SETUP_FAULT:
        fault_text = "; ".join(f"{fault.command}{setup_fault_note(fault)}" for fault in setup_faults)
        return "setup fault: " + fault_text + log_note, []
    if outcome == RESULT_TIMEOUT and timed_out:
        timed_out_commands = "; ".join(command for command, _output, _timeout in timed_out)
        not_started_note = ""
        if not_started:
            not_started_note = f"; {SCOPED_NOT_RUN_BUDGET}: " + "; ".join(not_started)
        return f"{SCOPED_NOT_RUN_TIMEOUT}: {timed_out_commands}{not_started_note}{log_note}", []
    if outcome == RESULT_TIMEOUT:
        return SCOPED_NOT_RUN_BUDGET + ": " + "; ".join(not_started), []
    if len(skipped) == len(commands):
        return "not run (no changed file matches)", []
    return SCOPED_PASSED, []


HitCheck = namedtuple("HitCheck", ["result", "hit_outputs", "script_failure_tails"])


def run_hit_check(repo_root, commands, gate_assignments, log_path):
    # The stale-prose commands' result, hit outputs and script failure tails. A hit is a command that
    # exited 1, its whole output kept: it goes to a coder pass, not a stop. The result and the tails come from every
    # other outcome, as scoped_run reports them.
    gate = {"commands": commands, "repoRoot": repo_root,
            "env": script_utils.environment_from_assignments(gate_assignments)}
    failures, skipped, timed_out, _not_started, _summaries = run_commands(gate)
    if failures or timed_out:
        timed_out_outputs = [(command, "timeout", output) for command, output, _timeout in timed_out]
        script_utils.write_command_outputs(log_path, failures + timed_out_outputs)
    hit_outputs = [output for _command, outcome, output in failures if outcome == HIT_OUTCOME]
    other_failures = [failure for failure in failures if failure[1] != HIT_OUTCOME]
    sorted_failures = sort_failures(other_failures, repo_root)
    result, script_failure_tails = scoped_result(sorted_failures, timed_out, skipped, commands, log_path)
    return HitCheck(result, hit_outputs, script_failure_tails)


def scoped_test_failure(failures, log_path):
    # (one-line result, tails) for real scoped-test failures: the result names the commands, each failing test and the
    # log; each tail quotes the failing tests' error text, or the output tail when a test has none.
    tails = []
    failing_tests = []
    for command, outcome, output in failures:
        quote = failing_test_quote(output, output[-TAIL_CHARS:])
        tails.append(f"`{command}` ({outcome}):\n{quote}\nFull output: {log_path}")
        failing_tests += failing_test_lines(output)

    result = "failed: " + "; ".join(command for command, _outcome, _output in failures)
    if failing_tests:
        result += "; failing tests: " + " | ".join(failing_tests)
    return f"{result}; full output: {log_path}", tails


def is_stale_prose_check(command):
    # The gate command that lists prose naming a changed symbol: a hit asks for a reading, not a code fix.
    # A word of the command must be the script's own file.
    return bool(shell_command_words.script_call_arguments(command, STALE_PROSE_SCRIPT))


def failure_text(failures):
    chunks = []
    for command, outcome, output in failures:
        tail = tail_with_failing_tests(output, output[-TAIL_CHARS:])
        chunks.append(f"=== `{command}` failed ({outcome}), output tail ===\n{tail}")
    return "\n\n".join(chunks)


def denial(failures):
    failed = failure_text(failures)
    reason = ("The hand-back gate ran the phase's checks and they failed.\n\n" + failed
              + "\n\nFix these. Do not run the checks yourself. Then call SubagentHandback again.")
    return reason


def stamped_handback(tool_input, coder):
    # The coder writes its report before the gate runs, so the report can still say that a re-run is pending.
    stamp = (f"{script_utils.HAND_BACK_GATE_MARKER} {coder['result']} after {coder['runs']} run(s), "
             f"failed: {joined_commands(coder, FAILED)}, "
             f"skipped (no changed files): {joined_commands(coder, SKIPPED)}. "
             "The gate ran after this report was written. The report is final.")
    stored_commands = coder.get("commands", {})
    for outcome, heading, advice, line_format in NO_RESULT_STAMP_SECTIONS:
        no_result = script_utils.details_with_outcome(stored_commands, outcome)
        if not no_result:
            continue

        lines = ""
        for command, detail in no_result.items():
            command_timeout = stored_commands[command].get("timeout_seconds")
            tool_note = stored_commands[command].get("tool_note", "")
            lines += line_format.format(command=command, detail=detail, timeout_seconds=command_timeout,
                                        tool_note=tool_note)
        stamp += heading.format(budget_seconds=GATE_BUDGET_SECONDS) + lines + advice
    stamped_input = dict(tool_input)
    stamped_input["message"] = str(tool_input.get("message", "")) + stamp
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "updatedInput": stamped_input}}


def append_gate_log(row):
    if not script_utils.telemetry_switch_on():
        return

    script_utils.append_jsonl(GATE_LOG, row)


GateCounts = namedtuple("GateCounts", ["failed", "timed_out", "setup_faults", "not_started"])


def log_gate_run(gate, coder, seconds, counts):
    repo_name = pathlib.Path(gate["repoRoot"]).name
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repo": repo_name, "result": coder["result"],
           "run": coder["runs"], "seconds": seconds, "failed": counts.failed, "timed_out": counts.timed_out,
           "setup_faults": counts.setup_faults, "not_started": counts.not_started}
    append_gate_log(row)


GateRunReport = namedtuple("GateRunReport", ["gate", "coder", "seconds", "counts", "failures"])


def _read_unexpired_gate(gate_file):
    # The stored gate, or None when it is gone or older than MAX_GATE_AGE_SECONDS.
    # Fail-open: a gate that does not exist, or that a clear removed since the path was built (clear takes no lock),
    # leaves nothing to run, so the hand-back goes through.
    try:
        checked_gate = json.loads(gate_file.read_text())
    except FileNotFoundError:
        return None

    if time.time() - checked_gate["setAt"] > MAX_GATE_AGE_SECONDS:
        return None
    return checked_gate


def _apply_outcome(coder, outcome):
    # Sets the coder's result, and counts a denial, from the gate run's outcome.
    if outcome != RESULT_FAILED:
        coder["result"] = outcome
        return

    if coder["denies"] >= MAX_DENIES:
        coder["result"] = "cap"
        return

    coder["result"] = "deny"
    coder["denies"] += 1


def _run_stored_gate(gate, event, hook_started):
    # Runs the gate's commands for the coder of the event, stores the coder's result in the gate and reports the run.
    budget_seconds = GATE_BUDGET_SECONDS - (time.monotonic() - hook_started)
    started = time.time()
    failures, skipped, timed_out, not_started, _summaries = run_commands(gate, budget_seconds)
    seconds = round(time.time() - started)

    sorted_failures = sort_failures(failures, gate["repoRoot"])
    real_failures, setup_faults, command_errors = sorted_failures

    # Only the run and deny counts carry over; a coder stored in an older format loses its old command lists.
    agent_id = event.get("agent_id") or "unknown"
    earlier = gate["coders"].get(agent_id, {})
    coder = {"runs": earlier.get("runs", 0) + 1, "denies": earlier.get("denies", 0), "result": "none",
             "commands": command_outcomes(sorted_failures, timed_out, skipped, not_started)}
    outcome = gate_outcome(real_failures, command_errors, setup_faults, timed_out, not_started)
    _apply_outcome(coder, outcome)
    gate["coders"][agent_id] = coder
    counts = GateCounts(len(real_failures), len(timed_out), len(setup_faults), len(not_started))
    return GateRunReport(gate, coder, seconds, counts, real_failures)


def _run_gate_under_lock(gate_file, checked_gate, event, hook_started):
    # The report of the run, or None when the gate was cleared or set again during the lock wait.
    lock_path = gate_file.with_suffix(".lock")
    with lock_path.open("w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        # Fail-open: a gate cleared, or set again (new setAt) during the lock wait, is not the gate
        # that was checked above, so the hand-back goes through.
        try:
            gate = json.loads(gate_file.read_text())
        except FileNotFoundError:
            return None
        if gate["setAt"] != checked_gate["setAt"]:
            return None

        report = _run_stored_gate(gate, event, hook_started)
        script_utils.write_text_atomically(gate_file, json.dumps(gate, indent=1))
        return report


def close_pass_reason_or_none(event):
    # Fail-open: a crash of the close-pass check passes with a line on stderr, unlike the review check beside it.
    try:
        return fork_close_pass.close_pass_reason(event)
    except Exception as error:
        print(f"coder-gate: fork_close_pass skipped: {type(error).__name__}: {error}", file=sys.stderr)
        return None


def run_hook():
    hook_started = time.monotonic()
    event = json.load(sys.stdin)
    # A /code or /fix code-fork is judged on its own transcript, its coders' transcripts and the plan, never on the
    # coder gate file. The review check fails closed: its crash exits 2 through run_gate. The close-pass check fails
    # open (close_pass_reason_or_none).
    if event.get("agent_type") == FORK_AGENT_TYPE:
        reasons = [fork_review.missing_review_reason(event), close_pass_reason_or_none(event)]
        found_reasons = [reason for reason in reasons if reason]
        if found_reasons:
            hook_input.emit_decision("deny", " ".join(found_reasons))
        return

    if event.get("agent_type") != "coder":
        return

    gate_file = hook_gate_file(event)
    if gate_file is None:
        return

    # The age check runs before the lock, so a coder that the gate does not cover never waits on the lock. The
    # gate is read again under the lock: a coder that held it may have written its result.
    checked_gate = _read_unexpired_gate(gate_file)
    if checked_gate is None:
        return

    report = _run_gate_under_lock(gate_file, checked_gate, event, hook_started)
    if report is None:
        return

    log_gate_run(report.gate, report.coder, report.seconds, report.counts)

    if report.coder["result"] == "deny":
        hook_input.emit_decision("deny", denial(report.failures))
        return

    tool_input = event.get("tool_input") or {}
    stamped = stamped_handback(tool_input, report.coder)
    print(json.dumps(stamped))


def run_bash_hook():
    event = json.load(sys.stdin)
    if event.get("agent_type") != "coder":
        return

    command = str((event.get("tool_input") or {}).get("command", ""))
    cwd = event.get("cwd") or "."
    reason = whole_package_reason(command, cwd)
    if reason is None:
        return

    repo_name = pathlib.Path(cwd).name
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repo": repo_name, "result": "whole-package-deny"}
    append_gate_log(row)

    hook_input.emit_decision("deny", reason)


def _parse_set_arguments(set_arguments):
    # (the --env assignments, the commands) of the arguments after `set`.
    env_assignments = []
    while len(set_arguments) >= 2 and set_arguments[0] == "--env":
        env_assignments.append(set_arguments[1])
        set_arguments = set_arguments[2:]
    if "--env" in set_arguments:
        sys.exit("coder-gate: --env needs NAME=value, got nothing after it")
    return env_assignments, set_arguments


def main():
    if script_utils.help_requested(sys.argv[1:]):
        print(USAGE)
        return

    verb = sys.argv[1] if len(sys.argv) > 1 else ""
    if verb == "set":
        env_assignments, commands = _parse_set_arguments(sys.argv[2:])
        set_gate(commands, env_assignments)
        return
    if verb == "summary":
        print_gate_summary()
        return
    if verb == "clear":
        clear_gate()
        return
    if verb == "finish":
        finish_gate()
        return
    if verb == "hook":
        hook_input.run_gate(run_hook)
    if verb == "bash-hook":
        hook_input.run_gate(run_bash_hook)
    sys.exit(USAGE)


if __name__ == "__main__":
    release_import_guard()
    main()
