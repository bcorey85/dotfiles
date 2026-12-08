#!/usr/bin/env python3
"""The graded finding rows, run rows and metrics row a review loop writes through the local logger scripts.

review_core calls `write_rows` before every state save. A loop started with no lane has no `rows` state and writes
nothing. A row the logger refuses or loses is never fatal: one stderr line names it. The next save retries a finding
or metrics row; a failed run row is not retried.

This module imports review_core as a module and reads its constants inside functions only, because review_core
imports this module.
"""

import hashlib
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import review_core
import review_loop_plan
import review_row_vocab
import script_utils

LOGGER_TIMEOUT_SECONDS = 60
LOG_TAIL_CHARACTERS = 300
FIX_DISPOSITION = "fix"
ASK_DISPOSITION = "ask"
NIT_DISPOSITION = "nit"
NOT_ACTIONED = "none"
ROUND_SOURCE = "round"
RESULT_NEEDS_CHANGES = "NEEDS CHANGES"
RESULT_PASS_WITH_WARNINGS = "PASS WITH WARNINGS"
RESULT_PASS = "PASS"
RESULT_NOT_DISPATCHED = "NOT DISPATCHED"
STRICT_WORD = "strict=1"


def disposition_of(entry):
    """What the reviewer said should happen: the finding's severity, not its status (a protected-file fix that
    became an ask keeps fix)."""
    severity = entry["severity"]
    if severity == review_core.FIX:
        return FIX_DISPOSITION
    if severity == review_core.ASK:
        return ASK_DISPOSITION
    return NIT_DISPOSITION


def actioned_of(entry):
    status = entry["status"]
    if status == review_core.FIXED:
        return "fixed"
    if status in (review_core.ASK, review_core.REJECTED):
        return "ask"
    if status == review_core.SKIPPED and entry.get("skipped_by") == review_core.SKIPPED_BY_CODER:
        return "skipped_fp"
    return NOT_ACTIONED


def is_must_fix_to_fix(entry):
    return entry.get("level") == review_row_vocab.MUST_FIX and disposition_of(entry) == FIX_DISPOSITION


def finding_row_fields(rows, entry):
    """The logger fields of a finding's row, as strings. A finding whose fields equal the last ones written needs no
    new row."""
    disposition = disposition_of(entry)
    fields = {"finding_id": entry["row_id"], "lane": rows["lane"], "scope": rows["scope"]}
    if rows.get("phase"):
        fields["phase"] = str(rows["phase"])
    fields["iter"] = str(entry["round"])
    fields["gate"] = review_loop_plan.base_role(entry["reviewer"])
    fields["disposition"] = disposition
    fields["class"] = entry["class"]
    fields["level"] = entry["level"]
    if entry.get("rule_id"):
        fields["rule_id"] = entry["rule_id"]
    fields["file"] = entry["file"]
    fields["line"] = str(entry["line"])
    fields["actioned"] = actioned_of(entry)
    fields["blocker"] = "yes" if is_must_fix_to_fix(entry) else "no"
    if disposition == FIX_DISPOSITION:
        fields["source"] = ROUND_SOURCE
    if entry.get("ask_outcome"):
        fields["ask_outcome"] = entry["ask_outcome"]
    if entry.get("decided_by"):
        fields["ask_decided_by"] = entry["decided_by"]
    return fields


def worst_result(entries):
    """The worst disposition among the entries: NEEDS CHANGES for a fix or an ask, PASS WITH WARNINGS for nits only."""
    dispositions = {disposition_of(entry) for entry in entries}
    if dispositions & {FIX_DISPOSITION, ASK_DISPOSITION}:
        return RESULT_NEEDS_CHANGES
    if dispositions:
        return RESULT_PASS_WITH_WARNINGS
    return RESULT_PASS


def lane_words(state):
    """The lane, scope, phase (when set) and iter words every run and metrics row carries."""
    rows = state["rows"]
    words = [f"lane={rows['lane']}", f"scope={rows['scope']}"]
    if rows.get("phase"):
        words.append(f"phase={rows['phase']}")
    words.append(f"iter={state['round']}")
    return words


def came_from_role(entry, role):
    """True when the entry came from `role`'s reply: the dispatched role itself, or for a role with no lens any
    reviewer name of the same base role."""
    if entry["reviewer"] == role:
        return True
    return "@" not in role and review_loop_plan.base_role(entry["reviewer"]) == role


