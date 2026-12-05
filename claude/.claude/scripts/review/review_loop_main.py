"""review_loop_main.py: the entry of the scripted review loop: the request, the loop's build, the run, the packet and
the exit code. review_loop_script.py holds the graph and the module doc, and calls `main` when it runs as a script."""

import argparse
import contextlib
import os
import pathlib
import signal
import sys
import typing

import check_parts
import full_check
import full_check_gate
import handback
import handback_store
import plan_format
import review_loop_partial_fix
import review_loop_script
import review_scope_names
import script_utils
import session_registry
from finding_record import parse_finding
from review_loop_calls import CALLS, LIVE_CHILDREN, PARENT_SESSION, now
from review_loop_named_tests import NamedTestRemovedError
from review_loop_outside_writes import OutsideWriteError
from review_loop_packet import crash_outcome, packet_message, write_handback_rows, write_usage_row
from review_loop_pass_checks import ChangeRemovedError, LaterPhaseEditError
from review_loop_plan import ChangeUnderReview
from review_loop_prompt_file import (
    BASE_KEY,
    CI_GATE_KEY,
    CODER_MODEL_KEY,
    FILES_KEY,
    GIVEN_BASE_KEY,
    NO_REVIEW_KEY,
    PLAN_KEY,
    REVIEWER_MODEL_KEY,
    REVIEWERS_HEADLESS,
    REVIEWERS_MAIN,
    RULED_OUT_FILES_KEY,
    SESSION_RULED_HEADER_KEY,
    USER_RULED_AT_KEY,
    USER_RULED_HEADER_KEY,
    YES,
    header_adopted,
    header_fix_rounds,
    header_iter,
    header_list,
    header_post_cap_passes,
    header_ruled,
    header_run_notes,
    header_skipped_gates,
    read_findings,
    read_prompt,
    reviewer_brief,
    script_run_dir,
)
from review_loop_ruled import adopted_rulings, rejected_ask_questions, rejected_ask_records
from review_loop_ruling_check import RulingBrokenError, RulingCheckFaultError
from review_loop_scoped_tests import test_commands_of
from review_loop_script import (
    ROUND_BUDGET,
    SKILLS,
    CoderFailedError,
    LoopRun,
    TelemetryRun,
    first_pass,
    log_call,
    walk,
    write_telemetry,
)
from review_loop_stray_files import StrayFileError


class LoopRequest(typing.NamedTuple):
    """What one run of the loop is given: the repo, the state folder, the caller's prompt file and its settings."""

    repo: str
    out: pathlib.Path
    session: str
    header: dict
    handoff: str
    progress: dict
    gate_commands: typing.Sequence = ()
    reviewers: str = REVIEWERS_HEADLESS
    gates_every_run: bool = False


def telemetry_scope_fields(header, caller):
    """The scope, and the phase of a code run whose header has one, that every run row, finding row and kept ask of
    this run carries. A run of another caller is branch-exit when its header has a base, standalone when it has not."""
    if caller != "code":
        if header.get(BASE_KEY):
            return {"scope": review_scope_names.SCOPE_BRANCH_EXIT}
        return {"scope": review_scope_names.SCOPE_STANDALONE}
    if header.get("phase"):
        return {"scope": handback.SCOPE_PHASE, "phase": header["phase"]}
    return {"scope": handback.SCOPE_PHASE}


def later_phase_files(header):
    """The set of files the plan gives to a later phase, from the prompt header's comma-separated list."""
    listed = header.get("later-phase files", "")
    names = listed.split(", ")
    return set(filter(None, names))


def default_check_could_not_run(session, repo):
    """True when the session's last hand-back for this repo stopped as a setup fault, or its full check was an
    environment gap or was itself an overridden run: the configured full check could not run here, so a `--test`
    command given now stands in for it. A previous hand-back that does not parse is not one of these."""
    previous = handback_store.latest_for_repo(session, repo)["handback"]
    if not previous:
        return False
    if previous.get("status") == handback.SETUP_FAULT_STATUS:
        return True
    if previous.get("status") == handback.INVALID_STATUS:
        return False
    try:
        packet = handback.load(previous["message"])
    except handback.PacketError:
        return False
    return packet["check_overridden"] or full_check.is_environment_gap_result(packet["full_check"])


