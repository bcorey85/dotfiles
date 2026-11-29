"""The review loop's hand-back: the packet (one JSON object) handback.py reads, the crash packet, and the rows a
hand-back writes (hand-back store row, stop row, reviewed tree, agent-usage row)."""

import copy
import json
import os
import pathlib
import sys
import time

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../code", "../lib")]
import approval_asks_store
import full_check
import handback
import handback_store
import review_loop_coder
import script_utils
from agent_names import REVIEW_LOOP_AGENT_TYPE
from ask_outcome_words import USER_ONLY_KEY, WANTED_CHANGE_KEY
from review_loop_findings import UNLOCATED, ask_parts

PLAN_IMPACT_KEYS = ("text", "gate", "ac_change", "cause", "adopted", "applied", "settled", "reword")


def located(finding):
    """The packet's file_line for a finding: the `path:line` the driver parses, or UNLOCATED."""
    return f"{finding.path}:{finding.line}" if finding.path else UNLOCATED


def skipped_entry(entry):
    """A skipped_fp or held_unfixed entry of the packet. `given` marks a skip of a finding the caller gave the fix
    coder."""
    packet_entry = {"item": entry["item"].text, "reason": entry["reason"], "file_line": located(entry["item"]),
                    "class": entry["item"].finding_class}
    if entry.get("given"):
        packet_entry["given"] = True
    return packet_entry


def finding_entry(finding):
    return {"finding": finding.text, "file_line": located(finding)}


def ask_entry(ask, gate, finding_id, user_only=False, row_identity=None):
    question, change = ask_parts(ask.text)
    entry = {"question": question, "file_line": located(ask), "change": change, "gate": gate,
             "class": ask.finding_class}
    if row_identity:
        entry[handback.ROW_IDENTITY_KEY] = dict(row_identity)
    if finding_id:
        entry["finding_id"] = finding_id
    if user_only:
        entry[USER_ONLY_KEY] = True
    # The loop wrote this change text itself (`wanted_edit_target`), so it states the kind here once and no reader
    # works it out from the text.
    if user_only and approval_asks_store.wanted_path_of_change(change) is not None:
        entry[WANTED_CHANGE_KEY] = True
    return entry


def ask_entries(outcome):
    """The packet's ask entries: each kept ask, then each dropped one with its drop reason. An ask the loop put back
    from an earlier run carries that run's row identity (`ask_identities`); every other ask carries the run's."""
    asks = []
    for ask in outcome["asks"]:
        identity = outcome["ask_identities"].get(ask) or outcome["row_identity"]
        gate = outcome["ask_gates"].get(ask, handback.DEFAULT_GATE)
        finding_id = outcome["ask_ids"].get(ask)
        user_only = ask in outcome["user_only_asks"]
        entry = ask_entry(ask, gate, finding_id, user_only, identity)
        asks.append(entry)
    dropped = outcome["dropped_asks"]
    return asks + [{"text": ask.text, "file_line": located(ask), "drop_reason": reason} for ask, reason in dropped]


def packet_message(outcome):
    """The outcome as the packet handback.py reads: one JSON object with one key per field. A key the outcome lacks
    reads as empty."""
    outcome = {**EMPTY_OUTCOME, **outcome}
    asks = ask_entries(outcome)

    fields = {
        "status": outcome["status"],
        "iter": outcome["iter"],
        "review_round": outcome["review_round"],
        "fix_rounds": outcome["fix_rounds"],
        "post_cap_passes": outcome["post_cap_passes"],
        "fixed": [finding_entry(finding) for finding in outcome["fixed"]],
        "skipped_fp": [skipped_entry(entry) for entry in outcome["skipped_fp"]],
        "held_unfixed": [skipped_entry(entry) for entry in outcome["held_unfixed"]],
        "blockers": outcome["blockers"],
        "findings_remaining": [{"disposition": "fix", **finding_entry(finding)}
                               for finding in outcome["open_fixes"]],
        "ask": asks,
        "plan_impacts": [{key: entry[key] for key in PLAN_IMPACT_KEYS} for entry in outcome["plan_impacts"]],
        "class_closure": script_utils.one_line(outcome["class_closure"], limit=None),
        "open_classes": outcome["open_classes"],
        "files_touched": outcome["files_touched"],
        "nit": [finding_entry(finding) for finding in outcome["nits"]],
    }
    if outcome["full_check"]:
        fields["full_check"] = outcome["full_check"]
        if outcome["full_check_command"]:
            fields["full_check_command"] = script_utils.one_line(outcome["full_check_command"], limit=None)
        summary = full_check.summary_text(outcome["full_check"], outcome["full_check_summaries"])
        if summary is not None:
            fields["full_check_summary"] = script_utils.one_line(summary, limit=None)
    if outcome["base_used"]:
        fields["base_used"] = outcome["base_used"]
        if outcome["given_base"]:
            fields["given_base"] = outcome["given_base"]
    if outcome["scoped_tests"]:
        fields["scoped_tests"] = script_utils.one_line(outcome["scoped_tests"], limit=None)
    if outcome["check_overridden"]:
        fields["check_overridden"] = handback.CHECK_OVERRIDDEN
    for key in ("left_alone", "check_changed", "check_rewrote_edited", "check_created", "tool_fault",
                "no_code_ruling_broken", "adopted_unapplied", "against_ruling", "handback_edits"):
        if outcome.get(key):
            fields[key] = outcome[key]
    return json.dumps(fields, ensure_ascii=False)


