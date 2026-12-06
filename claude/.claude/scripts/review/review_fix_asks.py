"""review_fix_asks.py: `review_fix.py asks-done`. It logs one outcome row per ask, once; `--correct` logs one more row
for each corrected ask (review_fix_correct.py). When the user accepted or modified an ask, it writes those asks to a
findings file and prints the fix run that applies them (review_fix_run.py): the first run's launch flags plus `--fix`,
`--iter`, `--fix-rounds`, `--post-cap-passes` and `--detach`, so the loop's fix coder makes the change, a review round
covers it, and the converged hand-back earns review credit."""
import os
import sys
from typing import NamedTuple

import approval_restore
import handback_store
import plan_format
import review_asks
import ruling_relay
import script_utils
from approval_asks_store import (
    ApprovalAsksFileError,
    forget_ruled_approval_paths,
    read_held_changes,
    user_only_changes,
    write_held_changes,
)
from ask_outcome_words import HELD, USER_ONLY_KEY
from handback import PLAN_IMPACT_STATUS, is_plan_impact_ask
from held_asks import (
    held_every_ask,
    held_packet_id,
    held_summary_lines,
    keep_held_packet,
    kept_held_packet,
    refuse_misplaced_held,
    repeats_all_held_call,
    split_held,
)
from review_asks import ACCEPTED, APPLIED, MODIFIED, REJECTED  # noqa: F401
from review_fix_correct import command_correct_asks, correct_blocker
from review_fix_deciders import ask_deciders, uniform_deciders
from review_fix_findings_file import (
    accepted_finding_texts,
    ask_finding_lines,
    ask_finding_text,
    finding_ask_indexes,
    findings_file_holds,
    holds_accepted_asks,
    move_other_findings_aside,
    packets_finding_lines,
    stored_finding_lines,
)
from review_fix_run import (
    LAUNCH_COMMAND,  # noqa: F401
    NO_LAUNCH_RECORD_ACTION,  # noqa: F401
    OTHER_FINDINGS_TEXT,  # noqa: F401
    PRINTED_RUN_LINE,
    REPLACED_RUN_LINE,
    STALE_RUN_FOLDER_FINDINGS_REMOVED,  # noqa: F401
    active_held_packet,
    answer_of,
    answered_held_packet,
    is_accepted_plan_impact,
    keep_answered_held_packet,
    missing_packet_repo_reason,  # noqa: F401
    outcome_failure_line,
    packet_repo,  # noqa: F401
    pair_packets,
    print_fix_run,
    read_outcomes,
    record_last_ruled,
    refuse_damaged_approval_paths,
    refuse_pending_run_conflict,
    refuse_session_on_user_only,
    relaunch_line,  # noqa: F401
    remove_stale_findings_lines,
    repo_for_outcomes,
    required_packet_repo,
    ruled_numbers,  # noqa: F401
    run_was_replaced,
    verified_fix_relay,
    write_unprinted_fix_run,
)
from review_fix_state import (
    ADD_DEVIATIONS_LINE,
    ASK_FINDINGS_NAME,  # noqa: F401
    ASK_LOGGER,
    ASKS_DECIDED_BY_KEY,
    ASKS_LAUNCHED_KEY,
    PENDING_LAUNCH_KEY,
    UsageError,
    current_packet_ruled_last,
    has_unanswered_asks,
    load_fix_state,
    print_action,
    record_packet_asks_logged,
    save_fix_state,
    state_lock,
)
from review_loop_findings import criteria_covered, plan_item_criteria_ids
from script_utils import one_line

NEW_FINDING_ID = "new-finding-id"
CORRECT_FLAG = "--correct"
NO_ASKS_WAITING_TEXT = "no asks are waiting. `asks-done` follows a packet that carried ask[] entries."


class LoggedOutcomes(NamedTuple):
    """What one asks-done call logged: the ask counts (plan-impact asks skipped, outcomes logged under a new
    finding_id), the failure lines, and the indexes of the asks this call added to asks_logged."""
    ask_counts: dict
    failures: list
    new_indexes: list


