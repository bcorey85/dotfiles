"""review_fix_correct.py: `review_fix.py asks-done --correct`. Re-answers the asks of the current packet (before or
after its fix run launched), logs one more row for each corrected ask under its earlier finding_id, and rebuilds the
findings file and pending launch line for any unlaunched changes."""
import os

import approval_restore
import handback_store
import plan_format
import review_asks
import ruling_relay
from approval_asks_store import forget_ruled_approval_paths, is_approval_ask
from handback import is_plan_impact_ask
from held_asks import held_packet_id
from review_asks import REJECTED, rejected_ask_text
from review_fix_deciders import ask_deciders, set_ask_decider
from review_fix_findings_file import (
    finding_ask_indexes,
    findings_file_holds,
    holds_stored_answers,
    move_other_findings_aside,
    packet_finding_indexes,
    packets_finding_lines,
    unlaunched_finding_indexes,
)
from review_fix_run import (
    active_held_packet,
    answer_of,
    correction_packets,
    outcome_failure_line,
    packet_has_unlaunched_findings,
    print_fix_run,
    read_outcomes,
    record_last_ruled,
    refuse_damaged_approval_paths,
    refuse_session_on_user_only,
    remove_stale_findings_lines,
    required_packet_repo,
    store_pending_fix_run,
    verified_fix_relay,
)
from review_fix_state import (
    ASK_FINDINGS_NAME,
    ASK_LOGGER,
    ASKS_LAUNCHED_KEY,
    FINDINGS_PACKET_KEY,
    LAUNCHED_INDEXES_KEY,
    PENDING_INDEXES_KEY,
    PENDING_LAUNCH_KEY,
    UsageError,
    current_packet_ruled_last,
    load_fix_state,
    print_action,
    review_fix_dir,
    save_fix_state,
    state_lock,
)


def record_corrected_rejection(item, old_outcome, new_outcome, repo):
    """Keeps the rejected-ask rows in step with a corrected answer: a new rejection is recorded, and a rejection the
    correction undoes is withdrawn. A corrected approval ask leaves the saved approval paths, whatever the new
    outcome."""
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    forget_ruled_approval_paths(repo, [item])
    if new_outcome == REJECTED:
        review_asks.record_rejection(session_id, item, repo)
    elif old_outcome == REJECTED:
        handback_store.record_rejection_withdrawn(session_id, rejected_ask_text(item), repo)


def corrected_ask_indexes(state, asks, outcomes, notes):
    """The indexes of the asks whose answer differs from the one logged. Refuses when no earlier answers are on
    record, when a changed ask is a plan
    impact (--correct does not change those), and when no ask is left to correct."""
    logged_outcomes = state.get("ask_outcomes")
    logged_notes = state.get("ask_notes")
    if logged_outcomes is None or logged_notes is None:
        raise UsageError("--correct found no logged answers in the saved state, so it cannot tell which ask changed.")

    indexes = []
    for index, item in enumerate(asks):
        logged = answer_of(logged_outcomes[index], logged_notes[index])
        # An ask repeated unchanged keeps its earlier decider.
        if logged == answer_of(outcomes[index], notes[index]):
            continue
        if is_plan_impact_ask(item):
            raise UsageError(f"ask {index + 1} is a plan-impact ask: --correct does not change plan-impact asks. "
                             "Put the ruling into the plan's `## Plan Deviations` by hand.")
        indexes.append(index)
    if not indexes:
        raise UsageError("every outcome given matches the one already logged: nothing to correct.")
    return indexes


