#!/usr/bin/env python3
"""full_check.py — the review loop's one full check of a phase, under a time limit.

    full_check.py <repo> --log <path> [--timeout <seconds>] [--base <rev>] [--plan <path> --phase <id>]

Runs only the repo's resolved check (none when the suites-on-GitHub setting skips it), the first of: the repo's
`Quality check (<repo name>): `<command>`` entry in the machine-local CLAUDE.local.md (the repo name is the folder
name of the main checkout, so a linked worktree matches), the command of the CLAUDE.md `Quality check:` line, the
check found from the repo's own files (check_discovery.py: `make check`, the package `check` script, then its
lint, type check and tests, only for the parts the paths changed against `--base` touch, every part when no
`--base` is given; several parts run each on its own (lib/check_parts.py) and a `FAILED PARTS: <parts>` line names
the failed ones); a repo whose CLAUDE.md says `Full suite: CI` and holds no entry or line discovers none. A command
handed after `--` never runs; when it differs from the resolved one a note on stderr says so.

With --plan and --phase, the phase's `Expected red:` lines whose later phase is still open leave their `&&` steps out
of the command (lib/expected_red.py), and each left-out line prints as `expected red: <command> until Phase <id>`
after the result line. When they leave out the whole command, nothing runs and the result is
`not run (expected red until Phase <id>[, <id>...])`.

The check runs inside the shared capped slice when the machine has a systemd user manager. Runs the command in one
shell in the repo, output to the log, and prints `full check: <result>` first: `passed`, `unverified (exit 0, no test
result shown)` when the command exited 0 but printed no test runner's own summary line or ran no test, `failed (exit N)`
with the failing step's lines after it (on a lint error, each lint error with its file:line, the failing-test lines
(FAIL lines, ERROR lines that name a test, vitest's leading-space FAIL and \xd7 lines) and the `FAILED: <steps>`
step-summary lines; else the failing tests and the log's last lines), `setup fault (exit N)` with the same when the
environment could not run the check (an exit 126, or an exit 127 that names no missing program, a runner that cannot
start, no package manifest, no test found, a package-manager or engine version mismatch), `setup fault (test database
collision (<fix>))` when a test-database collision repeats on its one retry, or leaves no time for one (the retry runs
30 s later, with at least 60 s of the timeout left), `not run (check-command error: <line>)` when a step of the command
stops on a path that does not exist and did not exist at the diff base either (`--base`, HEAD by default for the
missing-path test; a path the diff removed or moved is a failure), `not run (timeout)` when the command runs past the
limit, `not run (CI)` when the repo's CLAUDE.md holds the line `Full suite: CI` and names no `Quality check:` command,
`not run (skipped by the suites-on-GitHub setting)` when the user's setting leaves the check out, `not run (the change
touches no part of the discovered check)` when `--base` is given and the paths changed against it touch none of the
discovered check's parts (no `note:` line follows), `passed (check only; CI runs the full suite)` when that repo's check
exits 0 with no runner summary or ran no test. A `passed` or `unverified` result is followed by `summary: <the runner
summary lines joined with " | ">` or `summary: not found`. With no check resolved the result is `not run (no check
found; ...)`, followed by a `note:` line that says how to name one.
`base_run` runs the same check on HEAD for the pre-existing comparison and writes no receipt.
Every run writes the full-check receipt (lib/full_check_receipt.py): a started row before the check starts, one row per
&& step (none when there is no command to run), and a finished row with the exit and the tree fingerprint after the
check ran (the `tree:` line). The receipt is satisfied by an exit 0, except when the runner's summary reports failures
(`failed (exit 0, ...)`; a missing summary does not change it), and by a caller's or the setting's skip, which runs
no command. The gates read the receipt, never this output.
Tracked files the command rewrote and files it created are left in place and named (`changed by the check: <paths>`,
`created by the check: <paths>`). A file that held edits before the check and was rewritten is named on its own line
(`rewrote edited files: <paths>`). Exit 0 with a runner summary that counts failures is a failure.
A command past the limit is killed with its whole process group, so no test process outlives the check. A repo
pinned by a `.python-version` file, its own or the main checkout's, runs the command with the pyenv shims first on
PATH (gate_env.check_env); when only the main checkout pins a version, PYENV_VERSION is set to it. A failed check
whose log says `No module named X`, for an X that the repo declares as a dependency (requirements*.txt,
pyproject.toml, setup.cfg or Pipfile, by normalized name), prints
`not run (environment gap: No module named 'X')`. A check that exits 127 with a shell line that names the missing
program prints `not run (environment gap: <tool> not found on PATH)`, followed, when another part printed a runner
summary, by a `summary:` line of those summaries. A joined command prints `PART <name> exit <code>` after each
part; each failed part is judged on its own section of the output, and the gap result stands only when every
failed part has a gap of its own (a declared missing module, or a named missing program on a 127 exit). A real
failing part beside a gap part reads as a failure.
Right after the result line, `tree: <fingerprint>` names the repo's tree as the check left it (the log left out),
as lib/reviewed_tree.py computes it; the line is absent when the repo cannot be fingerprinted. Then
`command: <the command run>` (`command: none` when nothing runs).
Exit 0, or 1 when the check failed or hit a setup fault; 2 for a usage error, such as a --log path that still holds
a template placeholder.
"""

import argparse
import collections
import configparser
import os
import pathlib
import posixpath
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]

import check_output
import check_parts
import check_scope
import collision_retry
import expected_red
import full_check_receipt
import gate_env
import local_check
import memory_cap_scope
import reviewed_tree
import script_utils
import suites_on_github
from ansi_text import strip_ansi
from check_output import (
    FAILING_TEST_LINE,
    failing_block_details,
    failing_blocks,
    failure_name_and_reason,
    is_setup_fault,
    missing_path,
    missing_tool_text,
    normalized_log_line,
    tail_with_failing_tests,
)
from ci_run import unverified_reason
from linked_installs import VENV_FOLDERS, holds_editable_install, import_path_enters_repo
from number_masking import masked_numbers
from test_run_output import MAX_RUNNER_SUMMARIES, runner_summaries
from toml_file import read_toml
from worktree_snapshot import CHANGE_KINDS, changes_since, take