def log_fix_ask_outcomes(state, asks, outcomes, decided_by):
    """The LoggedOutcomes of this call. An ask that is logged or skipped joins asks_logged and is never tried
    again."""
    logged = state.setdefault("asks_logged", [])
    ask_counts = {PLAN_IMPACT_STATUS: 0, NEW_FINDING_ID: 0}
    failures = []
    new_indexes = []
    for index, (item, outcome) in enumerate(zip(asks, outcomes, strict=True)):
        if index in logged:
            continue

        outcome_row = review_asks.log_ask_outcome(ASK_LOGGER, state, item, outcome, decided_by)
        if outcome_row is None:
            ask_counts[PLAN_IMPACT_STATUS] += 1
            logged.append(index)
            new_indexes.append(index)
            continue
        if outcome_row.code == 0:
            logged.append(index)
            new_indexes.append(index)
            # A minted id is kept so a later `--correct` row supersedes this one.
            item["finding_id"] = outcome_row.finding_id
            if outcome_row.new_finding_id_note:
                print(f"review-fix: {outcome_row.new_finding_id_note}", file=sys.stderr)
                ask_counts[NEW_FINDING_ID] += 1
            continue
        failures.append(outcome_failure_line(item, outcome_row))
    return LoggedOutcomes(ask_counts, failures, new_indexes)


def waiting_ask_packets(state):
    """The packets that hold unanswered asks: the current one, then the kept ones, oldest first."""
    waiting = []
    # A stage-asks state with every ask already logged is a retry that asks-done must still accept.
    if has_unanswered_asks(state) or (state.get("stage") == "asks" and state.get("asks")):
        waiting.append(state)
    waiting += [kept for kept in state.get("waiting_packets") or [] if has_unanswered_asks(kept)]
    return waiting


def waiting_packet_lines(waiting):
    lines = []
    for packet_state in waiting:
        asks = packet_state["asks"]
        first = asks[0]
        lines.append(f"- {packet_state['packet_id']}: {len(asks)} ask(s); first: "
                     f"{first.get('file_line') or 'no file:line'} {one_line(first['question'], 120)}")
    return lines


def choose_asks_packet(waiting, packet_id):
    """The one waiting packet the outcomes belong to. Refuses when several wait and none is named."""
    if packet_id is None and len(waiting) == 1:
        return waiting[0]
    if packet_id is None:
        raise UsageError("more than one packet holds unanswered asks. Rerun asks-done with --packet <packet_id> for "
                         "the one you answer:\n" + "\n".join(waiting_packet_lines(waiting)))
    for packet_state in waiting:
        if packet_state["packet_id"] == packet_id:
            return packet_state
    raise UsageError(f"--packet {packet_id!r} is not a packet with unanswered asks. Waiting:\n"
                     + "\n".join(waiting_packet_lines(waiting)))


class AsksDoneOptions(NamedTuple):
    """The parsed words of an asks-done call."""
    outcome_words: list
    decided_by: str
    packet_id: str | None
    correct: bool
    relay: ruling_relay.RelayRequest | None


def asks_done_options(argv):
    """The AsksDoneOptions of an asks-done call."""
    outcome_words, decided_by = script_utils.pop_option(argv, "--by")
    if decided_by is None:
        raise UsageError("asks-done needs --by: `--by user` when the user gave the answer, `--by session` when "
                         "the session ruled on the asks itself.")
    if not plan_format.is_ruling_by(decided_by):
        raise UsageError(f"asks-done --by needs user or session, not {decided_by!r}")
    try:
        outcome_words, relay = ruling_relay.pop_relay_options(outcome_words)
        ruling_relay.refuse_relay_without_user(relay, decided_by)
    except ruling_relay.RelayRefusedError as error:
        raise UsageError(f"{ruling_relay.relay_refusal_line(error)}. Nothing was logged.") from error

    outcome_words, packet_id = script_utils.pop_option(outcome_words, "--packet")
    if packet_id == "":
        raise UsageError("asks-done --packet needs a packet_id")
    correct = CORRECT_FLAG in outcome_words
    outcome_words = [word for word in outcome_words if word != CORRECT_FLAG]
    return AsksDoneOptions(outcome_words, decided_by, packet_id, correct, relay)