def log_corrected_outcomes(state, indexes, outcomes, notes, decided_by, relayed=None):
    """Logs a new outcome row for each corrected ask, under the finding_id the ask was first logged with. A row
    that logged joins the stored answers and is saved, so a retry logs only the rows that failed. The relayed ruling
    (when given) is stored for the user-only asks that logged, even when another row failed, because a retry no
    longer lists them. A failed row stops the correction after the findings file and the pending launch are rebuilt
    from the stored answers, so the printed run never applies an ask whose logged answer is rejected."""
    failures = []
    logged_asks = []
    corrected_asks = [state["asks"][index] for index in indexes]
    touches_rejection = any(REJECTED in (state["ask_outcomes"][index], outcomes[index]) for index in indexes)
    needs_repo = touches_rejection or any(is_approval_ask(item) for item in corrected_asks)
    kept_outcomes = approval_restore.outcomes_without_restored(
        outcomes, approval_restore.saved_restored_indexes(state))
    # A legacy launched state without LAUNCHED_INDEXES_KEY already sent its previously accepted asks to a coder.
    legacy_launched = (not state.get(PENDING_LAUNCH_KEY) and state.get("asks_launch_line")
                       and LAUNCHED_INDEXES_KEY not in state)
    prior_launched = set(packet_finding_indexes(state) if legacy_launched else (state.get(LAUNCHED_INDEXES_KEY) or []))
    still_launched = prior_launched - set(indexes)
    leaves_fix_run = any(index not in still_launched for index in finding_ask_indexes(state["asks"], kept_outcomes))
    active_held = active_held_packet(state)
    if active_held is not None:
        leaves_fix_run = leaves_fix_run or packet_has_unlaunched_findings(state, active_held)
    needs_launch_repo = leaves_fix_run and not state.get("relaunch_args")
    repo = required_packet_repo(state.get("relaunch_args") or []) if needs_repo or needs_launch_repo else None
    refuse_damaged_approval_paths(repo, corrected_asks)
    approval_restore.refuse_corrections_of_state(state, indexes, outcomes)
    if legacy_launched:
        state[LAUNCHED_INDEXES_KEY] = sorted(prior_launched)
        state[ASKS_LAUNCHED_KEY] = True
    launched = set(state.get(LAUNCHED_INDEXES_KEY) or [])
    for index in indexes:
        item = state["asks"][index]
        outcome_row = review_asks.log_ask_outcome(ASK_LOGGER, state, item, outcomes[index], decided_by)
        if outcome_row.code != 0:
            failures.append(outcome_failure_line(item, outcome_row))
            continue
        item["finding_id"] = outcome_row.finding_id
        record_corrected_rejection(item, state["ask_outcomes"][index], outcomes[index], repo)
        state["ask_outcomes"][index] = outcomes[index]
        state["ask_notes"][index] = notes[index]
        set_ask_decider(state, index, decided_by)
        launched.discard(index)
        logged_asks.append(item)
    if LAUNCHED_INDEXES_KEY in state:
        state[LAUNCHED_INDEXES_KEY] = sorted(launched)
    if relayed is not None:
        session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        ruling_relay.record_relay(session_id, repo, relayed, logged_asks)
    if not failures:
        return
    moved_lines = move_other_findings_aside(state)
    sync_pending_fix_run(state)
    save_fix_state(state)
    raise UsageError("a corrected outcome row did not log. Rows that did log stay logged and are not logged again; "
                     "run the same call again to retry the rest:\n"
                     + "\n".join(["- " + failure for failure in failures] + moved_lines))


def sync_pending_fix_run(state):
    """Rebuilds the findings file and the pending launch from the unlaunched stored answers of the current packet
    and its active held packet, or drops both when no unlaunched ask is left to apply. Does not save. Returns the
    findings file, or None when none is pending."""
    packets = correction_packets(state)
    active_packets = [packet for packet in packets if unlaunched_finding_indexes(packet)]
    finding_lines = packets_finding_lines(active_packets)
    pair_ids = {state["packet_id"], held_packet_id(state["packet_id"])}
    if not finding_lines:
        file_owner = state.get(FINDINGS_PACKET_KEY)
        if file_owner is None or file_owner in pair_ids:
            review_fix_dir().joinpath(ASK_FINDINGS_NAME).unlink(missing_ok=True)
        state.pop(PENDING_LAUNCH_KEY, None)
        for packet in packets:
            packet.pop(PENDING_INDEXES_KEY, None)
            if not packet.get(ASKS_LAUNCHED_KEY):
                packet.pop("asks_launch_line", None)
        record_last_ruled(state, state)
        state["last_asks_launch_line"] = None
        return None

    findings_file = store_pending_fix_run(state, active_packets, finding_lines)
    launch_line = state[PENDING_LAUNCH_KEY]
    if state not in active_packets:
        state.pop(PENDING_INDEXES_KEY, None)
        if not state.get(ASKS_LAUNCHED_KEY):
            state.pop("asks_launch_line", None)
    record_last_ruled(state, state)
    state["last_asks_launch_line"] = launch_line
    return findings_file


