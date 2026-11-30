#!/usr/bin/env python3
"""plan_check.py: the write-time check of a plan file.

  plan_check.py check [--final] <plan>   print each way the plan (a plan file, or a plan folder read through its plan
                                         file) does not hold; exit 1 when any, else 0. --final also fails a spec whose
                                         criteria file was never written. A folder with no plan file exits 1 naming
                                         the expected plan-file names.
  plan_check.py owner <plan>             print who owns the criteria of the ticket beside the plan (a plan file or a
                                         plan folder) as JSON (owner, ticket, source, rule); with no ticket beside it,
                                         `plan` when the plan is an existing `plan.md` whose folder holds
                                         acceptance-criteria.md, else `user` (ticket null); exit 1 with the message when
                                         the ticket cannot be read, or when a plan folder holds neither a ticket
                                         nor a plan file (`spec.md`, `plan.md` or one `*-05-plan.md`).

`check` also reads the plan's base tree (plan_base.py): each check in TREE_CHECKS gets the plan lines, the parsed
plan, the plan path and one PlanBase, and returns CheckRows. Their failures print, then their not-read lines (each
printed once), after every other row, and a failure exits 1. A plan with a phase-structure failure skips them. A repo
with no item for a check is never read.
"""
import json
import os
import pathlib
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / folder) for folder in ("code", "lib", "review")]
import expected_red
import full_check
import plan_ban_check
import plan_base
import plan_format
import plan_importer_check
import plan_named_path_check
import script_utils
import standing_rulings
from plan_verification import verification_format_failure

USAGE = "usage: plan_check.py check [--final] <plan>\n       plan_check.py owner <plan>"
# Each check is (plan_lines, plan, plan_path, base) -> CheckRows.
TREE_CHECKS = (plan_ban_check.ban_rows, plan_named_path_check.named_path_rows, plan_importer_check.importer_rows)


def expected_red_failure(plan_lines, plan_name, repo_dir):
    # The message for Expected red lines that do not hold against the repo's Quality check, or None when all hold.
    quality_check = full_check.configured_check_command(repo_dir)
    rows = expected_red.failure_rows(plan_lines, quality_check, plan_name)
    if not rows:
        return None
    return "The plan's Expected red lines do not hold. Fix each line:\n" + "\n".join(rows)


def print_failure(failure):
    # Print one failure message, if any, and give it back so the caller can count it.
    if failure:
        print(failure)
    return failure


def spec_ac_rows(plan_path):
    """The AC failure rows of the spec, read with its standing rulings. A standing ruling line that does not parse is
    one failure row."""
    try:
        rewords_ruled = standing_rulings.reword_ruling(plan_path) is not None
    except plan_format.PlanFormatError as error:
        return [str(error)]
    return plan_format.spec_ac_failures(plan_path, rewords_ruled)


def tree_check_failed(plan_lines, plan, plan_path, repo_dir):
    # Print the failures of every tree check, then their not-read lines, each once. True when any check failed.
    base = plan_base.PlanBase(repo_dir, plan_path)
    failures = []
    not_read = []
    for check in TREE_CHECKS:
        rows = check(plan_lines, plan, plan_path, base)
        failures.extend(rows.failures)
        not_read.extend(rows.not_read)
    for row in (*dict.fromkeys(failures), *dict.fromkeys(not_read)):
        print(row)
    return bool(failures)


def check_plan(plan_lines, plan, plan_path, final):
    # Print each way the plan does not hold; True when any is a failure (warnings print but do not fail).
    for row in plan_format.plan_failure_rows(plan, plan_path):
        print(row)
    manual_failure = print_failure(plan_format.manual_format_failure(plan_lines, plan_path))
    # From a repo subdirectory the checks resolve against the repo root; outside a repo against the current directory.
    repo_dir = script_utils.repo_root(os.getcwd()) or pathlib.Path.cwd()
    verification_failure = print_failure(verification_format_failure(plan_lines, plan_path, repo_dir, plan["entries"]))
    red_failure = print_failure(expected_red_failure(plan_lines, plan_path, repo_dir))
    for row in plan_format.plain_verification_item_warnings(plan_lines, plan_path):
        print(row)
    ac_failures = spec_ac_rows(pathlib.Path(plan_path))
    for row in ac_failures:
        print(row)
    criteria_failure = None
    if final:
        criteria_failure = print_failure(plan_format.missing_criteria_failure(pathlib.Path(plan_path)))
    tree_failure = False
    if not plan["failures"]:
        tree_failure = tree_check_failed(plan_lines, plan, plan_path, repo_dir)
    return bool(plan["failures"] or manual_failure or verification_failure or red_failure or ac_failures
                or criteria_failure or tree_failure)


def print_owner(path_args):
    if len(path_args) != 1:
        sys.exit(USAGE)
    try:
        owner = plan_format.plan_criteria_owner(pathlib.Path(path_args[0]))
    except plan_format.PlanFormatError as error:
        print(error)
        sys.exit(1)
    print(json.dumps(owner))


def main(args):
    if script_utils.help_requested(args):
        return print(USAGE)

    if args[0] == "owner":
        return print_owner(args[1:])

    final = args[1:2] == ["--final"] and args[0:1] == ["check"]
    path_args = args[2:] if final else args[1:]
    if not path_args or args[0] != "check":
        sys.exit(USAGE)
    try:
        plan_file = plan_format.plan_file_of(path_args[0])
    except plan_format.PlanFormatError as error:
        print(error)
        sys.exit(1)
    plan_path = str(plan_file)

    plan_lines = plan_file.read_text().splitlines()
    plan = plan_format.parse_plan_with_closing_phases(plan_lines)

    sys.exit(1 if check_plan(plan_lines, plan, plan_path, final) else 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    main(sys.argv[1:])