def record_unrecorded_relay(target, relayed, repo, new_indexes):
    """Stores the relayed ruling for the user-only asks of the packet `target` that this call logged (`new_indexes`)
    and that no earlier call recorded: an ask an earlier call logged with no relay is never credited to a later
    relay, a retry after a logging failure adds each finding once, and a failed ordinary ask does not hold the
    logged user-only asks back."""
    if relayed is None:
        return
    recorded = target.setdefault("asks_relay_recorded", [])
    logged_asks = [target["asks"][index] for index in new_indexes]
    fresh_asks = [item for item in logged_asks
                  if item.get(USER_ONLY_KEY) and item.get("finding_id") not in recorded]
    if not fresh_asks:
        return
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    ruling_relay.record_relay(session_id, repo, relayed, fresh_asks)
    recorded.extend(item.get("finding_id") for item in fresh_asks)


def findings_covered_by_impact(state, impact_text):
    """The accepted finding texts of the packet in `state` whose criterion ids the ruled plan impact `impact_text`
    covers, so a ruling on the impact also settles those findings in a later fix run. [] when the packet holds no
    answered asks."""
    asks = state.get("asks") or []
    outcomes = state.get("ask_outcomes") or []
    notes = state.get("ask_notes") or []
    if not asks or len(outcomes) != len(asks) or len(notes) != len(asks):
        return []
    texts = accepted_finding_texts(asks, outcomes, notes, ask_deciders(state))
    covered = []
    for text in texts:
        criteria_ids = plan_item_criteria_ids(text)
        if criteria_covered(criteria_ids, [impact_text]):
            covered.append(text)
    return covered


def accepted_ask_deviation_lines(asks, outcomes, notes, decided_by):
    """The `## Plan Deviations` entry lines for each accepted or modified plan-impact ask: the ask's proposed change
    is the disagreement; a modified ask's note is the ruling."""
    owner = plan_format.ruling_owner(".", decided_by)
    ruled_at = plan_format.ruled_at_now()
    choice = plan_format.DECISION_WORDS[plan_format.ADOPT_DECISION]
    lines = []
    for item, outcome, note in zip(asks, outcomes, notes, strict=True):
        if not is_accepted_plan_impact(item, outcome):
            continue
        change = one_line(item["change"], None)
        ruling = note if outcome == MODIFIED else "Adopted the proposed plan change."
        lines += plan_format.ruling_deviation(None, choice, owner, ruled_at, ruling, change)
    return lines


def record_accepted_plan_impacts(asks, outcomes, repo):
    """Records each accepted or modified plan-impact ask in the hand-back store as a ruled impact, so a later fix run
    of this repo leaves a finding on it out. The recorded text joins the question, which opens with the plan-impact
    mark, and the change, so it carries the `acceptance_criteria:` line wherever the ask put it; a later finding is
    matched on that line."""
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    for item, outcome in zip(asks, outcomes, strict=True):
        if not is_accepted_plan_impact(item, outcome):
            continue
        question = one_line(item["question"], None)
        change = one_line(item["change"], None)
        handback_store.record_ruled_impact(session_id, f"{question} — change: {change}", repo,
                                           finding_text=ask_finding_text(item))


def record_ruled_asks_once(target, asks, outcomes, repo):
    """Records the packet's rejected asks once, and drops its ruled approval asks from the saved approval paths: a
    retry after a logging failure does neither again."""
    if target.get("asks_rejections_recorded"):
        return
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    review_asks.record_rejected_asks([session_id], repo, asks, outcomes)
    # A ruled approval ask leaves the saved paths, so a resumed review loop does not file it again.
    forget_ruled_approval_paths(repo, asks)
    target["asks_rejections_recorded"] = True