def run_row_args(state, role):
    """The logger words of the run row for one reviewer role of the round just recorded."""
    round_entries = [
        entry for entry in state["findings"]
        if entry["round"] == state["round"] and not entry.get("seeded") and came_from_role(entry, role)
    ]
    return [
        "kind=run",
        *lane_words(state),
        f"gate={review_loop_plan.base_role(role)}",
        f"source={ROUND_SOURCE}",
        f"diff_base={state['base_commit']}",
        f"n_findings={len(round_entries)}",
        f"result={worst_result(round_entries)}",
    ]


def count_where(entries, test):
    return sum(1 for entry in entries if test(entry))


def metrics_args(state):
    """The logger words of the loop's metrics row, over every finding, seeded ones included."""
    entries = state["findings"]
    result = worst_result(entries)
    if state.get("done_reason") == review_core.EMPTY_DIFF:
        result = RESULT_NOT_DISPATCHED
    levels = {level: count_where(entries, lambda entry, wanted=level: entry.get("level") == wanted)
              for level in review_row_vocab.LEVELS}
    return [
        *lane_words(state),
        f"fix={count_where(entries, lambda entry: disposition_of(entry) == FIX_DISPOSITION)}",
        f"ask={count_where(entries, lambda entry: disposition_of(entry) == ASK_DISPOSITION)}",
        f"nit={count_where(entries, lambda entry: disposition_of(entry) == NIT_DISPOSITION)}",
        f"blocker={count_where(entries, is_must_fix_to_fix)}",
        f"fixed={count_where(entries, lambda entry: entry['status'] == review_core.FIXED)}",
        f"skipped_fp={count_where(entries, lambda entry: actioned_of(entry) == 'skipped_fp')}",
        f"smells={count_where(entries, lambda entry: entry.get('class') == 'smell')}",
        f"level_must_fix={levels[review_row_vocab.MUST_FIX]}",
        f"level_should_fix={levels[review_row_vocab.SHOULD_FIX]}",
        f"level_nit={levels[review_row_vocab.NIT]}",
        "test_intent_ran=0",
        "culled=0",
        "comment_noise=0",
        f"result={result}",
    ]


def send_row(argv, repo, kind):
    """True when the logger exited 0, else False after one stderr line naming the row kind and the end of its output."""
    try:
        code, output = script_utils.run_command(argv, cwd=repo, timeout=LOGGER_TIMEOUT_SECONDS)
    except OSError as error:
        print(f"review_core: {kind} row not logged: {error}", file=sys.stderr)
        return False
    if code == 0:
        return True
    tail = script_utils.one_line(output[-LOG_TAIL_CHARACTERS:], LOG_TAIL_CHARACTERS)
    print(f"review_core: {kind} row not logged: {tail or f'exit {code}'}", file=sys.stderr)
    return False


def finding_logger():
    return script_utils.toolkit_script("LOG_REVIEW_FINDING_SCRIPT", "skills/review/log-review-finding")


def metrics_logger():
    return script_utils.toolkit_script("LOG_REVIEW_METRICS_SCRIPT", "skills/review/log-review-metrics")


def write_finding_rows(state):
    rows = state["rows"]
    for entry in state["findings"]:
        if entry.get("seeded"):
            continue
        if "row_id" not in entry:
            key = f"{rows['run_key']}{entry['id']}"
            entry["row_id"] = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        fields = finding_row_fields(rows, entry)
        if fields == entry.get("row_logged"):
            continue
        words = [f"{name}={value}" for name, value in fields.items()]
        argv = ["bash", finding_logger(), "kind=finding", *words, STRICT_WORD]
        if send_row(argv, state["repo"], "finding"):
            entry["row_logged"] = fields


def write_run_rows(state, reviewed_round):
    rows = state["rows"]
    if reviewed_round in rows["run_rounds_logged"]:
        return
    outcomes = []
    for role in state["reviewers"]:
        argv = ["bash", finding_logger(), *run_row_args(state, role), STRICT_WORD]
        outcomes.append(send_row(argv, state["repo"], "run"))
    if all(outcomes):
        rows["run_rounds_logged"].append(reviewed_round)


def write_metrics_row(state):
    argv = ["bash", metrics_logger(), *metrics_args(state), STRICT_WORD]
    if send_row(argv, state["repo"], "metrics"):
        state["rows"]["metrics_logged"] = True


def write_rows(state, done, reviewed_round):
    """Writes the rows the state has not logged yet: a row per finding whose fields changed, the run rows of
    `reviewed_round` (None for a save that reviewed nothing), and at the first `done` the metrics row."""
    if not state.get("rows"):
        return
    write_finding_rows(state)
    if reviewed_round is not None:
        write_run_rows(state, reviewed_round)
    if done and not state["rows"]["metrics_logged"]:
        write_metrics_row(state)
