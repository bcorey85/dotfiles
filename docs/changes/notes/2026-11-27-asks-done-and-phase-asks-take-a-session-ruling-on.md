---
type: "Change"
change_type: "fixed"
title: "asks-done takes a session ruling on a held-only packet"
description: "A --by session asks-done call that holds every ask keeps the held packet instead of refusing; an ask quoting text gone from its file is reported stale when filed."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-27T21:21:43-06:00"}
seq: 6
kind: "fix"
components: ["script/review-fix", "script/phase-asks", "skill/review"]
evidence: ["tests/scripts/test_review_fix_ask_ruler.py", "tests/scripts/test_phase_asks.py", "tests/scripts/test_ruling_relay.py"]
watches: []
test: "tests/scripts/test_review_fix_ask_ruler.py::test_held_on_every_ask_keeps_the_held_packet_and_prints_the_users_line_with_nothing_ruled, tests/scripts/test_review_fix_ask_ruler.py::test_an_ask_quoting_text_no_longer_in_its_file_is_reported_naming_the_file, tests/scripts/test_ruling_relay.py::PhaseRuleRelayTest::test_a_relay_under_by_session_is_refused"
asked: ""
proof: []
unmeasured: "No rule-meter arm: the behavior is pinned by the script tests."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A `--by session` asks-done call where every ask is `held` writes the kept held packet, prints the user's `--by user --packet` line and rules nothing. A session may rule a user-only ask only by rejecting a wanted change (`session_may_rule` in `review_asks.py`); every other user-only ask stays user-only. `review_fix.py packet` prints a stderr notice, before it files the ask, for a span the ask's question quotes (not one its change text repeats) that is in none of the files the ask's location names; it refuses nothing.

## Evidence

The tests named above fail on the old code and pass now.

## Result

A lane review that stops on only user-only asks no longer dead-ends on a refused session call.

## Watch

—

## Back-out

Revert `held_asks.py`, `session_may_rule`, `split_ruler` and `stale_quote_lines` with its call in `review_fix.py`, and `summary_line`, `held_summary_lines`/`parent_has_plain_asks` and `repeat_done_asks` in `review_fix_asks.py`, `repeats_all_held_call` and `approval_path_of_ask`. Also move `session_rules_approval_path` back from `approval_asks_store.py` to `review_loop_ruled.py`, drop `read_collapsed_text` from `script_utils.py` and `BACKTICK_PATTERN` and `BACKTICK_SPAN` from `message_text.py`, restore the one-regex `QUOTED_SPAN`, and restore the Resume bullet of `review-fork-run.md` and the glossary entry.