def summary_line(target, asks, ask_counts, decided_by, failures, held=False, retryable=True):
    rows_logged = sum(1 for index in target["asks_logged"] if not is_plan_impact_ask(asks[index]))
    summary = f"Logged {rows_logged} of {len(asks)} ask outcome row(s)."
    if decided_by == plan_format.SESSION_RULING and asks:
        summary += " The session ruled, not the user."
    elif not asks and held:
        summary += " Nothing was ruled."
    if ask_counts[PLAN_IMPACT_STATUS]:
        summary += f" {ask_counts[PLAN_IMPACT_STATUS]} plan-impact ask(s) are not logged as findings."
    if ask_counts[NEW_FINDING_ID]:
        summary += (f" {ask_counts[NEW_FINDING_ID]} ask(s) without a valid finding_id are logged under a new "
                    "finding_id.")
    if failures:
        retry_advice = "run the same asks-done again to retry only these"
        if held and retryable:
            retry_advice = "retry only these with the call in the held line below"
        summary += f" Failures (mention, never block; {retry_advice}):"
    return summary


def unprinted_deviation_lines(target, asks, outcomes, notes, decided_by):
    """Returns the plan-deviation lines once per packet: a retry after a logging failure gets none."""
    if target.get("asks_deviations_printed"):
        return []
    deviation_lines = accepted_ask_deviation_lines(asks, outcomes, notes, decided_by)
    if deviation_lines:
        target["asks_deviations_printed"] = True
    return deviation_lines


def print_done_again(state, all_held_call, launch_line, retryable, target_packet=None):
    """A repeat asks-done of a finished call: every ask logged, or none when the call held every ask
    (`all_held_call`). For a call that logged outcomes, its `launch_line` is printed again: the first call may
    have been cut off before its launch line was run. A call that held every ask has no fix run and prints
    none. The held line is printed again too, as it gives the held packet's id and the user's call; it names a
    retry only when the repeated call is `retryable`, the current packet's own."""
    done_line = "The ask outcomes were already logged."
    if all_held_call:
        done_line = "The call held every ask; nothing was ruled."
    held_lines = []
    held_packet = kept_held_packet(state)
    if held_packet is not None:
        has_logged_outcomes = bool(state.get("ask_outcomes"))
        held_lines = held_summary_lines(held_packet, state["packet_id"], retryable=retryable,
                                        parent_has_plain_asks=has_logged_outcomes)
    if retryable and not all_held_call and not launch_line and holds_accepted_asks(state):
        return print_action("done", done_line, REPLACED_RUN_LINE, *held_lines)
    if all_held_call:
        return print_action("done", done_line, "Run nothing more.", *held_lines)
    if not launch_line:
        pending_line = state.get(PENDING_LAUNCH_KEY)
        active_held = active_held_packet(state)
        if pending_line and active_held is not None and active_held.get("asks_launch_line") == pending_line:
            return print_action("done", done_line, PRINTED_RUN_LINE, pending_line, *held_lines)
        return print_action("done", done_line, "Run nothing more.", *held_lines)
    if run_was_replaced(state, held_packet, launch_line, retryable, target_packet=target_packet):
        return print_action("done", done_line, REPLACED_RUN_LINE, *held_lines)
    return print_action("done", done_line, PRINTED_RUN_LINE, launch_line, *held_lines)


def mark_packet_answered(state, target):
    """Records that every ask of target was logged: the state is done, or target leaves the waiting packets (the
    current packet's own held packet stays as its answered held packet)."""
    if target is state:
        state["stage"] = "done"
    else:
        state["waiting_packets"] = [kept for kept in state["waiting_packets"] if kept is not target]
        keep_answered_held_packet(state, target)
    record_last_ruled(state, target)


class HeldChanges(NamedTuple):
    """The approval changes of the held asks of one call, and the repo whose approval store holds them."""
    repo: str
    changes: list


class Answers(NamedTuple):
    """What an asks-done call answers: the packet, its outcome words and notes, who decided, the kept
    packet that holds the asks the call held (None when it held none) and the approval changes of those asks
    (None when it held none). After a hold, `target` and the outcomes cover the plain asks only."""
    target: dict
    outcomes: list
    notes: list
    decided_by: str
    held_packet: dict | None
    held_changes: HeldChanges | None


