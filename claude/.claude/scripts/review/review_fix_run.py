"""review_fix_run.py: the fix run that `review_fix.py asks-done` and `--correct` build, write, check and print, plus
the repo, outcome-parsing and relay helpers both commands share."""
import shlex

import approval_restore
import handback_store
import plan_format
import review_asks
import review_launch
import ruling_relay
from approval_asks_store import ApprovalAsksFileError, check_approval_paths_readable, is_approval_ask
from ask_outcome_words import HELD
from handback import is_plan_impact_ask
from held_asks import held_packet_id, kept_held_packet
from human_turn_lookup import HumanTurnRefusedError
from review_asks import (
    ACCEPT_MEANS,
    ACCEPTED,
    APPLIED,
    APPLIED_MEANS,
    ASK_OUTCOMES,
    HELD_MEANS,
    MODIFIED,
    REJECT_MEANS,
    REJECTED,
    SESSION_CALL_OUTCOMES,
)
from review_fix_deciders import ask_deciders
from review_fix_findings_file import (
    finding_ask_indexes,
    findings_file_holds,
    held_run_in_file,
    holds_stored_answers,
    packets_finding_lines,
    unlaunched_finding_indexes,
    write_findings_file,
)
from review_fix_names import RUN_FOLDER_FINDINGS_NAME
from review_fix_state import (
    ANSWERED_HELD_KEY,
    ASKS_LAUNCHED_KEY,
    FINDINGS_PACKET_KEY,
    LAUNCHED_INDEXES_KEY,
    PENDING_INDEXES_KEY,
    PENDING_LAUNCH_KEY,
    REVIEW_FIX_COMMAND,
    StateRefusalError,
    UsageError,
    current_packet_ruled_last,
    print_action,
)
from saved_handback import dispatched_repo, session_repo
from script_utils import one_line, split_location

LAUNCH_COMMAND = f"{REVIEW_FIX_COMMAND} launch"
NO_LAUNCH_RECORD_ACTION = "launch-fix-run"
STALE_RUN_FOLDER_FINDINGS_REMOVED = (
    f"An older {RUN_FOLDER_FINDINGS_NAME} in the run folder was removed; write a new one only if findings were "
    "deferred to this run.")
REPLACED_RUN_LINE = ("This packet's fix run already launched, or a later ruling replaced its findings file. Make by "
                     "hand each accepted change that no run applied.")
OTHER_FINDINGS_TEXT = ("the findings file no longer holds this packet's asks: a later ruling replaced it. Do not run "
                       "this packet's fix run. Make by hand each accepted change that no run applied.")
PRINTED_RUN_LINE = "An earlier asks-done call prepared this fix run; run it now unless it already ran."


def read_outcomes(argv, asks, allow_held=False):
    """(the outcome word of each ask, the note after `:` of each, "" when none). A modified ask needs its note: the
    note is the ruler's change. `allow_held` lets the first asks-done call give `held`; every other caller refuses it
    as an unknown word."""
    allowed = SESSION_CALL_OUTCOMES if allow_held else ASK_OUTCOMES
    try:
        return review_asks.parse_outcome_words(argv, len(asks), allowed, (MODIFIED,))
    except review_asks.OutcomeError as error:
        if error.problem == review_asks.WRONG_COUNT:
            raise UsageError(f"{len(asks)} ask(s) waiting but {len(argv)} outcome(s) given") from error
        if error.problem == review_asks.UNKNOWN_OUTCOME:
            held_text = f"; {HELD}: {HELD_MEANS}" if allow_held else ""
            raise UsageError(
                f"outcome {error.word!r} is not one of {'|'.join(allowed)}. {ACCEPTED}: {ACCEPT_MEANS}; "
                f"{REJECTED}: {REJECT_MEANS} (the outcome for a 'leave it' or 'accept the gap' "
                f"option); {APPLIED}: {APPLIED_MEANS}; "
                f"{MODIFIED}:<change>: make that change instead{held_text}") from error
        raise UsageError(f"outcome {error.number} is modified with no note; "
                         f"write '{MODIFIED}:<the change>' quoted as one shell word") from error


def outcome_failure_line(item, outcome_row):
    """The failure line of an ask outcome row that did not log."""
    path, line = split_location(item.get("file_line") or "-")
    return f"{path}:{line}: {one_line(outcome_row.output, 160)}"