FULL_SUITE_IN_CI = "Full suite: CI"
# The marker line in any of its markdown forms: bare, a list item, a heading, bold or in backticks, in any case.
FULL_SUITE_IN_CI_LINE = re.compile(r"^\s*(?:[-*]\s+)?(?:#{1,6}\s+)?[*`]*full suite[*`]*:[*`]*\s*[*`]*ci[*`]*\s*$", re.I)
# A heading that names the full suite (`## Full suite`, `## Full test suite`); its section says where it runs.
FULL_SUITE_HEADING = re.compile(r"^\s*#{1,6}\s+.*\bfull(?:\s+test)?\s+suite\b", re.I)
ANY_HEADING = re.compile(r"^\s*#{1,6}\s")
CI_WORD = re.compile(r"\bCI\b")
# The CLAUDE.md line that names the repo's full check; group 1 is the command.
QUALITY_CHECK_LINE = re.compile(r"^\s*[-*]?\s*Quality check:\s*`([^`]+)`", re.I | re.M)
# A log name that still holds a template placeholder: `...`, or a `<branch>` never filled in.
UNFILLED_LOG_NAME = re.compile(r"\.\.\.|[<>]")
SUMMARY_SEPARATOR = " | "
PASSED = "passed"
# Exit 0 with no test result shown: no runner summary in the output, or a run that ran no test.
UNVERIFIED = "unverified (exit 0, no test result shown)"
# Exit 0 of the declared check of a repo whose full suite runs in CI: a compile or format check that runs no test.
CHECK_ONLY_PASSED = "passed (check only; CI runs the full suite)"
# Exit 0 whose runner summary still counts failures: a wrapper that swallowed the runner's exit code.
FAILED_EXIT_ZERO = "failed (exit 0, summary reports failures)"
ENVIRONMENT_GAP_PREFIX = "not run (environment gap: "
NOT_RUN_CI = "not run (CI)"
NOT_RUN_TIMEOUT = "not run (timeout)"
# The caller ruled that a CI run is the test gate: the result names that run.
NOT_RUN_CALLER_CI_PREFIX = "not run (CI gate: "
# Joins the CI-gate result and the reason the named run does not verify the tree.
NOT_VERIFIED_SEPARATOR = "; not verified: "
# The check could not run here: no program, a runner that cannot start, no package manifest, no test found, or a
# package-manager or engine version mismatch.
SETUP_FAULT = "setup fault"
NOT_RUN_NO_CHECK = "not run (no check found; the coder's scoped tests stand)"
# The caller turned the full check off (--skip-gate full-check): no command runs.
NOT_RUN_CALLER_SKIPPED = "not run (skipped by the caller)"
NOT_RUN_SETTING_SKIPPED = "not run (skipped by the suites-on-GitHub setting)"
# The repo's files give a check, but the changed paths touch none of its parts: nothing to run, nothing missing.
NOT_RUN_NO_PART = "not run (the change touches no part of the discovered check)"
NOT_RUN_WRONG_PART_PREFIX = "not run (the check covers "
NO_CHECK_NOTE = ("no full check ran: no local entry, no CLAUDE.md `Quality check:` line and no Makefile or package "
                 "check was found. Add the line `Quality check (<repo name>): `<command>`` "
                 "to your machine-local CLAUDE.local.md.")
TIMEOUT_NOTE = ("the full check ran past its time limit and did not finish, so no full check result stands. "
                "Add a faster command as the line `Quality check (<repo name>): `<command>`` "
                "to your machine-local CLAUDE.local.md.")
FAULT_NOTES = {NOT_RUN_NO_CHECK: NO_CHECK_NOTE, NOT_RUN_TIMEOUT: TIMEOUT_NOTE}


def caller_ci_result(ci_run, not_verified=""):
    """The result of a run that a caller's ruling replaced with the CI run `ci_run`. The text in the parentheses stays
    the caller's; `not_verified` (lib/ci_run.py's reason) is appended when the run does not verify the tree."""
    result = f"{NOT_RUN_CALLER_CI_PREFIX}{ci_run})"
    if not_verified:
        return f"{result}{NOT_VERIFIED_SEPARATOR}{not_verified}"
    return result


def not_run_wrong_part_result(covered, untouched):
    """The result when every step of the resolved check stays in `covered` and the diff touches only `untouched`."""
    return f"{NOT_RUN_WRONG_PART_PREFIX}{', '.join(covered)}, not {', '.join(untouched)})"


def fault_note(result):
    """The packet's tool-fault note for a full-check result that left no check standing, else an empty string."""
    if result.startswith(NOT_RUN_WRONG_PART_PREFIX):
        detail = result[len("not run ("):-1]
        return (f"no full check ran for the changed code: {detail}. "
                "Update the Quality check entry or run its tests directly.")
    return FAULT_NOTES.get(result, "")

# Where the command came from, kept in the receipt's started row.
ResolvedCheck = collections.namedtuple("ResolvedCheck", "command source")
SOURCE_LOCAL = "local"
SOURCE_REPO = "repo"
SOURCE_DISCOVERED = "discovered"
MISSING_MODULE = re.compile(r"No module named '?([A-Za-z_][\w.]*)'?")
REQUIREMENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# Above a normal full run of the dotfiles suite (about 870 s wall), so a branch-end check with no --timeout passes and
# writes its receipt. A call past the Bash tool's 600 s ceiling moves to the background and still finishes.
DEFAULT_TIMEOUT_SECONDS = 1800
TAIL_LINES = 40
# A lint error: ruff's rule line, then its ` --> file:line:col` line.
LINT_RULE_LINE = re.compile(r"^[A-Z]+\d+ ")
LINT_LOCATION_LINE = re.compile(r"^\s*--> \S+:\d+:\d+")
# The line tests/run.sh prints for a failed step (`FAILED: lint duplicate-check`), or a joined check for its failed
# parts. These are failing lines to show; only the parts marker counts parts (check_parts.failed_part_names).
FAILED_STEPS_LINE = re.compile(rf"^(?:FAILED:|{re.escape(check_parts.FAILED_PARTS_MARKER)}) ")
# The revision the diff of a run is read against when the caller names none.
DEFAULT_DIFF_BASE = "HEAD"
# Where the base worktree lives, under the repo's git common dir.
BASE_TREE_FOLDER = "full-check-base"
# The check fails the same way on HEAD without the diff. Not a failure: it starts with neither "failed" nor "not run".
# A check that stops early on the old failure (lint before test, a collection error, -x) never ran the diff's tests.
PRE_EXISTING = "pre-existing failure (the check fails the same way without this diff, so it did not verify this diff)"
# Every red scoped test command fails the same way on HEAD without the diff. The review loop goes on.
SCOPED_PRE_EXISTING = ("pre-existing failure (the scoped tests fail the same way without this diff, so they did not "
                       "verify this diff)")