def held_approval_changes(target, held_asks):
    """The HeldChanges of `held_asks`, which the call writes once its state is saved (`command_asks_done`). Refuses
    (nothing is logged) when the repo's held-changes file is damaged, so the later write cannot fail."""
    packet_repo_path = required_packet_repo(target.get("relaunch_args") or [])
    try:
        read_held_changes(packet_repo_path)
    except ApprovalAsksFileError as error:
        raise UsageError(f"{error}. Nothing was logged.") from error
    return HeldChanges(packet_repo_path, user_only_changes(held_asks))


def read_answers(state, options, waiting):
    """The Answers of an asks-done call. Refuses a bad answer before anything is logged, and a retry that answers
    differently from the outcomes already logged. Those answers stay on the packet, as the logged rows and the
    findings file hold them, so `--correct` can tell which ask changed. A `held` ask leaves the packet for a new
    kept one once every check has passed."""
    target = choose_asks_packet(waiting, options.packet_id)
    asks = target["asks"]
    outcomes, notes = read_outcomes(options.outcome_words, asks, allow_held=True)
    refuse_misplaced_held(state, target, outcomes, options.decided_by)
    split = split_held(asks, outcomes, notes)
    # The held asks are not ruled: blank them, keeping their places, so the refusals skip them and name the
    # asks by their numbers in the stop's order.
    kept_places = [{} if outcome == HELD else item for item, outcome in zip(asks, outcomes, strict=True)]
    user_command = f"asks-done --by {plan_format.USER_RULING} ..."
    refuse_session_on_user_only(kept_places, options.decided_by, user_command, outcomes, holdable=True)
    review_asks.refuse_conditional_changes(kept_places, outcomes, "asks-done ...")
    review_asks.refuse_unlocated_changes(kept_places, outcomes, notes, "asks-done ...")
    refuse_changed_retry(state, target, split.plain_outcomes, split.plain_notes, correctable=False)

    held_packet = None
    held_changes = None
    if split.held_asks:
        held_changes = held_approval_changes(target, split.held_asks)
        target["asks"] = split.plain_asks
        held_packet = keep_held_packet(state, target, split.held_asks)
    target.setdefault("ask_outcomes", split.plain_outcomes)
    target.setdefault("ask_notes", split.plain_notes)
    return Answers(target, split.plain_outcomes, split.plain_notes, options.decided_by, held_packet, held_changes)


def refuse_changed_retry(state, target, outcomes, notes, correctable):
    """Refuses a retry of asks-done whose answers differ from the outcomes already logged, which the logged rows and
    the findings file hold. Names `--correct` only when the caller says it re-answers these logged answers; else
    the refusal gives the reason `--correct` cannot."""
    logged_outcomes = target.get("ask_outcomes")
    logged_notes = target.get("ask_notes")
    if logged_outcomes is None or logged_notes is None:
        return
    for index, outcome in enumerate(outcomes):
        if answer_of(logged_outcomes[index], logged_notes[index]) == answer_of(outcome, notes[index]):
            continue
        if correctable:
            raise UsageError("asks-done is a retry: rerun it with the outcomes already logged, then use --correct "
                             f"--packet {state['packet_id']} to change an answer. It changes only that current "
                             "packet's answers.")
        if any(kept is target for kept in state.get("waiting_packets") or []):
            raise UsageError("asks-done is a retry: rerun it with the outcomes already logged. --correct only "
                             "re-answers the current packet, not a kept one.")
        blocker = correct_blocker(state) or "--correct only re-answers the current packet."
        raise UsageError("asks-done is a retry: rerun it with the outcomes already logged. --correct cannot change "
                         "them: " + blocker)