def answer_of(outcome, note):
    """What an ask's answer is: the outcome word, plus the ruler's change for a modified one. The note after accepted
    or rejected is not stored."""
    return (outcome, note if outcome == MODIFIED else "")


def verified_fix_relay(options, asks):
    """The RelayedRuling of the call's relay options, or None when the call has none. Refuses the call (nothing is
    logged) when the relaying session holds no real user turn typed after the user-only asks of `asks` were
    filed. A user-only ask with no filed time is refused;
    `read_state` stamps one saved before filed times existed."""
    if options.relay is None:
        return None
    try:
        filed_at = ruling_relay.latest_filed_at(asks)
        return ruling_relay.verify_relay(options.relay, filed_at)
    except HumanTurnRefusedError as error:
        raise UsageError(f"{ruling_relay.relay_refusal_line(error)}. Nothing was logged.") from error


def refuse_damaged_approval_paths(repo, asks):
    """Stops with nothing written when a ruled approval ask needs the saved approval paths and the file is
    damaged: a rerun would log every outcome row again."""
    try:
        check_approval_paths_readable(repo, asks)
    except ApprovalAsksFileError as error:
        raise UsageError(f"{error}. Nothing was logged.") from error


def refuse_session_on_user_only(asks, decided_by, user_command, outcomes, holdable=False):
    """Refuses (nothing is logged) a `--by session` answer to an ask marked `user_only`. `user_command` is the
    call the refusal tells the session to use for the user's ruling; `outcomes` (one per ask) decides which asks
    `review_asks.session_may_rule` lets pass; `holdable` makes it name `held` too."""
    refusal = review_asks.user_only_refusal(asks, decided_by, user_command, outcomes, holdable)
    if refusal:
        raise UsageError(refusal)


def is_accepted_plan_impact(item, outcome):
    """Whether `item` is a plan-impact ask whose outcome is not a rejection."""
    return outcome != REJECTED and is_plan_impact_ask(item)


def packet_repo(relaunch_args):
    """The repo the review packet answers: the `--repo` its launch record (`relaunch_args`) carries, else the
    session's repo, as the top level of its work tree. Rows written under it are the ones that repo's loop reads."""
    launch_repo = review_launch.relaunch_repo(relaunch_args)
    if launch_repo is not None:
        return handback_store.ruled_rows_repo(launch_repo)
    return handback_store.ruled_rows_repo(session_repo())


def required_packet_repo(relaunch_args):
    """`packet_repo`, or a stop when it names no git work tree: a row written under no repo is one no later run
    reads."""
    repo = packet_repo(relaunch_args)
    if repo is not None:
        return repo
    raise UsageError(missing_packet_repo_reason(relaunch_args))


def missing_packet_repo_reason(relaunch_args):
    """The cause and recovery when `packet_repo` is None: the launch `--repo` is gone, the session's dispatched repo
    is gone, or there is neither and the current directory is not in a git work tree."""
    removed_text = "is no longer a git work tree (for example a removed worktree). Recreate the worktree at that " \
                   "path, or rerun the review from a live repo."
    launch_repo = review_launch.relaunch_repo(relaunch_args)
    if launch_repo is not None:
        return f"the launch record's --repo {launch_repo} {removed_text}"
    dispatched = dispatched_repo()
    if dispatched is not None:
        return f"the session's last dispatched repo {dispatched} {removed_text}"
    return ("the session has no dispatched repo and the current directory is not in a git work tree. "
            "Run it from inside the reviewed repo.")


def repo_for_outcomes(relaunch_args, asks, outcomes):
    """`required_packet_repo` when an outcome writes under the repo (a rejection, an accepted plan-impact ask, or a
    ruling on an approval ask, which leaves the saved approval paths), else None: an answer that writes nothing
    there needs no repo."""
    for item, outcome in zip(asks, outcomes, strict=True):
        if outcome == REJECTED or is_accepted_plan_impact(item, outcome) or is_approval_ask(item):
            return required_packet_repo(relaunch_args)
    return None


def answered_held_packet(state):
    """The current packet's own held packet once answered, or None."""
    return state.get(ANSWERED_HELD_KEY)