# Why the scoped tests of a run that carried `--test` did not run. The packet shows it after its own label.
SCOPED_NOT_RUN_STOPPED = "not run: loop stopped as {status} before the scoped tests"
# The start of the blocker for a red scoped test run; the failing commands' tails follow it.
SCOPED_FAILING_PREFIX = "scoped tests failing:\n"
# A substring that marks a log line as an error; it matches inside words too (`0 errors` counts).
ERROR_MARKER = re.compile(r"error|fail|exception|traceback|panic", re.IGNORECASE)
# The check run on HEAD without the diff: its result, failing lines, log lines and the detail lines under each failure.
BaseRun = collections.namedtuple("BaseRun", "result failing_lines log_lines failing_details")
# Untracked folders a check needs that a fresh worktree of HEAD lacks.
UNTRACKED_DEPENDENCY_FOLDERS = ("node_modules", *VENV_FOLDERS)


def documents_full_suite_section_in_ci(lines):
    """True when a heading names the full suite and its heading or the prose under it, up to the next heading,
    names CI."""
    in_section = False
    for line in lines:
        if ANY_HEADING.match(line):
            in_section = bool(FULL_SUITE_HEADING.match(line))
        if in_section and CI_WORD.search(line):
            return True
    return False


def full_suite_runs_in_ci(repo):
    """True when the repo's CLAUDE.md holds the line `Full suite: CI`: alone, as a list item, as a heading, in bold or
    in backticks, in any case. Also true when a heading names the full suite and the section under it names CI."""
    claude_md = pathlib.Path(repo) / "CLAUDE.md"
    if not claude_md.is_file():
        return False

    lines = claude_md.read_text(errors="replace").splitlines()
    if any(FULL_SUITE_IN_CI_LINE.match(line) for line in lines):
        return True
    return documents_full_suite_section_in_ci(lines)


def declared_check_command(repo):
    """The command of the repo's CLAUDE.md `Quality check:` line, or None when the file or the line is missing."""
    claude_md = pathlib.Path(repo) / "CLAUDE.md"
    if not claude_md.is_file():
        return None

    match = QUALITY_CHECK_LINE.search(claude_md.read_text(errors="replace"))
    if not match:
        return None

    return match.group(1)


def resolved_check(repo, base=None, left_out_steps=()):
    """(the full check command, where it came from) for the repo: the repo's entry in the machine-local
    CLAUDE.local.md, else the CLAUDE.md `Quality check:` line, else what the repo's own files give
    (check_discovery.py), unless the repo's full suite runs in CI. (None, None) when none is found. With `base`, the
    discovered check runs only the parts the paths changed against that revision touch; with none it runs every part.
    `left_out_steps` are taken out of each part of a discovered check. A local or CLAUDE.md command is run as
    written."""
    local = local_check.local_check_command(repo)
    if local:
        return ResolvedCheck(local, SOURCE_LOCAL)

    declared = declared_check_command(repo)
    if declared:
        return ResolvedCheck(declared, SOURCE_REPO)

    if full_suite_runs_in_ci(repo):
        return ResolvedCheck(None, None)

    # Imported here: the hooks that import this module never discover a check.
    import check_discovery

    changed_paths = changed_paths_since(repo, base)
    discovered = check_discovery.discovered_check_command(repo, changed_paths, left_out_steps)
    if discovered:
        return ResolvedCheck(discovered, SOURCE_DISCOVERED)
    return ResolvedCheck(None, None)


def changed_paths_since(repo, base):
    """The paths changed against `base`, or None with no base (every part of a discovered check runs). Deletions
    count: removing a Python module can break the Python suite."""
    if not base:
        return None
    return script_utils.changed_files(repo, base, with_deleted=True)


def configured_check_command(repo, base=None):
    """The command resolved_check gives for `base`, or None when it finds none."""
    return resolved_check(repo, base).command


def distribution_name(requirement):
    """The normalized distribution name a requirement string starts with, or None."""
    found = REQUIREMENT_NAME.match(requirement.strip())
    if not found:
        return None
    return normalized_name(found.group(0))


def normalized_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirements_txt_names(repo_path):
    names = set()
    for requirements in repo_path.glob("requirements*.txt"):
        for line in requirements.read_text(errors="replace").splitlines():
            if line.strip().startswith(("#", "-")):
                continue
            names.add(distribution_name(line))
    return names


def pyproject_names(repo_path):
    pyproject = read_toml(repo_path / "pyproject.toml")
    project = pyproject.get("project", {})
    requirements = list(project.get("dependencies", []))
    for extra in project.get("optional-dependencies", {}).values():
        requirements += extra
    for group in pyproject.get("dependency-groups", {}).values():
        requirements += [entry for entry in group if isinstance(entry, str)]

    poetry = pyproject.get("tool", {}).get("poetry", {})
    poetry_tables = [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {})]
    poetry_tables += [group.get("dependencies", {}) for group in poetry.get("group", {}).values()]
    for table in poetry_tables:
        requirements += list(table)
    return {distribution_name(requirement) for requirement in requirements}


