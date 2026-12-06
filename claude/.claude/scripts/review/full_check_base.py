"""Base constants, check-command discovery, and command resolution helpers for review/full_check.py."""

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

import collections
import configparser
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]

import check_parts
import local_check
import script_utils
from linked_installs import VENV_FOLDERS
from toml_file import read_toml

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