def repeat_done_asks(state, options):
    """An asks-done call with no packet waiting, or a retry of a finished call that held asks
    (`is_retry_of_done_packet`): a retry of the finished call prints its result again, with the same
    outcomes as the ones already logged, or, after a call that held every ask and logged none, one `held` per
    ask of the kept held packet (`repeats_all_held_call`), or no outcome words when the last finished call logged
    none or the call names the current packet. A call that names the current packet reads that packet's own
    answers; any other call reads the last finished call's. Anything else is refused."""
    if state.get("stage") != "done" or state.get("last_ask_outcomes") is None:
        raise UsageError(NO_ASKS_WAITING_TEXT)
    names_current = options.packet_id == state["packet_id"]
    answered_held = answered_held_packet(state)
    names_held = answered_held is not None and options.packet_id == answered_held["packet_id"]
    if names_current:
        target_packet = state
        last_outcomes = state.get("ask_outcomes", [])
        last_notes = state.get("ask_notes", [])
        launch_line = state.get("asks_launch_line")
    elif names_held:
        target_packet = answered_held
        last_outcomes = answered_held.get("ask_outcomes", [])
        last_notes = answered_held.get("ask_notes", [])
        launch_line = answered_held.get("asks_launch_line")
    else:
        held_ruled_last = (answered_held is not None
                           and state.get("last_asks_packet_id") == answered_held["packet_id"])
        target_packet = answered_held if held_ruled_last else (state if current_packet_ruled_last(state) else None)
        last_outcomes = state["last_ask_outcomes"]
        last_notes = state["last_ask_notes"]
        launch_line = state.get("last_asks_launch_line")
    retryable = names_current or (not names_held and current_packet_ruled_last(state))
    no_words_repeat = not options.outcome_words and (names_current or last_outcomes == [])
    repeats_held = no_words_repeat or repeats_all_held_call(state, options)
    if repeats_held and held_every_ask(state):
        return print_done_again(state, True, launch_line, retryable, target_packet=target_packet)
    if not last_outcomes:
        held_packet = kept_held_packet(state)
        if held_packet is None:
            raise UsageError(NO_ASKS_WAITING_TEXT)
        held_line = held_summary_lines(held_packet, state["packet_id"], retryable=False,
                                       parent_has_plain_asks=False)[0]
        raise UsageError("asks-done is a retry: the finished call held every ask and logged no outcome. " + held_line
                         + f" Or repeat the call with one `{HELD}` per ask.")
    if len(options.outcome_words) != len(last_outcomes):
        raise UsageError(f"asks-done is a retry: give the {len(last_outcomes)} outcome(s) already logged, "
                         f"not {len(options.outcome_words)}.")
    outcomes, notes = read_outcomes(options.outcome_words, last_outcomes)
    logged = {"ask_outcomes": last_outcomes, "ask_notes": last_notes}
    correctable = correct_blocker(state) is None and retryable
    refuse_changed_retry(state, logged, outcomes, notes, correctable)
    return print_done_again(state, False, launch_line, retryable, target_packet=target_packet)


def is_retry_of_done_packet(state, waiting, options):
    """Whether an asks-done call retries the finished current packet's call: the call names that packet (or its
    already-answered held packet), or names none while only its kept held packet waits. Only a session call holds
    asks, so only a session call that names no packet retries a hold; a user call then rules the held packet."""
    if state.get("stage") != "done":
        return False
    if options.packet_id is not None:
        answered_held = answered_held_packet(state)
        return (options.packet_id == state.get("packet_id")
                or (answered_held is not None and options.packet_id == answered_held["packet_id"]))
    if options.decided_by != plan_format.SESSION_RULING:
        return False
    held_id = held_packet_id(state.get("packet_id", ""))
    return all(packet["packet_id"] == held_id for packet in waiting)


def _resolve_finding_outcomes(state, target, asks, outcomes, repo):
    refuse_damaged_approval_paths(repo, asks)
    restorable = set(approval_restore.saved_restored_indexes(target))
    if repo:
        restorable |= {index for index, _, _ in approval_restore.restorable_paths(repo, asks, outcomes)}
    planned_outcomes = approval_restore.outcomes_without_restored(outcomes, restorable)
    refuse_pending_run_conflict(state, target, bool(finding_ask_indexes(asks, planned_outcomes)))
    return approval_restore.restore_for_asks_done(target, repo, outcomes)


