---
type: "Change"
change_type: "fixed"
title: "asks-done keeps an all-held session call waiting for the user"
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

A `--by session` asks-done call where every ask is `held` writes the kept held packet, prints the user's `--by user --packet` line and rules nothing. A retry that names the current packet reads its own answers, and prints no fix run once a fully logged later carried ruling replaced the findings file; a state saved before this change names no last ruled packet and reads as having no later ruling, even after a carried one. When a carried ruling replaced the findings file under an identical launch line, and the last ruling since then (on the held packet or another carried one) left nothing to apply, the retry stops with exit 2 and no launch line. When nothing replaced the findings file, the retry prints its fix run again. A session may rule a user-only ask only by rejecting a wanted change (`session_may_rule` in `review_asks.py`); every other user-only ask stays user-only. `phase_asks.py rule` takes `--by session`, with the same user-only refusal as no `--by`. `review_fix.py packet` prints a stderr notice, before it files the ask, for a span the ask's question quotes in double or curly quotes (not one its change text repeats) that is in none of the files the ask's location names; it refuses nothing.

## Evidence

The tests named above fail on the old code and pass now.

## Result

A lane review that stops on only user-only asks no longer dead-ends on a refused session call.

## Watch

—

## Back-out

Revert `held_asks.py`, `session_may_rule`, `split_ruler` and `stale_quote_lines` with its call in `review_fix.py`, and `summary_line`, `held_summary_lines`/`parent_has_plain_asks`, `repeat_done_asks`, `findings_file_holds`, `stored_finding_lines` and `OTHER_FINDINGS_TEXT` in `review_fix_asks.py`, `review_fix_deciders.py` (its functions go back to `review_fix_asks.py`), `repeats_all_held_call`, `held_every_ask` and `approval_path_of_ask`, and `last_asks_packet_id` and `last_ruled_packet_id` in `review_fix_state.py`. Drop the `backticks` argument of `ac_quotes`. Also drop `read_collapsed_text` from `script_utils.py`, and restore the Resume bullet of `review-fork-run.md`.

