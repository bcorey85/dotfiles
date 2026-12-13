#!/usr/bin/env python3
"""plan_check.py: the write-time check of a plan file.

plan_check.py check [--final] <plan>   print each way the plan (a plan file, or a plan folder read through its plan
                                       file) does not hold; exit 1 when any, else 0. --final also fails a spec whose
                                       criteria file was never written. A folder with no plan file exits 1 naming
                                       the expected plan-file names. Each new unit's Reuse Map search is rerun
                                       (lib/reuse_searches.py). In a repo that tracks a glossary, a `spec.md` with no
                                       `## Domain Language` section fails, and so does a word ruling line (decision
                                       log or Plan Deviations) that does not parse (lib/domain_language.py).
plan_check.py owner <plan>             print who owns the criteria of the ticket beside the plan (a plan file or a
                                       plan folder) as JSON (owner, ticket, source, rule); with no ticket beside it,
                                       `plan` when the plan is an existing `plan.md` whose folder holds
                                       acceptance-criteria.md, else `user` (ticket null); exit 1 with the message when
                                       the ticket cannot be read, or when a plan folder holds neither a ticket
                                       nor a plan file (`spec.md`, `plan.md` or one `*-05-plan.md`).
"""

import json
import os
import pathlib
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / folder) for folder in ("code", "lib", "review")]
import domain_language
import expected_red
import full_check
import full_check_base
import plan_format
import reuse_searches
import script_utils
import standing_rulings
from plan_verification import verification_format_failure

USAGE = "usage: plan_check.py check [--final] <plan>\n       plan_check.py owner <plan>"


def expected_red_failure(plan_lines, plan_name, quality_check):
    # The message for Expected red lines that do not hold against the repo's Quality check, or None when all hold.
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


def domain_language_rows(plan_lines, plan_path):
    """The failure rows of the spec's `## Domain Language` section and of the plan's word rulings; [] in a repo that
    tracks no glossary."""
    plan = pathlib.Path(plan_path)
    if not domain_language.tracked_glossaries(plan_format.repo_root_for_plan(plan)):
        return []
    failure = domain_language.contract_section_failure(plan_lines, plan)
    rows = [failure] if failure else []
    for source in standing_rulings.ruling_sources(plan):
        _, failures = domain_language.word_rulings(source)
        rows.extend(failures)
    return rows


def check_plan(plan_lines, plan, plan_path, final):
    # Print each way the plan does not hold; True when any is a failure (warnings print but do not fail).
    for row in plan_format.plan_failure_rows(plan, plan_path):
        print(row)
    manual_failure = print_failure(plan_format.manual_format_failure(plan_lines, plan_path))
    # From a repo subdirectory the checks resolve against the repo root; outside a repo against the current directory.
    repo_dir = script_utils.repo_root(os.getcwd()) or pathlib.Path.cwd()
    verification_failure = print_failure(verification_format_failure(plan_lines, plan_path, repo_dir, plan["entries"]))
    quality_check = full_check.configured_check_command(repo_dir)
    red_failure = print_failure(expected_red_failure(plan_lines, plan_path, quality_check))
    for row in plan_format.plain_verification_item_warnings(plan_lines, plan_path):
        print(row)
    ac_failures = spec_ac_rows(pathlib.Path(plan_path))
    for row in ac_failures:
        print(row)
    search_failures = reuse_searches.search_failures(plan_lines, plan_path, repo_dir)
    for row in search_failures:
        print(row)
    domain_rows = domain_language_rows(plan_lines, plan_path)
    for row in domain_rows:
        print(row)
    criteria_failure = None
    if final:
        if not quality_check and not full_check.full_suite_runs_in_ci(repo_dir):
            print(f"{plan_path}: warning: no full check resolves in {repo_dir}. {full_check_base.NO_CHECK_REMEDY}")
        criteria_failure = print_failure(plan_format.missing_criteria_failure(pathlib.Path(plan_path)))
    return bool(
        plan["failures"]
        or manual_failure
        or verification_failure
        or red_failure
        or ac_failures
        or search_failures
        or domain_rows
        or criteria_failure
    )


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
        plan_lines = plan_file.read_text().splitlines()
    except OSError as error:
        print(f"{error.filename or path_args[0]}: {error.strerror}")
        sys.exit(1)
    except plan_format.PlanFormatError as error:
        print(error)
        sys.exit(1)
    plan_path = str(plan_file)

    plan = plan_format.parse_plan_with_closing_phases(plan_lines)

    sys.exit(1 if check_plan(plan_lines, plan, plan_path, final) else 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    main(sys.argv[1:])