def active_held_packet(state):
    """The current packet's own held packet when it holds stored answers: either already answered, or still in
    waiting_packets after a failed log row."""
    answered = answered_held_packet(state)
    if answered is not None:
        return answered
    kept = kept_held_packet(state)
    if kept is not None and holds_stored_answers(kept):
        return kept
    return None


def is_own_held_packet(state, target):
    """Whether `target` is the kept held packet of `state`'s current packet."""
    return target is not state and target["packet_id"] == held_packet_id(state.get("packet_id", ""))


def keep_answered_held_packet(state, target):
    """Keeps `target` as the current packet's answered held packet when it is that held packet."""
    if is_own_held_packet(state, target):
        state[ANSWERED_HELD_KEY] = target


def packet_has_unlaunched_findings(state, packet):
    """Whether `packet` has accepted/modified asks whose fix run has not launched."""
    if not holds_stored_answers(packet):
        return False
    if (not state.get(PENDING_LAUNCH_KEY) and packet.get("asks_launch_line")
            and LAUNCHED_INDEXES_KEY not in packet):
        return False
    return bool(unlaunched_finding_indexes(packet))


def pair_packets(state, target):
    """The packets that share a fix run when `target` is answered: `[state, target]` when `target` is the current
    packet's own held packet and the current packet has unlaunched findings; `[state, held]` when `target` is `state`
    and its held packet has unlaunched findings; else `[target]`."""
    if is_own_held_packet(state, target) and packet_has_unlaunched_findings(state, state):
        return [state, target]
    if target is state:
        held = active_held_packet(state)
        if held is not None and packet_has_unlaunched_findings(state, held):
            return [state, held]
    return [target]


def correction_packets(state):
    """The packets whose unlaunched findings belong to a `--correct` run of `state`: `[state, held]` when the current
    packet's own held packet has unlaunched findings, else `[state]`."""
    held = active_held_packet(state)
    if held is not None and packet_has_unlaunched_findings(state, held):
        return [state, held]
    return [state]


def refuse_pending_run_conflict(state, target, will_write_run):
    """Refuses (with nothing logged or restored) when `target` would write a fix run that conflicts with a pending
    fix run: either an unrelated packet's pending run (exit 2 naming the pending run to launch), or a held packet
    joining its parent's pending run with different `relaunch_args`."""
    if not will_write_run or target.get("asks_redispatched"):
        return
    if (is_own_held_packet(state, target) and packet_has_unlaunched_findings(state, state)
            and (target.get("relaunch_args") or []) != (state.get("relaunch_args") or [])):
        raise UsageError("cannot add the held packet's asks to the pending fix run: the packets have different "
                         "relaunch_args. Nothing was logged.")
    pending_line = state.get(PENDING_LAUNCH_KEY)
    if not pending_line:
        return
    partner = state if is_own_held_packet(state, target) else (active_held_packet(state) if target is state else None)
    owned_lines = {line for line in (target.get("asks_launch_line"),
                                     partner.get("asks_launch_line") if partner else None) if line}
    if pending_line in owned_lines:
        return
    raise StateRefusalError(
        f"cannot write a fix run for packet {target['packet_id']} while another packet's fix run is still pending. "
        f"Launch that pending fix run first, then rerun this asks-done call:\n{pending_line}")


def print_fix_run(target, findings_file, summary_lines):
    """Prints the fix run that applies the accepted asks in findings_file. A run that left no launch record prints
    the stored line from `no_record_launch_line`: `--iter`, the cap flags (`--fix-rounds`, `--post-cap-passes`), the
    dispatched `--repo` and `--detach` only."""
    if not target.get("relaunch_args"):
        return print_action(
            NO_LAUNCH_RECORD_ACTION, *summary_lines,
            f"The accepted asks are in {findings_file}, but `review_fix.py launch` did not start this run, so no "
            "launch flags are on record. Run this launch line now: its fix coder applies them.",
            target["asks_launch_line"])

    return print_action(
        "redispatch", *summary_lines,
        f"The accepted asks are in {findings_file}. Run this launch line now: its fix coder applies them and a "
        "review round covers the fix. If findings were deferred to this run, write them to "
        f"<run folder>/{RUN_FOLDER_FINDINGS_NAME} and add `--also-fix <that file>` to the line.",
        target["asks_launch_line"])