def build_loop(request):
    """The LoopRun for one request, with the settings its prompt header gives. Returns (loop, check_command)."""
    header, handoff, repo = request.header, request.handoff, request.repo
    brief = reviewer_brief(header, handoff, repo)
    gate_env = plan_format.gate_env_words_in(handoff)
    loop = LoopRun(repo, request.out, brief, gate_env, request.progress, header.get(PLAN_KEY, ""))
    loop.reviewers = request.reviewers
    loop.later_phase_files = later_phase_files(header)
    loop.guidance = header.get("guidance", "")
    loop.run_notes = header_run_notes(header)
    loop.resolved_texts = plan_format.resolved_plan_texts(handoff)
    loop.change = ChangeUnderReview(repo)
    loop.rejected_asks = rejected_ask_records(request.session, repo)
    loop.rejected_questions = rejected_ask_questions(request.session, repo)

    log_call(repo, [str(SKILLS / "review-scope"), f"caller={header.get('caller', 'code')}"])
    found_command = full_check.configured_check_command(repo)
    test_commands = test_commands_of(request.gate_commands)
    loop.check_overridden = bool(test_commands) and request.gates_every_run and default_check_could_not_run(
        request.session, repo)
    if loop.check_overridden:
        test_parts = [(f"test-{index}", [command]) for index, command in enumerate(test_commands, 1)]
        found_command = check_parts.join_parts(test_parts)
    plan = header.get(PLAN_KEY)
    plan_on_disk = plan if plan and (pathlib.Path(repo) / plan).is_file() else None
    loop.plan_on_disk, loop.phase = plan_on_disk, header.get("phase")
    check_command, loop.expected_red = full_check.phase_check(repo, found_command, plan_on_disk, loop.phase)
    if plan_on_disk:
        plan_lines = (pathlib.Path(repo) / plan_on_disk).read_text().splitlines()
        loop.test_strategy = plan_format.test_strategy_section(plan_lines)

    loop.gates_every_run = request.gates_every_run
    loop.gate_commands = list(request.gate_commands)
    loop.reviewer_model = header.get(REVIEWER_MODEL_KEY, "")
    loop.coder_model = header.get(CODER_MODEL_KEY, "")
    loop.ci_run = header.get(CI_GATE_KEY, "")
    loop.skipped_gates = tuple(header_skipped_gates(header))
    loop.review_base = header.get(BASE_KEY, "")
    loop.given_base = header.get(GIVEN_BASE_KEY, "")
    loop.only_files = header_list(header, FILES_KEY)
    loop.ruled_out = set(header_list(header, RULED_OUT_FILES_KEY))
    loop.iter_count = min(header_iter(header), ROUND_BUDGET - 1)
    request.progress["iter"] = loop.iter_count
    loop.fix_rounds = min(header_fix_rounds(header), ROUND_BUDGET)
    loop.post_cap_passes = tuple(header_post_cap_passes(header))
    return loop, check_command


def tally_actioned(loop):
    """Sets the metrics tallies of fixed and skipped findings from the run rows and the findings fixed outside them."""
    every_actioned = []
    for row in loop.run_rows:
        every_actioned += [finding["actioned"] for finding in row["findings"]]
    loop.tallies["fixed"] = every_actioned.count("fixed") + loop.check_fixed
    loop.tallies["skipped_fp"] = every_actioned.count("skipped_fp") + loop.given_skipped


# The running loop and its repo, so the stop signal can save the record held only in memory.
RUNNING = {"loop": None, "repo": None}


def save_pending_record(repo, pending, in_flight):
    """Saves the partial-fix record. A save failure is printed to stderr; it is raised only when no other exception
    is in flight, so it never replaces the real crash cause."""
    try:
        review_loop_partial_fix.save_pending(repo, pending, now())
    except OSError as error:
        print(f"review-loop-script: could not save the partial-fix record: {error}", file=sys.stderr)
        if not in_flight:
            raise


def _index_snapshot(repo):
    """Read-only snapshot of staged index entries (`git diff --cached --raw -z`), or None outside a git repo."""
    try:
        done = script_utils.run_git(repo, "diff", "--cached", "--raw", "-z", timeout=10)
    except (OSError, Exception):
        return None
    return done.stdout if done.returncode == 0 else None


