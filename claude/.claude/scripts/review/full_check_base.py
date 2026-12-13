"""Base constants, check-command discovery, and command resolution helpers for review/full_check.py."""

import collections
import configparser
import pathlib
import posixpath
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]

import check_parts
import full_check_receipt
import local_check
import script_utils
from ansi_text import strip_ansi
from check_output import FAILING_TEST_LINE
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
CHECK_COMMAND_ERROR_PREFIX = "not run (check-command error: "
ENVIRONMENT_GAP_PREFIX = "not run (environment gap: "
NOT_RUN_CI = full_check_receipt.NOT_RUN_CI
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
# The setting skipped the check, and the lint of the changed files, which still runs, failed.
FAILED_LINT_SETTING_SKIPPED = "failed (lint of the changed files; the suites-on-GitHub setting skipped the rest)"
# The repo's files give a check, but the changed paths touch none of its parts: nothing to run, nothing missing.
NOT_RUN_NO_PART = "not run (the change touches no part of the discovered check)"
NOT_RUN_WRONG_PART_PREFIX = "not run (the check covers "
NO_CHECK_REMEDY = "Add the line `Quality check (<repo name>): `<command>`` to your machine-local CLAUDE.local.md."
NO_CHECK_NOTE = (
    "no full check ran: no local entry, no CLAUDE.md `Quality check:` line and no Makefile or package "
    f"check was found. {NO_CHECK_REMEDY}"
)
TIMEOUT_NOTE = (
    "the full check ran past its time limit and did not finish, so no full check result stands. "
    "Add a faster command as the line `Quality check (<repo name>): `<command>`` "
    "to your machine-local CLAUDE.local.md."
)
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
        detail = result[len("not run (") : -1]
        return (
            f"no full check ran for the changed code: {detail}. "
            "Update the Quality check entry or run its tests directly."
        )
    return FAULT_NOTES.get(result, "")


# Where the command came from, kept in the receipt's started row.
ResolvedCheck = collections.namedtuple("ResolvedCheck", "command source")
SOURCE_LOCAL = full_check_receipt.SOURCE_LOCAL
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
    """True when the machine-local CLAUDE.local.md holds the repo's `Full suite (<repo name>): CI` entry
    (lib/local_check.py). Else true when the repo's CLAUDE.md holds the line `Full suite: CI`: alone, as a list item,
    as a heading, in bold or in backticks, in any case, or when a heading names the full suite and the section under
    it names CI."""
    if local_check.local_full_suite_in_ci(repo):
        return True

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


def is_environment_gap_result(result):
    return result.startswith(ENVIRONMENT_GAP_PREFIX)


def is_setup_fault_result(result):
    return result.startswith(SETUP_FAULT)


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
        is_lint_error = (
            LINT_RULE_LINE.match(line)
            and index + 1 < len(plain_lines)
            and LINT_LOCATION_LINE.match(plain_lines[index + 1])
        )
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
        path = path[len(repo_root) + 1 :]
    wanted = posixpath.normpath(path).strip("/")

    base_listing = script_utils.git_output(repo, "ls-tree", "-r", "--name-only", base)
    if base_listing is None:
        return False

    for name in base_listing.splitlines():
        rooted = "/" + name + "/"
        if f"/{wanted}/" in rooted:
            return True
    return False
