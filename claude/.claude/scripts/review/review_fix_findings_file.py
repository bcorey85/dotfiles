"""review_fix_findings_file.py: the findings file `review_fix.py asks-done` writes for the fix run: the finding text of
each accepted or modified ask, the file itself, and the checks of whether the file still holds a packet's asks."""
import uuid

import approval_restore
import plan_format
import script_utils
from handback import is_plan_impact_ask
from held_asks import held_packet_id
from review_asks import APPLIED, MODIFIED, REJECTED, USER_RULED_KEY
from review_fix_deciders import ask_deciders
from review_fix_state import ASK_FINDINGS_NAME, FINDINGS_PACKET_KEY, LAUNCHED_INDEXES_KEY, review_fix_dir
from ruled_change_text import SESSION_CLAUSE, UNNAMED_CLAUSE, USER_CLAUSE, changed_text
from script_utils import one_line


def finding_ask_indexes(asks, outcomes):
    """The indexes of the asks that go to the findings file: accepted or modified, and not a plan impact. A rejected
    ask and an applied one (already in the tree) have no change to make."""
    return [index for index, (item, outcome) in enumerate(zip(asks, outcomes, strict=True))
            if outcome not in (REJECTED, APPLIED) and not is_plan_impact_ask(item)]


def ruler_clause(decided_by):
    """The clause that names who changed a modified ask: the user, the session, or no one when `decided_by` is None.
    `ask_deciders` and `--by` refuse any other word, so none reaches here."""
    if decided_by == plan_format.USER_RULING:
        return USER_CLAUSE
    if decided_by == plan_format.SESSION_RULING:
        return SESSION_CLAUSE
    return UNNAMED_CLAUSE


def ask_finding_text(item, note=None, decided_by=None):
    """The finding text of an accepted ask: its location, class tag and proposed change, plus the ruler's `note`
    when the ask was modified (`decided_by` says who ruled), and the `acceptance_criteria:` ids of the question,
    change and note. A plan-impact ask keeps its question because the text is stored as the ruled impact's
    `finding_text`, which a later finding must equal word for word."""
    question = one_line(item["question"], None)
    change = one_line(item["change"], None)
    # A converted ask's change is the finding line the user already accepted: it holds its own proposed change.
    if item.get(USER_RULED_KEY):
        if note is None:
            return change
        return changed_text(change, note, ruler_clause(decided_by))
    if is_plan_impact_ask(item):
        return f"{item['file_line']} {question} Proposed change: {change}"
    # The question can hold a declined branch the user already ruled against; a coder that reads it may take it.
    # The ids of the question, change and note stay for the ruled-impact match; the appended
    # `acceptance_criteria:` line becomes the only source of ids, so it comes after the note.
    text = f"{item['file_line']} [{item['class']}] Proposed change: {change}"
    if note is not None:
        text = changed_text(text, note, ruler_clause(decided_by))
    ids = sorted(plan_format.criteria_ids(f"{question} {change} {note or ''}"))
    if ids:
        text += f" acceptance_criteria: {', '.join(ids)}"
    return text


def ask_finding_lines(asks, outcomes, notes, deciders):
    """One findings-file item per accepted or modified ask that is not a plan impact, in the form
    review_launch.read_findings_file reads. A modified ask carries its ruler's change in place of the proposed one."""
    return ["- " + text for text in accepted_finding_texts(asks, outcomes, notes, deciders)]


def accepted_finding_texts(asks, outcomes, notes, deciders):
    """The finding text of each accepted or modified ask that is not a plan impact, as the findings file holds it.
    `deciders` holds who ruled on each ask, in the order of `asks` (None for none)."""
    texts = []
    for index in finding_ask_indexes(asks, outcomes):
        item, outcome, note = asks[index], outcomes[index], notes[index]
        texts.append(ask_finding_text(item, note if outcome == MODIFIED else None, deciders[index]))
    return texts