def run_loop(request):
    """Walks the graph. Returns the outcome mapping. `request.progress` holds what a crash still reports: iter, fixed
    and files_touched, updated in place as the loop goes. `request.reviewers` says who runs the reviewers."""
    holder_refusal = session_registry.checkout_holder_refusal(request.repo, request.session, "review-loop-script")
    if holder_refusal is not None:
        raise RuntimeError(holder_refusal)
    header = request.header
    structure_pass_skipped = header.get("structure-pass") == "skip"
    run_scope = telemetry_scope_fields(header, header.get("caller", "code"))
    scope_fields = [f"{key}={value}" for key, value in run_scope.items()]
    run_identity = {"lane": header["lane"], **run_scope}
    loop, check_command = build_loop(request)
    initial_index = _index_snapshot(request.repo)
    RUNNING.update(loop=loop, repo=request.repo)
    try:
        header_findings = read_findings(header)
        saved = review_loop_partial_fix.saved_findings(request.repo)
        loop.saved_record_texts = saved
        carried = review_loop_partial_fix.saved_findings_not_in_header(saved, header_findings)
        # Carried findings add a fix-first pass but never cost the run its structure pass.
        structure_pass_skipped = structure_pass_skipped or bool(header_findings)
        findings = [*header_findings, *carried]
        loop.user_ruled = header_ruled(header, header_findings, USER_RULED_HEADER_KEY)
        loop.user_ruled_at = header.get(USER_RULED_AT_KEY, "")
        loop.adopted = adopted_rulings(header_adopted(header, header_findings))
        loop.session_id = request.session
        loop.row_identity = run_identity
        loop.session_ruled = header_ruled(header, header_findings, SESSION_RULED_HEADER_KEY)
        loop.resume_approval_asks([parse_finding(text) for text in findings])
        first_pass(loop, findings, header.get(NO_REVIEW_KEY) == YES, structure_pass_skipped)
        walk(loop, check_command, request.gate_commands)
        final_index = _index_snapshot(request.repo)
        if initial_index is not None and final_index is not None and final_index != initial_index:
            loop.stop("critical-blocker", [
                "the git index changed during the review loop; review-loop steps must never stage files "
                "(inspect `git diff --cached --name-status`)"
            ])
    except (LaterPhaseEditError, CoderFailedError, NamedTestRemovedError, RulingBrokenError,
            RulingCheckFaultError, StrayFileError, OutsideWriteError) as error:
        loop.stop("critical-blocker", [str(error)])
    except ChangeRemovedError as error:
        loop.stop(handback.FIX_REMOVED_CHANGE, [str(error)])
    except plan_format.PlanFormatError as error:
        # The message names the plan file, the line and the expected form of the standing ruling.
        loop.stop("critical-blocker", [f"the plan's standing ruling does not parse: {error}"])
    except review_loop_partial_fix.SavedRecordError as error:
        # The message names the saved record's file to delete.
        loop.stop("critical-blocker", [str(error)])
    finally:
        # One write per run, even when an unlisted error ends it: a pass that died or settled the saved record only
        # sets what the file is to hold.
        save_pending_record(request.repo, loop.pending_record, in_flight=sys.exc_info()[0] is not None)

    if request.gates_every_run and loop.status != "converged" and not loop.scoped_tests:
        loop.scoped_tests = full_check.SCOPED_NOT_RUN_STOPPED.format(status=loop.status)
    tally_actioned(loop)
    run = TelemetryRun(request.session, header["lane"], scope_fields, loop.iter_count, loop.tallies, loop.run_rows,
                       request.out)
    ask_ids, ask_rows = write_telemetry(request.repo, run)
    outcome = loop.outcome(ask_ids, ask_rows)
    outcome["row_identity"] = run_identity
    return outcome


def stop_on_sigterm(_signal_number, _frame):
    """The stop signal of a caller stopping the loop: kill the process group of every claude call
    that is running and remove the base run's worktree, then exit without a packet."""
    for pid in list(LIVE_CHILDREN):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)
    full_check_gate.remove_live_base_trees()
    if RUNNING["loop"] is not None:
        save_pending_record(RUNNING["repo"], RUNNING["loop"].pending_record, in_flight=True)
    os._exit(128 + signal.SIGTERM)


def parse_review_loop_arguments(argv):
    parser = argparse.ArgumentParser(description=review_loop_script.__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--agent-id", required=True)
    parser.add_argument("--prompt-file", required=True)
    parser.add_argument("--gate-command", action="append", default=[])
    parser.add_argument("--reviewers", choices=(REVIEWERS_HEADLESS, REVIEWERS_MAIN), default=REVIEWERS_HEADLESS)
    parser.add_argument("--gates-every-run", action="store_true")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_review_loop_arguments(argv)
    signal.signal(signal.SIGTERM, stop_on_sigterm)
    PARENT_SESSION["label"] = session_registry.session_display_name(args.session) or f"session {args.session}"
    repo = str(pathlib.Path(args.repo).resolve())
    out = script_run_dir(args.state_dir, args.agent_id)
    out.mkdir(parents=True, exist_ok=True)
    started = now()
    progress = {"iter": 0, "fixed": [], "files_touched": set()}

    exit_code = 0
    outcome = None
    try:
        header, handoff = read_prompt(args.prompt_file)
        request = LoopRequest(repo, out, args.session, header, handoff, progress, args.gate_command, args.reviewers,
                              args.gates_every_run)
        outcome = run_loop(request)
        message = packet_message(outcome)
        handback.load(message)
    except handback.PacketError as error:
        problems = "; ".join(error.problems)
        print(f"review-loop-script: the packet does not parse: {problems}", file=sys.stderr)
        reason = f"the review loop packet failed validation ({problems}); call log: {out / 'calls.jsonl'}"
        outcome = {**crash_outcome(progress, reason), "ask_rows": outcome["ask_rows"]}
        message = packet_message(outcome)
        exit_code = 1
    except Exception as error:
        print(f"review-loop-script: {type(error).__name__}: {error}", file=sys.stderr)
        reason = script_utils.one_line(f"the review loop script failed with {type(error).__name__}: {error}; "
                                       f"call log: {out / 'calls.jsonl'}", limit=None)
        outcome = crash_outcome(progress, reason)
        message = packet_message(outcome)
        exit_code = 1

    status = handback.load(message)["status"]
    write_handback_rows(args, message, status, outcome["ask_rows"], outcome["unreviewed_fix"])
    script_utils.write_text_atomically(out / "packet.txt", message + "\n")
    write_usage_row(repo, started, CALLS)
    print(message)
    return exit_code