def correct_blocker(state):
    """The reason --correct cannot change the logged answers of this state, or None when it can. Refuses while
    another unrelated packet's fix run is pending, when no answers are logged, at stage plan-impact or redispatch,
    while the first asks-done has unlogged asks, or while this packet's own run is pending and the findings file
    holds another unrelated packet's asks."""
    pending_line = state.get(PENDING_LAUNCH_KEY)
    active_held = active_held_packet(state)
    pair_lines = {line for line in (state.get("asks_launch_line"),
                                    active_held.get("asks_launch_line") if active_held else None) if line}
    if pending_line and pending_line not in pair_lines:
        return ("the pending fix run is not the current packet's, so --correct can change no answers while it is "
                f"pending: {pending_line}")
    if not pending_line and not state.get("ask_outcomes"):
        return "no answers are logged for this packet, so there is nothing to change."
    if state.get("ask_outcomes") == []:
        return "no answers are logged for this packet, so there is nothing to change."
    if state.get("stage") in ("redispatch", "plan-impact"):
        return (f"the packet is at stage {state['stage']}, so --correct cannot change its answers.")
    if state.get("stage") != "done":
        return ("the first asks-done still has unlogged asks. Finish it with the same plain asks-done call, "
                "then run --correct.")
    findings_file = review_fix_dir() / ASK_FINDINGS_NAME
    pair_ids = {state["packet_id"], held_packet_id(state["packet_id"])}
    file_owner = state.get(FINDINGS_PACKET_KEY)
    other_owner = file_owner is not None and file_owner not in pair_ids
    expected_lines = packets_finding_lines(correction_packets(state)) if holds_stored_answers(state) else []
    other_asks_in_file = findings_file.exists() and (other_owner
                                                     or (bool(expected_lines)
                                                         and not findings_file_holds(expected_lines)))
    ruled_last = (current_packet_ruled_last(state)
                  or (active_held is not None and state.get("last_asks_packet_id") == active_held["packet_id"]))
    # A kept packet with a launch line is a ruling that logged only partly: the last finished ruling can still be
    # this packet's while that packet's run replaced the file.
    partly_logged = any(kept.get("asks_launch_line") and kept is not active_held
                        for kept in state.get("waiting_packets") or [])
    if pending_line and (partly_logged or not ruled_last or other_owner) and other_asks_in_file:
        return ("the findings file belongs to another packet, whose accepted asks --correct would overwrite or "
                "delete. Make the changed answer by hand.")
    return None


def refuse_unless_correctable(state, packet_id):
    """Refuses --correct with a pending run of another packet, with no logged answers, at stage plan-impact or
    redispatch, while the first asks-done has unlogged asks, while this packet's own run is pending and the findings
    file holds another packet's asks (with none pending that file is moved aside), or for another packet."""
    blocker = correct_blocker(state)
    if blocker:
        raise UsageError(blocker)
    if packet_id is not None and packet_id != state["packet_id"]:
        raise UsageError(f"--correct only re-answers the current packet: --packet named {packet_id!r}, the current "
                         f"packet is {state['packet_id']!r}.")


def _run_correct_asks(options):
    state = load_fix_state()
    refuse_unless_correctable(state, options.packet_id)
    first_print = not any(packet.get("asks_redispatched") for packet in correction_packets(state))
    deciders = ask_deciders(state)  # a bad saved ruler stops the run before any row is logged

    asks = state["asks"]
    outcomes, notes = read_outcomes(options.outcome_words, asks)
    review_asks.refuse_conditional_changes(asks, outcomes, "asks-done --correct ...")
    review_asks.refuse_unlocated_changes(asks, outcomes, notes, "asks-done --correct ...")
    indexes = corrected_ask_indexes(state, asks, outcomes, notes)
    # Blank the uncorrected asks, keeping their places, so the refusal names only corrected user_only asks by
    # their listing numbers.
    corrected_asks = [item if index in indexes else {} for index, item in enumerate(asks)]
    user_command = f"asks-done --correct --by {plan_format.USER_RULING} ..."
    # A user's ruling is never replaced by a session: a None outcome keeps that ask refused.
    session_outcomes = [None if decider == plan_format.USER_RULING else outcome
                        for decider, outcome in zip(deciders, outcomes, strict=True)]
    refuse_session_on_user_only(corrected_asks, options.decided_by, user_command, session_outcomes)
    relayed = verified_fix_relay(options, corrected_asks)
    log_corrected_outcomes(state, indexes, outcomes, notes, options.decided_by, relayed)

    summary_lines = [f"Corrected {len(indexes)} ask outcome row(s).", *move_other_findings_aside(state)]
    findings_file = sync_pending_fix_run(state)
    if findings_file and first_print:
        summary_lines += remove_stale_findings_lines(state)
    if findings_file:
        state["asks_redispatched"] = True
    save_fix_state(state)
    if not findings_file:
        return print_action("done", *summary_lines, "No ask is left with a change to make, so no fix run is "
                            "pending. Run nothing more.")
    run_target = state if state.get("asks_launch_line") == state.get(PENDING_LAUNCH_KEY) else active_held_packet(state)
    return print_fix_run(run_target or state, findings_file, summary_lines)


def command_correct_asks(options):
    """`asks-done --correct <outcome>...`: re-answers the asks of the current packet, before or after its fix run
    launched. Each new row is logged under the ask's earlier finding_id and supersedes the old row, the findings file
    is rewritten from the unlaunched answers, and the launch line is printed (or the pending flag is cleared when no
    unlaunched ask is left to apply)."""
    with state_lock():
        return _run_correct_asks(options)
