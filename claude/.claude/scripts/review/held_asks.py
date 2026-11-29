"""held_asks.py: the `held` outcome of an asks-done call. A session may hold a user-only ask for the user's own
`--by user` call: this module refuses a misplaced `held`, splits a packet's asks into the plain ones and the held
ones, builds the kept held packet (id, keys, lookup) and its summary lines, and reads the repeat of an all-held
call."""
from typing import NamedTuple

import plan_format
import review_asks
from ask_outcome_words import HELD, USER_ONLY_KEY
from review_asks import MODIFIED
from review_fix_names import PACKET_IDENTITY_KEYS
from review_fix_state import UsageError


def refuse_misplaced_held(state, target, outcomes, decided_by):
    """Refuses (nothing is logged) `held` in a `--by user` call, on an ask that is not user-only, and on a retry of a
    packet whose outcomes are already logged (an ask the user ruled cannot move to the held packet). A call that
    holds every ask of the current packet is allowed: it rules nothing and keeps the packet for the user. On a
    carried waiting packet it is refused: its asks wait for the user's `--by user` call, and a session call gives no
    `held`."""
    asks = target["asks"]
    if HELD in outcomes and target.get("ask_outcomes") is not None:
        raise UsageError("asks-done is a retry: a retry gives the outcomes already logged, never `held`. "
                         "Nothing was logged.")
    problems = []
    for number, (item, outcome) in enumerate(zip(asks, outcomes, strict=True), 1):
        if outcome != HELD:
            continue
        if decided_by == plan_format.USER_RULING:
            problems.append(f"ask {number}: {HELD} is for a session call; a `--by user` call rules every ask")
        elif not item.get(USER_ONLY_KEY):
            problems.append(f"ask {number}: {HELD} is only for a user_only ask; give this one "
                            f"{review_asks.PLAIN_OUTCOMES_TEXT} or '{MODIFIED}:<the change>'")
    if problems:
        raise UsageError("\n".join(problems) + "\nNothing was logged.")
    if target is not state and all(outcome == HELD for outcome in outcomes):
        raise UsageError(f"packet {target['packet_id']} is a carried waiting packet: its asks wait for the user's "
                         f"`--by {plan_format.USER_RULING} --packet {target['packet_id']}` call, and a session "
                         f"call gives no `{HELD}` for them. Nothing was logged.")


class HeldSplit(NamedTuple):
    """The asks of a packet split by the call's outcomes: the plain asks with their outcomes and notes, and the
    held asks."""
    plain_asks: list
    plain_outcomes: list
    plain_notes: list
    held_asks: list


# The keys of a packet's state that its held asks keep: the kept packet relaunches the same review run.
HELD_PACKET_KEYS = (*PACKET_IDENTITY_KEYS, "relaunch_args")
HELD_PACKET_SUFFIX = "-held"


def held_packet_id(packet_id):
    """The id of the kept packet that holds the held asks of the packet `packet_id`."""
    return packet_id + HELD_PACKET_SUFFIX


def kept_held_packet(state):
    """The waiting kept packet that holds the held asks of the state's current packet, or None."""
    held_id = held_packet_id(state.get("packet_id", ""))
    for packet in state.get("waiting_packets") or []:
        if packet["packet_id"] == held_id:
            return packet
    return None


def held_every_ask(state):
    """Whether the finished call on the state's current packet held every ask: its kept held packet waits and the
    packet logged no outcome of its own. A later ruling on a carried packet does not change the answer."""
    return kept_held_packet(state) is not None and state.get("ask_outcomes") == []


def keep_held_packet(state, target, held_asks):
    """Moves held_asks into a new kept packet of `state` (its own packet id, the parent's relaunch args) that waits
    for the user's `--by user --packet <id>` call, and returns it. Writes nothing to disk: the held approval
    changes are written by `command_asks_done` after the state is saved."""
    held_id = held_packet_id(target["packet_id"])
    held_packet = {key: target[key] for key in HELD_PACKET_KEYS if key in target}
    held_packet.update({"packet_id": held_id, "stage": "asks", "asks": held_asks})
    state.setdefault("waiting_packets", []).append(held_packet)
    return held_packet


def held_summary_lines(held_packet, parent_id, retryable, parent_has_plain_asks):
    """The summary lines that say where the held asks wait and how the user rules them. When the call that held the
    asks can be retried (its packet is the current one, or a row failed to log) and the packet has plain asks, they
    also say how to retry it."""
    if held_packet is None:
        return []
    held_id = held_packet["packet_id"]
    line = (f"{len(held_packet['asks'])} user_only ask(s) are {HELD}, unruled, in packet {held_id}. The user rules "
            f"them with `asks-done --by {plan_format.USER_RULING} --packet {held_id} <outcome>...`.")
    if retryable and parent_has_plain_asks:
        line += (f" A retry of this call is `asks-done --by {plan_format.SESSION_RULING} --packet {parent_id} "
                 "<plain outcomes>`, the outcomes of the plain asks only.")
    return [line]


def repeats_all_held_call(state, options):
    """Whether the call gives `held` once for each ask of the kept held packet that waits: the repeat of a call that
    held every ask and logged none."""
    held_packet = kept_held_packet(state)
    if held_packet is None:
        return False
    return options.outcome_words == [HELD] * len(held_packet["asks"])


def split_held(asks, outcomes, notes):
    """The HeldSplit of the asks. Changes nothing."""
    split = HeldSplit([], [], [], [])
    for item, outcome, note in zip(asks, outcomes, notes, strict=True):
        if outcome == HELD:
            split.held_asks.append(item)
            continue
        split.plain_asks.append(item)
        split.plain_outcomes.append(outcome)
        split.plain_notes.append(note)
    return split