def findings_file_text(finding_lines):
    return "\n".join(finding_lines) + "\n"


def write_findings_file(finding_lines):
    """Writes the accepted asks to the findings file and returns its path."""
    findings_file = review_fix_dir() / ASK_FINDINGS_NAME
    findings_text = findings_file_text(finding_lines)
    script_utils.write_text_atomically(findings_file, findings_text)
    return findings_file


def move_other_findings_aside(state):
    """Moves a findings file that another packet's ruling wrote to a new name beside it, so the write that follows
    loses no ask. The line that names the new path and the packet, or no line when nothing moved."""
    findings_file = review_fix_dir() / ASK_FINDINGS_NAME
    file_packet_id = state.get(FINDINGS_PACKET_KEY)
    pair_ids = {state["packet_id"], held_packet_id(state["packet_id"])}
    if not findings_file.exists() or file_packet_id in pair_ids:
        return []
    moved_name = f"{findings_file.stem}-{uuid.uuid4().hex}{findings_file.suffix}"
    moved_file = findings_file.with_name(moved_name)
    script_utils.move_aside(moved_file.parent, ASK_FINDINGS_NAME, moved_file.name, "review_fix.py asks-done")
    if not moved_file.exists():
        return []
    return [f"The findings file held the asks of packet {file_packet_id or 'not on record'}; it is now {moved_file}."]


def findings_file_holds(finding_lines):
    """Whether the findings file holds exactly `finding_lines`. A missing file holds none."""
    findings_file = review_fix_dir() / ASK_FINDINGS_NAME
    if not findings_file.exists():
        return False
    return findings_file.read_text() == findings_file_text(finding_lines)


def packet_finding_indexes(packet):
    """The indexes of the asks of `packet` that go to the findings file, from its stored answers."""
    return finding_ask_indexes(packet["asks"], approval_restore.finding_outcomes(packet))


def unlaunched_finding_indexes(packet):
    """The indexes of the asks of `packet` whose current answer has a change to make and has not launched."""
    launched = set(packet.get(LAUNCHED_INDEXES_KEY) or [])
    return [index for index in packet_finding_indexes(packet) if index not in launched]


def packet_unlaunched_finding_lines(packet):
    """The findings-file lines of the unlaunched accepted/modified asks of `packet`, from its stored answers."""
    indexes = unlaunched_finding_indexes(packet)
    if not indexes:
        return []
    asks = packet["asks"]
    notes = packet["ask_notes"]
    deciders = ask_deciders(packet)
    outcomes = approval_restore.finding_outcomes(packet)
    return ["- " + ask_finding_text(asks[index], notes[index] if outcomes[index] == MODIFIED else None,
                                    deciders[index])
            for index in indexes]


def packets_finding_lines(packets):
    """The unlaunched findings-file lines of `packets`, one after the other, from their stored answers."""
    lines = []
    for packet in packets:
        lines += packet_unlaunched_finding_lines(packet)
    return lines


def stored_finding_lines(state):
    """The findings-file lines of the stored answers and deciders."""
    finding_outcomes = approval_restore.finding_outcomes(state)
    deciders = ask_deciders(state)
    return ask_finding_lines(state["asks"], finding_outcomes, state["ask_notes"], deciders)


def holds_stored_answers(packet):
    """Whether packet has the logged outcomes and notes its findings-file lines are built from."""
    return bool(packet.get("ask_outcomes")) and packet.get("ask_notes") is not None


def holds_accepted_asks(packet):
    """Whether the stored answers of packet put at least one ask in a findings file."""
    return holds_stored_answers(packet) and bool(stored_finding_lines(packet))


def held_run_in_file(held_packet):
    """Whether the findings file holds the asks of the kept held packet's printed run."""
    if held_packet is None or not held_packet.get("asks_launch_line"):
        return False
    if not holds_stored_answers(held_packet):
        return False
    return findings_file_holds(stored_finding_lines(held_packet))