# Every key of a loop outcome, empty. A crash fills in only what it knows, so a key added here reaches the crash path.
EMPTY_OUTCOME = {
    "status": "", "iter": 0, "review_round": 0,
    "fix_rounds": 0, "post_cap_passes": [], "fixed": [], "skipped_fp": [], "held_unfixed": [], "blockers": [],
    "base_used": "", "given_base": "",
    "open_fixes": [], "asks": [], "ask_gates": {}, "user_only_asks": [], "dropped_asks": [], "ask_ids": {},
    "ask_rows": [], "row_identity": {}, "ask_identities": {},
    "class_closure": "", "open_classes": [], "left_alone": [], "full_check": "", "full_check_command": "",
    "full_check_summaries": [],
    "check_changed": [], "check_rewrote_edited": [], "check_created": [], "files_touched": [], "nits": [],
    "unreviewed_fix": False, "scoped_tests": "", "tool_fault": "", "plan_impacts": [],
    "no_code_ruling_broken": [], "check_overridden": False, "adopted_unapplied": [], "against_ruling": [],
    "handback_edits": [],
}


def crash_outcome(progress, reason):
    # A crash is a tool fault, not a finding: tool_fault names the failure for the caller.
    fixed = [item for item in progress["fixed"] if item.text.strip()]
    return {**copy.deepcopy(EMPTY_OUTCOME), "status": "critical-blocker", "iter": progress["iter"], "fixed": fixed,
            "blockers": [reason], "class_closure": "none - the run ended in an error",
            "files_touched": sorted(progress["files_touched"]),
            "tool_fault": " ".join([reason, *review_loop_coder.coder_fault_notes()])}


def report_write_failure(what, error):
    print(f"review-loop-script: {what} not written, {type(error).__name__}: {error}", file=sys.stderr)


def write_handback_rows(args, message, status, ask_rows, unreviewed_fix):
    # The driver's skipped re-reviews are its benched routes, so a clean row never sets no_reviewer;
    # a coder pass after the last reviewer round sets unreviewed_fix.
    try:
        handback_store.record_handback(args.session, agent_id=args.agent_id, status=status, problems=[],
                                       message=message, no_reviewer=False,
                                       unreviewed_fix=unreviewed_fix and status in handback.CLEAN_STATUSES)
    except Exception as error:
        report_write_failure("hand-back row", error)
    # The stop row carries the ask rows, so `review_fix.py packet` can give each ask its id.
    try:
        handback_store.record(args.session, "stop", agent_id=args.agent_id or "unknown", ask_rows=list(ask_rows))
    except Exception as error:
        report_write_failure("stop row", error)

    # The /code run that launched this loop can end before the loop hands back, and then nothing records the tree.
    # So the loop records the tree it ended clean on itself, under the hand-back rule.
    try:
        reason, reviewed_repo = handback.record_clean_review(args.session)
        if not reason and not reviewed_repo:
            report_write_failure("reviewed tree", ValueError("the stored review dispatch names no repo"))
    except Exception as error:
        report_write_failure("reviewed tree", error)


def write_usage_row(repo, started, calls):
    if not script_utils.telemetry_switch_on():
        return
    usage_file = os.environ.get("AGENT_USAGE_FILE") or pathlib.Path.home() / ".claude" / "agent-usage.jsonl"
    finished_calls = [call for call in calls if call]
    row = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo": pathlib.Path(repo).name,
        "agent": REVIEW_LOOP_AGENT_TYPE,
        "model": "script",
        "desc": "scripted review loop",
        "tokens": sum(call["tokens"] for call in finished_calls),
        "toolUses": None,
        "durationMs": round((time.time() - started) * 1000),
        "reportChars": None,
        "noResult": None,
        "respKeys": [],
        "driver": "script",
        "calls": len(finished_calls),
    }
    try:
        script_utils.append_jsonl(usage_file, row)
    except OSError as error:
        report_write_failure("agent-usage row", error)