def setup_cfg_names(repo_path):
    setup_cfg = repo_path / "setup.cfg"
    if not setup_cfg.is_file():
        return set()

    parser = configparser.ConfigParser()
    try:
        parser.read_string(setup_cfg.read_text(errors="replace"))
    except configparser.Error:
        return set()

    requirements = parser.get("options", "install_requires", fallback="").splitlines()
    if parser.has_section("options.extras_require"):
        for _, extra in parser.items("options.extras_require"):
            requirements += extra.splitlines()
    return {distribution_name(requirement) for requirement in requirements}


def pipfile_names(repo_path):
    pipfile = read_toml(repo_path / "Pipfile")
    packages = [*pipfile.get("packages", {}), *pipfile.get("dev-packages", {})]
    return {normalized_name(package) for package in packages}


def declared_distributions(repo):
    """The normalized distribution names the repo's dependency files declare."""
    repo_path = pathlib.Path(repo)
    names = requirements_txt_names(repo_path) | pyproject_names(repo_path)
    names |= setup_cfg_names(repo_path) | pipfile_names(repo_path)
    names.discard(None)
    return names


def declared_missing_modules(repo, log_text):
    """The distinct `No module named 'X'` lines of a log whose X the repo declares as a dependency, in log order."""
    declared = declared_distributions(repo)
    lines = []
    for found in MISSING_MODULE.finditer(log_text):
        module = found.group(1)
        top_level = module.split(".")[0]
        line = f"No module named '{module}'"
        if normalized_name(top_level) in declared and line not in lines:
            lines.append(line)
    return lines


def failing_step_lines(log_lines):
    """The lint errors with their file:line, the failing-test lines (check_output.FAILING_TEST_LINE) and the
    `FAILED: <steps>` step-summary lines of a failed check's log, in log order."""
    plain_lines = [strip_ansi(line) for line in log_lines]
    picked = []
    for index, line in enumerate(plain_lines):
        is_lint_error = (LINT_RULE_LINE.match(line) and index + 1 < len(plain_lines)
                         and LINT_LOCATION_LINE.match(plain_lines[index + 1]))
        if is_lint_error:
            picked += [line, plain_lines[index + 1]]
        elif FAILING_TEST_LINE.match(line) or FAILED_STEPS_LINE.match(line):
            picked.append(line)
    return picked


def existed_at_base(repo, base, path):
    """True when the base tree holds the path, as a file or a folder, from the repo root or from any folder below it
    (a CI step can run in a subfolder). A path outside the repo, or a base git cannot read, never existed there."""
    if posixpath.isabs(path):
        repo_root = str(pathlib.Path(repo).resolve())
        if not path.startswith(repo_root + "/"):
            return False
        path = path[len(repo_root) + 1:]
    wanted = posixpath.normpath(path).strip("/")

    base_listing = script_utils.git_output(repo, "ls-tree", "-r", "--name-only", base)
    if base_listing is None:
        return False

    for name in base_listing.splitlines():
        rooted = "/" + name + "/"
        if f"/{wanted}/" in rooted:
            return True
    return False