def ruled_numbers(state, ruler):
    """The 1-based positions, in the findings file, of the findings whose ask `ruler` ruled on."""
    deciders = ask_deciders(state)
    outcomes = approval_restore.finding_outcomes(state)
    indexes = finding_ask_indexes(state["asks"], outcomes)
    return [number for number, index in enumerate(indexes, 1) if deciders[index] == ruler]


def unlaunched_ruled_numbers(packet, ruler):
    """The 1-based positions, in `packet`'s unlaunched findings, of the findings whose ask `ruler` ruled on."""
    deciders = ask_deciders(packet)
    indexes = unlaunched_finding_indexes(packet)
    return [number for number, index in enumerate(indexes, 1) if deciders[index] == ruler]


def packets_ruled_numbers(packets, ruler):
    """`unlaunched_ruled_numbers` over the findings of `packets`, one after the other, in the one findings file."""
    numbers = []
    findings_before = 0
    for packet in packets:
        numbers += [findings_before + number for number in unlaunched_ruled_numbers(packet, ruler)]
        findings_before += len(unlaunched_finding_indexes(packet))
    return numbers


def fix_lead_args(findings_file, user_numbers, session_numbers):
    """The leading launch flags of a fix run for findings_file. Each finding the user ruled on adds `--user-ruled N`,
    so the fix coder's skip of it comes back as an ask. Each finding a session ruled on adds `--session-ruled N`:
    the coder's re-ask of it is a skip, never an ask."""
    lead_args = ["--fix", str(findings_file)]
    for number in user_numbers:
        lead_args += ["--user-ruled", str(number)]
    for number in session_numbers:
        lead_args += ["--session-ruled", str(number)]
    return lead_args


def fix_launch_line(target, findings_file, user_numbers, session_numbers):
    """The launch line of the fix run that applies the asks in findings_file."""
    return relaunch_line(target, fix_lead_args(findings_file, user_numbers, session_numbers))


def relaunch_line(target, lead_args, handoff_file=None):
    """The launch line of a later run of the review in target: lead_args, `--iter`, the packet's `--fix-rounds` and
    `--post-cap-passes` (`review_launch.cap_count_args`), the first run's relaunch flags (with `--handoff` pointed
    at handoff_file when given) and `--detach`. The later run holds every dirty file not listed, and the first
    run's own edits are dirty, so the files it touched join the scoped files."""
    touched_paths = target.get("files_touched") or []
    relaunch_args = review_launch.relaunch_args_with_files(target["relaunch_args"], touched_paths)
    if handoff_file is not None:
        relaunch_args = review_launch.relaunch_args_with_handoff(relaunch_args, handoff_file)
    cap_args = review_launch.cap_count_args(target)
    launch_args = [*lead_args, "--iter", str(target["iter"]), *cap_args, *relaunch_args, "--detach"]
    return f"{LAUNCH_COMMAND} {shlex.join(launch_args)}"


def fix_run_launch_line(packets, findings_file):
    """The launch line of the fix run of `packets` for findings_file: the stored launch flags of the first packet, or
    the bare line when the run left no launch record."""
    target = packets[0]
    user_numbers = packets_ruled_numbers(packets, plan_format.USER_RULING)
    session_numbers = packets_ruled_numbers(packets, plan_format.SESSION_RULING)
    if target.get("relaunch_args"):
        return fix_launch_line(target, findings_file, user_numbers, session_numbers)
    return no_record_launch_line(target, findings_file, user_numbers, session_numbers)


def no_record_launch_line(target, findings_file, user_numbers, session_numbers):
    """The launch line of a fix run with no launch record: `--iter`, the packet's `--fix-rounds` and
    `--post-cap-passes` (`review_launch.cap_count_args`), the session's repo (`session_repo`) as `--repo` and
    `--detach` only."""
    repo = required_packet_repo([])
    lead_args = fix_lead_args(findings_file, user_numbers, session_numbers)
    cap_args = review_launch.cap_count_args(target)
    launch_args = [*lead_args, "--iter", str(target["iter"]), *cap_args, "--repo", str(repo), "--detach"]
    return f"{LAUNCH_COMMAND} {shlex.join(launch_args)}"