def _print_asks_done_result(target, findings_file, run_replaced, summary_lines):
    if findings_file:
        print_fix_run(target, findings_file, summary_lines)
    elif run_replaced:
        print_action("done", *summary_lines, REPLACED_RUN_LINE)
    elif target.get("asks_launch_line"):
        print_action("done", *summary_lines, PRINTED_RUN_LINE, target["asks_launch_line"])
    else:
        print_action("done", *summary_lines)


def _run_asks_done(options):
    state = load_fix_state()
    waiting = waiting_ask_packets(state)
    if not waiting or is_retry_of_done_packet(state, waiting, options):
        return repeat_done_asks(state, options)

    target, outcomes, notes, decided_by, held_packet, held_changes = read_answers(state, options, waiting)
    asks = target["asks"]
    relayed = verified_fix_relay(options, asks)
    repo = repo_for_outcomes(target.get("relaunch_args") or [], asks, outcomes)
    finding_outcomes = _resolve_finding_outcomes(state, target, asks, outcomes, repo)
    deciders = uniform_deciders(asks, decided_by)
    finding_lines = ask_finding_lines(asks, finding_outcomes, notes, deciders)
    target.setdefault(ASKS_DECIDED_BY_KEY, deciders)
    run_packets = pair_packets(state, target)
    first_print = not any(packet.get("asks_redispatched") for packet in run_packets)
    moved_lines = move_other_findings_aside(state) if finding_lines and not target.get("asks_redispatched") else []
    findings_file = write_unprinted_fix_run(state, target, finding_lines, run_packets)

    expected_lines = packets_finding_lines(run_packets) if len(run_packets) > 1 else stored_finding_lines(target)
    already_launched = (bool(target.get(ASKS_LAUNCHED_KEY))
                        and target.get("asks_launch_line") != state.get(PENDING_LAUNCH_KEY))
    run_replaced = (not findings_file and bool(target.get("asks_launch_line"))
                    and (already_launched or not findings_file_holds(expected_lines)))

    logged_now = log_fix_ask_outcomes(target, asks, outcomes, decided_by)
    ask_counts, failures = logged_now.ask_counts, logged_now.failures
    # A kept parent has left the waiting packets, so its call is retryable only while a row failed to log.
    retryable = target is state or bool(failures)
    summary_lines = [summary_line(target, asks, ask_counts, decided_by, failures, held_packet is not None, retryable),
                     *["- " + failure for failure in failures],
                     *held_summary_lines(held_packet, target["packet_id"], retryable, bool(asks)),
                     *moved_lines]
    deviation_lines = unprinted_deviation_lines(target, asks, outcomes, notes, decided_by)
    record_ruled_asks_once(target, asks, outcomes, repo)
    record_unrecorded_relay(target, relayed, repo, logged_now.new_indexes)
    if deviation_lines:
        record_accepted_plan_impacts(asks, outcomes, repo)
        summary_lines += [ADD_DEVIATIONS_LINE, *deviation_lines]

    if findings_file and first_print:
        # Only the first print removes a fix-findings.md an earlier run left, so the launch cannot read it; a later
        # print of the run (a --correct, or the held packet's ruling) must keep the one the session wrote for it. It
        # runs before the save that latches the print, so a crash between the two lets the retry remove it.
        summary_lines += remove_stale_findings_lines(target)

    if not failures:
        # The launch line goes only once every row logged: a retry that fails again prints the notice again.
        if run_replaced:
            del target["asks_launch_line"]
        mark_packet_answered(state, target)
    save_fix_state(state)
    # After the save: a crash before it leaves no held record that no saved kept packet holds, which a later loop
    # would skip for good. A crash after the save only lets the loop file the ask again.
    if held_changes is not None:
        write_held_changes(held_changes.repo, held_changes.changes)

    _print_asks_done_result(target, findings_file, run_replaced, summary_lines)
    if not failures:
        record_packet_asks_logged(target["packet_id"])
    return 0


def command_asks_done(argv):
    options = asks_done_options(argv)
    if options.correct:
        return command_correct_asks(options)
    with state_lock():
        return _run_asks_done(options)
