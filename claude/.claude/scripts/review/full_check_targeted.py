"""Targeted changed-path check runner for review/full_check.py."""

import pathlib
import shutil
import sys
import tempfile
import time

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]

import bash_ast
import check_scope
import expected_red
import full_check_receipt
import gate_env
import github_run
import launched_command
import script_utils
import suites_on_github
from full_check_base import (
    CHECK_COMMAND_ERROR_PREFIX,
    CHECK_ONLY_PASSED,
    NOT_RUN_TIMEOUT,
    PASSED,
    full_suite_runs_in_ci,
    is_environment_gap_result,
    is_setup_fault_result,
)


def targeted_phase_steps(repo, commands, plan, phase):
    if not plan:
        return commands, []
    lines = (repo / plan).read_text().splitlines()
    kept, left_out = [], []
    for command in commands:
        step, excluded = expected_red.check_for_phase(command, lines, phase)
        if step:
            kept.append(step)
        left_out.extend(entry for entry in excluded if entry not in left_out)
    return kept, left_out


def targeted_exit(result):
    if result in (PASSED, CHECK_ONLY_PASSED):
        return 0
    if (
        is_setup_fault_result(result)
        or is_environment_gap_result(result)
        or result.startswith(CHECK_COMMAND_ERROR_PREFIX)
    ):
        return 2
    return 1


def targeted_setup_failed(check):
    if check["exit_code"] != 2:
        return False
    parsed = bash_ast.read_command(check["cmd"])
    if not parsed.readable:
        return False
    return any(
        pathlib.Path(word).name == "full_check.py" and "--targeted" in words
        for statement in parsed.statements
        for words in (launched_command.command_after_wrappers(list(statement.all_words)),)
        for word in words[:2]
    )


def local_targeted_commands(repo, commands, source):
    setting = suites_on_github.read_setting(source)
    workflow = repo / github_run.WORKFLOW_DIR / github_run.workflow_for(repo)
    in_ci = full_suite_runs_in_ci(repo)
    kept = []
    for command in commands:
        if suites_on_github.skips_check(setting, in_ci, command, repo, workflow.is_file()):
            print(f"targeted check: deferred to CI: {command}")
        else:
            kept.append(command)
    return kept


def run_targeted_steps(repo, commands, args, base, env, left_out, run_id, *, run_fn, print_result_fn, empty_details_fn):
    """Judge each command separately under one deadline and keep a single combined log."""
    deadline = time.monotonic() + args.timeout
    log = pathlib.Path(args.log).resolve()
    log.parent.mkdir(parents=True, exist_ok=True)
    tested = False
    tree = full_check_receipt.current_tree(repo, log)
    head = full_check_receipt.current_head(repo)
    git_dir = script_utils.git_path(repo, ".")
    with tempfile.NamedTemporaryFile(dir=git_dir) as scratch, log.open("wb") as output:
        for command in commands:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                print_result_fn(NOT_RUN_TIMEOUT, empty_details_fn(), left_out, command=command, label="targeted check")
                return 1
            result, tail, details = run_fn(repo, command, scratch.name, remaining, env=env, base=base, targeted=True)
            output.write(f"$ {command}\n".encode())
            with open(scratch.name, "rb") as step_log:
                shutil.copyfileobj(step_log, output)
            output.write(b"\n")
            print_result_fn(result, details, left_out, command=command, label="targeted check")
            status = targeted_exit(result)
            if status:
                print(tail)
                return status
            tested |= result == PASSED and check_scope.runs_tests(command)
            if (
                not tree
                or not head
                or full_check_receipt.current_tree(repo, log) != tree
                or full_check_receipt.current_head(repo) != head
            ):
                print("targeted check: the command changed the checked tree")
                return 1
    full_check_receipt.write_targeted_evidence(repo, run_id, log, tree, base, args.plan, args.phase, tested)
    return 0


def run_targeted(args, parser, source, *, run_fn, print_result_fn, empty_details_fn):
    """Run only commands derived for changed paths and never write a full-check receipt."""
    import gate_commands

    repo = pathlib.Path(args.repo).resolve()
    base = script_utils.git_output(repo, "rev-parse", "--verify", "--end-of-options", f"{args.base}^{{commit}}")
    if not base:
        parser.error("--targeted requires --base to name a commit")
    run_id = full_check_receipt.start_targeted_evidence(repo, base, args.plan, args.phase)
    try:
        env = gate_env.repo_check_env(repo, args.plan)
        commands = gate_commands.changed_gate_commands(repo, base, args.plan or gate_commands.NO_PLAN, args.phase, env)
        commands, left_out = targeted_phase_steps(repo, commands, args.plan, args.phase)
        commands = local_targeted_commands(repo, commands, source)
    except (OSError, ValueError) as error:
        parser.error(f"targeted check configuration ({args.plan or repo}): {error}")
    if not commands:
        print("targeted check: not run (no changed-path test or lint command resolved)")
        for entry in left_out:
            print("expected red: " + expected_red.entry_text(entry))
        tree = full_check_receipt.current_tree(repo, args.log)
        full_check_receipt.write_targeted_evidence(repo, run_id, args.log, tree, base, args.plan, args.phase, False)
        return 0
    for command in commands:
        parsed = bash_ast.read_command(command)
        if not parsed.readable or any(statement.operator not in {"", "&&"} for statement in parsed.statements):
            parser.error(f"targeted check steps must propagate failure with &&: {command}")
        step_words = [launched_command.command_after_wrappers(list(s.all_words)) for s in parsed.statements]
        if sum(check_scope.step_runs_tests(words) for words in step_words) > 1:
            parser.error(f"list each targeted test command separately: {command}")
    return run_targeted_steps(
        repo,
        commands,
        args,
        base,
        env,
        left_out,
        run_id,
        run_fn=run_fn,
        print_result_fn=print_result_fn,
        empty_details_fn=empty_details_fn,
    )