def write_unprinted_fix_run(state, target, finding_lines, packets=None):
    """Writes the findings file for a fix run not yet printed and returns its path, else None. The run applies the
    unlaunched asks of `packets`, so a held packet answered while its parent's run waits adds its findings to the
    same file and launch line. The write comes before the latch: a failed write leaves the state unlatched, so a
    retry prints the run. The launch line also goes to the top of state as pending, until the launch clears it."""
    if not finding_lines or target.get("asks_redispatched"):
        return None
    run_packets = packets or [target]
    if len(run_packets) > 1:
        finding_lines = packets_finding_lines(run_packets)
    findings_file = store_pending_fix_run(state, run_packets, finding_lines)
    for packet in run_packets:
        packet["asks_redispatched"] = True
    return findings_file


def store_pending_fix_run(state, packets, finding_lines):
    """Writes the findings file, records its owner packet, and stores the fix run's launch line and pending ask
    indexes on each packet in `packets` and at the top of state as pending. Returns the findings file."""
    findings_file = write_findings_file(finding_lines)
    owner_id = state["packet_id"] if any(packet is state for packet in packets) else packets[0]["packet_id"]
    state[FINDINGS_PACKET_KEY] = owner_id
    launch_line = fix_run_launch_line(packets, findings_file)
    for packet in packets:
        packet["asks_launch_line"] = launch_line
        packet[PENDING_INDEXES_KEY] = unlaunched_finding_indexes(packet)
    state[PENDING_LAUNCH_KEY] = launch_line
    return findings_file


def remove_stale_findings_lines(target):
    """Removes the fix-findings.md an earlier run left in the target's run folder, so the launch cannot read it. The
    summary line that says so, or no line when none was there."""
    run_repo = packet_repo(target.get("relaunch_args") or [])
    if run_repo is None or not review_launch.remove_stale_run_folder_findings(run_repo):
        return []
    return [STALE_RUN_FOLDER_FINDINGS_REMOVED]


def expected_run_lines(state, target_packet, launch_line):
    """The findings-file lines expected for `launch_line` of `target_packet` (including its pair partner when both
    packets share `launch_line`, or only its held packet when only that one owns `launch_line`)."""
    held = active_held_packet(state)
    if held is not None and held.get("asks_launch_line") == launch_line:
        if state.get("asks_launch_line") == launch_line:
            return packets_finding_lines([state, held])
        return packets_finding_lines([held])
    return packets_finding_lines([target_packet])


def run_was_replaced(state, held_packet, launch_line, retryable, target_packet=None):
    """Whether a later ruling replaced the findings file (or this run already launched), so `launch_line` must not
    print again. A `retryable` call whose findings file no longer holds this packet's asks is refused with a
    recovery step unless another packet was ruled last and the run is gone or a later run printed."""
    packet = target_packet if target_packet is not None else state
    if packet.get(ASKS_LAUNCHED_KEY) and launch_line != state.get(PENDING_LAUNCH_KEY):
        return True
    if not retryable:
        if target_packet is not None and is_own_held_packet(state, target_packet):
            expected = expected_run_lines(state, target_packet, launch_line)
            return not findings_file_holds(expected)
        return held_run_in_file(held_packet)
    ruled_since = not current_packet_ruled_last(state)
    expected = expected_run_lines(state, state, launch_line)
    replaced = not findings_file_holds(expected)
    not_pending = launch_line != state.get(PENDING_LAUNCH_KEY)
    later_run_printed = replaced and bool(state.get("last_asks_launch_line"))
    if ruled_since and (not_pending or later_run_printed):
        return True
    if replaced:
        pending = state.get(PENDING_LAUNCH_KEY)
        if pending:
            recovery = f"Launch the pending fix run first:\n{pending}"
        else:
            recovery = "Make by hand each accepted change that no run applied."
        raise StateRefusalError(
            "asks-done is a retry, and the findings file no longer holds this packet's asks: a later ruling replaced "
            f"it. Do not run this packet's fix run. {recovery}")
    return False


def record_last_ruled(state, packet):
    """Records in state that packet was the last one ruled: its id, launch line, outcomes and notes."""
    state["last_asks_packet_id"] = packet["packet_id"]
    state["last_asks_launch_line"] = packet.get("asks_launch_line")
    state["last_ask_outcomes"] = packet.get("ask_outcomes")
    state["last_ask_notes"] = packet.get("ask_notes")