def run_check_command(repo, check_command, log, timeout, env, on_start):
    """The exit code of the command run through the shell in the repo, output to the log; None when it ran past the
    limit and was killed with its process group. On a machine with a systemd user manager the command runs inside the
    shared capped slice; `systemd-run --scope` execs it in place, so the pid and the process group stay the check's."""
    command, use_shell = memory_cap_scope.shell_popen_args(check_command)
    log_path = pathlib.Path(log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w") as handle:
        process = subprocess.Popen(command, shell=use_shell, cwd=repo, stdout=handle, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        if on_start:
            on_start(process.pid)
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            return None


def run_check_command_retrying_collision(repo, check_command, log, timeout, env, on_start):
    """run_check_command, run once more after a wait when the first run failed on a test-database collision (another
    run of the same tests shares the database). The retry rewrites the log; a second collision stays in it for
    failed_run_result to report. The retry gets what the timeout has left after the first run and the wait; with
    less than collision_retry.MIN_COMMAND_SECONDS left, no retry runs and the collided log stands."""
    started = time.monotonic()
    exit_code = run_check_command(repo, check_command, log, timeout, env, on_start)
    if exit_code in (0, None):
        return exit_code

    first_output = pathlib.Path(log).read_text(errors="replace")
    seconds_left = timeout - (time.monotonic() - started)
    retry_timeout = collision_retry.collision_retry_seconds(
        exit_code, first_output, seconds_left)
    if retry_timeout is None:
        return exit_code

    collision_retry.wait_out_collision()
    return run_check_command(repo, check_command, log, retry_timeout, env, on_start)


def empty_details():
    return {"summaries": [], **{kind: [] for kind in CHANGE_KINDS}}


def record_changes(details, before, log):
    """Fill each CHANGE_KINDS list in `details` with the files the check changed since `before`, leaving out the log."""
    log_path = pathlib.Path(log).resolve()
    for kind, paths in zip(CHANGE_KINDS, changes_since(before), strict=True):
        details[kind] = [path for path in paths if (before["root"] / path).resolve() != log_path]


def skip_outcome(skipped, setting_skipped):
    if skipped:
        return NOT_RUN_CALLER_SKIPPED, ""
    if setting_skipped:
        return NOT_RUN_SETTING_SKIPPED, full_check_receipt.SKIPPED_BY_SETTING
    return None


def pre_run_outcome(repo, check_command, log, base, left_out, in_ci, ci_run, skipped, setting_skipped):
    """(result, satisfied, is_skipped, skipped_by) when no check command should run, else None."""
    if ci_run:
        # Fail closed: the receipt is satisfied only when lib/ci_run.py finds that the run verifies the tree.
        not_verified = unverified_reason(repo, ci_run, log)
        return caller_ci_result(ci_run, not_verified), not not_verified, False, ""
    skip = skip_outcome(skipped, setting_skipped)
    if skip:
        skipped_result, skipped_by = skip
        return skipped_result, True, True, skipped_by
    if check_command is None:
        narrowed_away = not in_ci and not left_out and discovered_check_narrowed_away(repo, base)
        return no_command_result(in_ci, left_out, narrowed_away), True, False, ""
    mismatch = check_parts.uncovered_diff_parts(check_command, repo, changed_paths_since(repo, base))
    if mismatch:
        covered, untouched = mismatch
        return not_run_wrong_part_result(covered, untouched), False, False, ""
    return None


def run(repo, check_command, log, timeout, env=None, on_start=None, base=None, left_out=(), receipt=True,
        source=None, ci_run="", skipped=False, setting_skipped=False):
    """Run the full check once. With `ci_run` (the caller's ruling that this CI run is the test gate) no command runs:
    lib/ci_run.py asks GitHub about the named run, the receipt row is satisfied only when the run is green on the
    reviewed head and the work tree equals HEAD apart from the log and the notes paths, and the result is
    caller_ci_result(ci_run) with `; not verified: <reason>` otherwise. With `skipped` (the caller turned the check
    off) or `setting_skipped` no command runs either: a satisfied receipt marked `skipped` (only the review loop's
    hand-back gate accepts it) and NOT_RUN_CALLER_SKIPPED, or NOT_RUN_SETTING_SKIPPED with `skipped_by: setting`.

    Returns (result, the log's last lines, details). The details hold `summaries` (the
    runner's own summary lines), `changed` (tracked files the command rewrote) and `created` (files it created), all
    lists, both kinds of file left in place. On a lint
    failure the lines are the failing step's lines, not the log's last lines. `on_start`, when given, is called with
    the pid of the process group the check leads.

    `check_command` is the declared `Quality check:` command, or it with the Expected red steps in `left_out` taken out
    (phase_check); None when there is none, the entries leave out all of it, or the diff against `base` touches
    none of the discovered check's parts (NOT_RUN_NO_PART). The command is run as given: the
    caller takes it from configured_check_command(repo, base), so a discovered check is already narrowed to the parts
    the diff against `base` touches. `source` names where a command the
    caller overrode came from (the started row records it; default the resolved check's source). It runs in one
    shell. With `receipt` the run writes its receipt rows and
    `details["tree"]` holds the fingerprint of the tree after the check (None without a receipt, outside a git work
    tree, or when git cannot fingerprint it)."""
    details = {**empty_details(), "tree": None}
    in_ci = bool(ci_run) or full_suite_runs_in_ci(repo)
    run_id = None
    if receipt:
        # Only the receipt rows read the resolution; a bare run needs no discovery.
        whole = resolved_check(repo, base)
        # A CI-gated or skipped run starts no command, so the started row names none.
        started_command = None if ci_run or skipped or setting_skipped else check_command
        run_id = full_check_receipt.write_started_row(repo, whole.command, started_command, left_out,
                                                      source=source or whole.source)

    def finish(result, tail, exit_code=0, satisfied=False, is_skipped=False, skipped_by=""):
        if run_id:
            details["tree"] = checked_tree_fingerprint(repo, log)
            full_check_receipt.write_finished_row(repo, run_id, result, exit_code, result == NOT_RUN_TIMEOUT, in_ci,
                                                  satisfied, details["tree"], log, is_skipped, skipped_by)
        return result, tail, details

    early = pre_run_outcome(repo, check_command, log, base, left_out, in_ci, ci_run, skipped, setting_skipped)
    if early is not None:
        early_result, satisfied, is_skipped, skipped_by = early
        return finish(early_result, "", satisfied=satisfied, is_skipped=is_skipped, skipped_by=skipped_by)

    if run_id:
        write_step_rows(repo, run_id, check_command)

    env = gate_env.check_env(repo, env)
    before = take(repo)
    exit_code = run_check_command_retrying_collision(repo, check_command, log, timeout, env, on_start)

    record_changes(details, before, log)

    output = pathlib.Path(log).read_text(errors="replace")
    tail = "\n".join(output.splitlines()[-TAIL_LINES:])
    all_summaries = runner_summaries(output, limit=None)
    details["summaries"] = all_summaries[:MAX_RUNNER_SUMMARIES]
    verdict = check_output.check_verdict(check_command, exit_code, output)
    if verdict == check_output.NOT_RUN:
        return finish(NOT_RUN_TIMEOUT, tail, None)
    if exit_code == 0:
        # An exit 0 satisfies the receipt unless the runner's summary reports failures (a swallowed red suite). No
        # summary at all leaves the verdict to the exit code.
        result, result_tail = clean_exit_result(verdict, output, tail, bool(all_summaries), in_ci)
        return finish(result, result_tail, 0, satisfied=result != FAILED_EXIT_ZERO)

    result, failure_lines = failed_run_result(repo, base or DEFAULT_DIFF_BASE, exit_code, output, tail)
    return finish(result, failure_lines, exit_code)


def clean_exit_result(verdict, output, tail, has_summaries, in_ci):
    """(result, the lines that show it) for a check whose command exited 0, from check_output.check_verdict."""
    if verdict == check_output.FAILED_EXIT_ZERO:
        return FAILED_EXIT_ZERO, tail_with_failing_tests(output, tail)
    if verdict == check_output.PASSED and has_summaries:
        return PASSED, tail
    return (CHECK_ONLY_PASSED if in_ci else UNVERIFIED), tail


def discovered_check_narrowed_away(repo, base):
    """Called by run() when check_command is None, nothing is left out and the run is not in CI: True when the repo
    gives a whole-repo check (no base) but the paths changed against `base` touch none of its parts. False with no
    base."""
    if not base:
        return False

    return resolved_check(repo).command is not None


def no_command_result(in_ci, left_out, narrowed_away=False):
    """The result of a run with no command: the Expected red entries left out all of it, CI runs the suite and the repo
    names no check, the change touches no part of the discovered check (`narrowed_away`), or the repo names no check at
    all."""
    if left_out:
        return expected_red.not_run_result(left_out)
    if in_ci:
        return NOT_RUN_CI
    return NOT_RUN_NO_PART if narrowed_away else NOT_RUN_NO_CHECK


def write_step_rows(repo, run_id, check_command):
    """Write one receipt row per && step of the command (the whole command when it joins its steps another way): its
    text, whether it runs tests and its check scope. A `cd X` step moves the directory the later steps are judged in."""
    step_scopes = check_scope.and_step_scopes(check_command, pathlib.Path(repo))
    for index, (step, scope) in enumerate(step_scopes):
        full_check_receipt.write_step_row(repo, run_id, index, step, check_scope.runs_tests(step), scope)


def environment_gap_text(repo, exit_code, output):
    """What explains a failed check as an environment gap, or None. Each failed part, judged on its own section of the
    output (the whole output for a check that is not a joined one), needs a gap of its own: a declared module it
    misses, or a program it names as missing on a 127 exit. One failed part without a gap makes it a failure. A
    module gap is named ahead of a tool gap."""
    failed_results = [part for part in check_parts.part_results(output) if part.code != 0]
    if not failed_results:
        failed_results = [check_parts.PartResult("check", exit_code, output)]

    module_gaps = [declared_missing_modules(repo, part.text) for part in failed_results]
    tool_gaps = [missing_tool_text(part.code, part.text) for part in failed_results]
    if not all(modules or tool for modules, tool in zip(module_gaps, tool_gaps, strict=True)):
        return None

    first_module_gap = next((modules[0] for modules in module_gaps if modules), None)
    return first_module_gap or next(tool for tool in tool_gaps if tool)


def failed_run_result(repo, base, exit_code, output, tail):
    """(result, the lines that show it) for a check that exited non-zero."""
    log_lines = output.splitlines()
    failed_parts = check_parts.failed_part_names(log_lines)
    # A collision that outlasted the retry is the environment's fault, never a failure. A multi-part check is left
    # out: a setup fault would hide a real failure in another part.
    if check_output.is_test_db_collision(output) and len(failed_parts) < 2:
        return f"{SETUP_FAULT} ({check_output.TEST_DB_COLLISION_FAULT})", tail_with_failing_tests(output, tail)

    gap = environment_gap_text(repo, exit_code, output)
    if gap:
        return f"{ENVIRONMENT_GAP_PREFIX}{gap})", tail

    # The command is wrong, not the code, when the missing path did not exist at the diff base either. A multi-part
    # check is left out: a not-run result would hide a real failure in another part.
    missing = missing_path(log_lines[-TAIL_LINES:])
    if missing and len(failed_parts) < 2:
        missing_path_line, path = missing
        if not existed_at_base(repo, base, path):
            return f"not run (check-command error: {missing_path_line})", tail

    tail = tail_with_failing_tests(output, tail)
    # An undeclared missing module is a code failure here: the change may use a dependency it did not declare.
    if is_setup_fault(exit_code, output, repo, include_missing_modules=False):
        return f"{SETUP_FAULT} (exit {exit_code})", tail

    failing_lines = failing_step_lines(log_lines)
    if any(LINT_RULE_LINE.match(line) for line in failing_lines):
        return f"failed (exit {exit_code})", "\n".join(failing_lines)
    return f"failed (exit {exit_code})", tail


def normalized_failing_lines(log_lines):
    """The normalized failing_step_lines of a log, as a set."""
    return {normalized_log_line(line) for line in failing_step_lines(log_lines)}


def log_comparison(log_lines):
    """(the normalized failing_step_lines, the normalized lines, the normalized failing-block details) of a log: what a
    head run and a base run are compared on."""
    failing_lines = normalized_failing_lines(log_lines)
    normalized_lines = {normalized_log_line(line) for line in log_lines}
    return failing_lines, normalized_lines, failing_block_details(log_lines)


def remove_worktree(root, tree):
    """Remove the detached worktree `tree` of the repo at `root`, with its changes."""
    subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", str(tree)],
                   stdin=subprocess.DEVNULL, capture_output=True)


def sweep_stale_base_trees(root, base_parent, max_age_seconds):
    """Remove the children of `base_parent` last modified over `max_age_seconds` ago (a base run that was killed
    before it cleaned up). Removes only those children, each through `git worktree remove` and then its folder."""
    cutoff = time.time() - max_age_seconds
    for child in base_parent.iterdir():
        try:
            if child.is_symlink() or not child.is_dir() or child.stat().st_mtime > cutoff:
                continue
        except FileNotFoundError:
            continue

        remove_worktree(root, child / "base")
        shutil.rmtree(child, ignore_errors=True)


def base_run_would_test_head(root, repo_path, check_command, env, gate_assignments):
    """True when a base run would test the head tree: the repo holds an editable or linked install, the command or a
    `gate_assignments` value names the repo's own path as a whole path, or an inherited import path enters the repo."""
    if holds_editable_install(repo_path, env):
        return True

    own_paths = (str(repo_path), str(root))
    gate_values = (gate_assignments or {}).values()
    names_repo_path = any(script_utils.names_path(path, text)
                          for path in own_paths for text in (check_command, *gate_values))
    return names_repo_path or import_path_enters_repo(env, own_paths, repo_path)


def link_dependency_folders(repo_path, base_repo):
    """Link the repo's untracked dependency folders into the base tree, where the checkout does not hold them."""
    for folder in UNTRACKED_DEPENDENCY_FOLDERS:
        if (repo_path / folder).is_dir() and not (base_repo / folder).exists():
            (base_repo / folder).symlink_to(repo_path / folder, target_is_directory=True)


def base_run(repo, check_command, log, timeout, env=None, on_start=None, live_trees=None, gate_assignments=None):
    """The check run in a detached worktree of HEAD, made under the repo's git common dir and removed afterwards,
    with the repo's dependency folders linked in; the log is written to `log`. Returns a BaseRun, or None when the
    base run is not a failure (it passes, timed out, hit a setup fault or an environment gap), the repo holds an
    editable or linked install, the command or a `gate_assignments` value (the assignments the gate adds, not the
    inherited environment) names the repo's own path as a whole path, or an inherited PYTHONPATH or NODE_PATH entry
    resolves inside the repo (no base run is made: it would test the head tree), or the worktree cannot be made or
    does not hold the repo's folder (an untracked one). The user's working tree is never touched.
    A cache the check writes through a linked folder lands in the user's folder.
    `live_trees`, when given, is a set that holds (repo root, worktree) while the worktree exists, so a signal
    handler can remove it. The run writes no receipt: only a run on the work tree is one."""
    root = script_utils.repo_root(repo)
    if root is None:
        return None

    repo_path = pathlib.Path(repo).resolve()
    if base_run_would_test_head(root, repo_path, check_command, env, gate_assignments):
        return None

    common_dir = script_utils.git_output(root, "rev-parse", "--git-common-dir")
    if common_dir is None:
        return None

    base_parent = (pathlib.Path(root) / common_dir / BASE_TREE_FOLDER).resolve()
    base_parent.mkdir(parents=True, exist_ok=True)
    sweep_stale_base_trees(root, base_parent, 2 * timeout)
    with tempfile.TemporaryDirectory(dir=base_parent) as temp:
        tree = pathlib.Path(temp) / "base"
        # The user's post-checkout hook does not fire for the throwaway tree.
        added = subprocess.run(["git", "-C", str(root), "-c", "core.hooksPath=/dev/null", "worktree", "add",
                                "--detach", str(tree), "HEAD"], stdin=subprocess.DEVNULL, capture_output=True)
        if added.returncode != 0:
            return None

        live_tree = (root, tree)
        if live_trees is not None:
            live_trees.add(live_tree)
        try:
            base_repo = tree / repo_path.relative_to(root.resolve())
            # A folder the HEAD tree does not hold (an untracked package) has no copy in the base tree to run in.
            if not base_repo.is_dir():
                return None

            link_dependency_folders(repo_path, base_repo)
            result, _lines, _details = run(base_repo, check_command, log, timeout, env=env, on_start=on_start,
                                           receipt=False)
        finally:
            remove_worktree(root, tree)
            if live_trees is not None:
                live_trees.discard(live_tree)

    if not is_failure(result):
        return None

    # The base run's paths name the temp worktree; the head run's name the repo.
    base_log_text = pathlib.Path(log).read_text(errors="replace")
    base_log_text = base_log_text.replace(str(base_repo), str(repo_path)).replace(str(tree), str(root))
    pathlib.Path(log).write_text(base_log_text)
    return BaseRun(result, *log_comparison(base_log_text.splitlines()))


def failing_line_mask(line):
    """The normalized failing line with its numbers masked in the reason after the test name only, so a numbered test
    id (`test_x[2]`) stays exact."""
    line = normalized_log_line(line)
    name_and_reason = failure_name_and_reason(line)
    if not name_and_reason:
        return line
    name, separator, reason = name_and_reason
    return name + separator + masked_numbers(reason)


def accepted_masks_in_base(accepted, base):
    """The failing-line masks that an accepted line and a base failing line both have."""
    accepted_masks = {failing_line_mask(line) for line in accepted}
    base_masks = {failing_line_mask(line) for line in base.failing_lines}
    return accepted_masks & base_masks


def head_details_missing_from_base(head_lines, base, excused_masks):
    """The normalized detail lines of the head log's failing blocks that the base run's failing blocks lack. A block
    whose failing line mask is in `excused_masks` is compared with its numbers masked; every other block exactly."""
    missing = set()
    for failing_line, *detail_lines in failing_blocks(head_lines):
        compare_key = masked_numbers if failing_line_mask(failing_line) in excused_masks else str
        details = {normalized_log_line(line) for line in detail_lines}
        missing |= script_utils.items_missing_by_key(details, base.failing_details, compare_key)
    return missing


def log_lines_new_to_base(head_lines, base, excused_masks, excused_names):
    """The normalized head log lines the base run's log lacks. With no excused mask every line is compared exactly.
    Otherwise a line is compared with its numbers masked when it sits under the `___ name ___` header of an excused
    test (header-form name in `excused_names`), or under no header in a log with no pytest header; a line under any
    other test's header is compared exactly."""
    owned_lines = list(check_output.lines_by_pytest_test(head_lines))
    log_has_header = any(owner is not None for owner, _ in owned_lines)
    masked_group = set()
    exact_group = set()
    for owner, line in owned_lines:
        normalized = normalized_log_line(line)
        headerless_line_excused = owner is None and not log_has_header
        if excused_masks and (headerless_line_excused or owner in excused_names):
            masked_group.add(normalized)
        else:
            exact_group.add(normalized)
    exact_missing = script_utils.items_missing_by_key(exact_group, base.log_lines, str)
    masked_missing = script_utils.items_missing_by_key(masked_group, base.log_lines, masked_numbers)
    return exact_missing | masked_missing


def accepted_names_each(new_failing, accepted_in_base):
    """True when each failing line in `new_failing` has a mask in `accepted_in_base` (the accepted_masks_in_base of the
    accepted lines and the base run)."""
    masks = {failing_line_mask(line) for line in new_failing}
    return masks <= accepted_in_base


def is_pre_existing(head_log, head_result, base, accepted=()):
    """True when the head run fails as the base run does: the same result (exit code), failing lines that are not
    empty and all fail in the base run too, every detail line inside a failing block is in the base run's failing
    blocks, and no other line new to the head log holds an error marker. When every failing line is a
    `FAILED: <steps>` summary, no line may be new to the log. `base` is from base_run; None when the base run was no
    failure.

    `accepted` holds failing lines a person accepted as failing without the diff. A head failing line the base run
    lacks passes only when an accepted line and a base failing line both equal it with the numbers of its reason
    masked. A failing block whose line is equal that way, changed or not, has its detail lines compared with their
    numbers masked, and the new log lines under that test's `___ name ___` header are compared that way too, as are
    lines under no header when the log holds no pytest header. Lines under a header whose name an unexcused failing
    line shares stay exact, as do every other block's details and every line under another test's header. With no
    such line, every comparison is exact."""
    if base is None or head_result != base.result or not base.failing_lines:
        return False

    head_text_lines = pathlib.Path(head_log).read_text(errors="replace").splitlines()
    head_lines = normalized_failing_lines(head_text_lines)
    if not head_lines:
        return False

    accepted_in_base = accepted_masks_in_base(accepted, base)
    new_failing = head_lines - base.failing_lines
    if new_failing and not accepted_names_each(new_failing, accepted_in_base):
        return False

    head_failing_masks = {failing_line_mask(line) for line in head_lines}
    excused_masks = head_failing_masks & accepted_in_base
    if head_details_missing_from_base(head_text_lines, base, excused_masks):
        return False

    excused_names = {check_output.failing_line_test_name(line) for line in head_lines
                     if failing_line_mask(line) in excused_masks}
    # Fail closed: a name that an unexcused failing line shares (the same test in another file) is not excused.
    shared_names = {check_output.failing_line_test_name(line) for line in head_lines
                    if failing_line_mask(line) not in excused_masks}
    excused_names -= shared_names
    new_lines = log_lines_new_to_base(head_text_lines, base, excused_masks, excused_names)
    # A `FAILED: <steps>` summary names steps, not what failed in them, so a new line anywhere is a new failure.
    if all(FAILED_STEPS_LINE.match(line) for line in head_lines):
        return not new_lines

    return not any(ERROR_MARKER.search(line) for line in new_lines)


def is_failure(result):
    return result.startswith("failed")


def is_unverified(result):
    return result.startswith("unverified")


def is_not_run(result):
    return result.startswith("not run")


def summary_text(result, summaries):
    """The summary line's text for a passed or unverified result: the runner's summary lines joined, or `not found`
    when there are none. An environment gap carries the summary lines of the parts that did run, and none when no part
    printed one. None for any other result, which carries no summary."""
    if is_environment_gap_result(result):
        return SUMMARY_SEPARATOR.join(summaries) or None
    if result != PASSED and not is_unverified(result):
        return None
    return SUMMARY_SEPARATOR.join(summaries) or "not found"


def is_environment_gap_result(result):
    return result.startswith(ENVIRONMENT_GAP_PREFIX)


def is_setup_fault_result(result):
    return result.startswith(SETUP_FAULT)


def phase_check(repo, check_command, plan, phase, base=None):
    """(the command the phase's full check runs, None when the phase's Expected red lines leave out all of it; the
    Expected red entries left out). `plan` is the plan path, relative to the repo or absolute. With no plan or phase
    the command is as given. A plan that cannot be read raises OSError. `base` is the revision `check_command` was
    resolved for: an entry that names one step of a discovered check's parts leaves that step out of its part."""
    if not plan or not phase or not check_command:
        return check_command, []

    plan_lines = (pathlib.Path(repo) / plan).read_text().splitlines()
    command, left_out = expected_red.check_for_phase(check_command, plan_lines, phase)
    if left_out:
        return command, left_out
    return discovered_part_check(repo, check_command, expected_red.active(plan_lines, phase), base)


def discovered_part_check(repo, check_command, entries, base):
    """phase_check for the Expected red `entries` that name a step of a discovered check's parts: the check without
    those steps, and the entries it left out. `check_command` as given when it is no discovered check or no entry
    names a step."""
    unchanged = (check_command, [])
    if not entries:
        return unchanged

    resolved = resolved_check(repo, base)
    if resolved.source != SOURCE_DISCOVERED or resolved.command != check_command:
        return unchanged

    import check_discovery

    steps = check_discovery.discovered_check_steps(repo, changed_paths_since(repo, base))
    left_out = [entry for entry in entries if entry["command"] in steps]
    if not left_out:
        return unchanged

    left_out_steps = {entry["command"] for entry in left_out}
    return resolved_check(repo, base, left_out_steps).command, left_out


def checked_tree_fingerprint(repo, log):
    """The fingerprint (lib/reviewed_tree.py) of the repo's tree as the check left it, the log file left out, or
    None when the repo is no git work tree or git cannot fingerprint it (the result then carries no tree line)."""
    try:
        return reviewed_tree.work_tree_fingerprint(repo, log)
    except reviewed_tree.TreeFingerprintError as error:
        print(f"full_check: tree not fingerprinted: {error}", file=sys.stderr)
        return None


def print_result(result, details, left_out, tree=None, command=None):
    """The result lines: the result, the tree the check covered, the command run, each Expected red entry left out,
    the summary and the files the check touched."""
    print(f"full check: {result}")
    if tree:
        print(f"tree: {tree}")
    print(f"command: {command or 'none'}")
    if fault_note(result):
        print(f"note: {fault_note(result)}")
    for entry in left_out:
        print("expected red: " + expected_red.entry_text(entry))
    summary = summary_text(result, details["summaries"])
    if summary is not None:
        print("summary: " + summary)
    if details["changed"]:
        print("changed by the check: " + ", ".join(details["changed"]))
    if details["rewrote_edited"]:
        print("rewrote edited files: " + ", ".join(details["rewrote_edited"]))
    if details["created"]:
        print("created by the check: " + ", ".join(details["created"]))


def main(argv, source=suites_on_github.DEFAULT_SOURCE):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("--log", required=True)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--base", default=None)
    parser.add_argument("--plan")
    parser.add_argument("--phase")
    separator = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:separator])
    if UNFILLED_LOG_NAME.search(pathlib.Path(args.log).name):
        parser.error(f"--log name {pathlib.Path(args.log).name!r} holds an unfilled placeholder (`...`, `<` or `>`)")
    if bool(args.plan) != bool(args.phase):
        parser.error("--plan and --phase go together")

    declared = configured_check_command(args.repo, args.base)
    command_words = argv[separator + 1:]
    handed_command = shlex.join(command_words) if len(command_words) > 1 else "".join(command_words)
    if handed_command and handed_command != declared:
        note = f"full check: the handed command is not run; the declared check is: {declared or 'none'}"
        print(note, file=sys.stderr)

    try:
        phase_command, left_out = phase_check(args.repo, declared, args.plan, args.phase, args.base)
    except OSError as error:
        parser.error(f"--plan {args.plan}: {error.strerror}")

    setting = suites_on_github.read_setting(source)
    setting_skipped = suites_on_github.skips_check(setting, full_suite_runs_in_ci(args.repo), phase_command, args.repo)
    result, tail, details = run(args.repo, phase_command, args.log, args.timeout, base=args.base, left_out=left_out,
                                setting_skipped=setting_skipped)
    printed_command = None if setting_skipped else phase_command
    print_result(result, details, left_out, details["tree"], printed_command)

    if is_failure(result) or is_setup_fault_result(result):
        print(tail)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
