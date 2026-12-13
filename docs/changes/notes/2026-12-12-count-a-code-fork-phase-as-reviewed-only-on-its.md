---
type: "Change"
change_type: "fixed"
title: "Count a code-fork phase as reviewed only on its finished loop or an incomplete stop"
description: "The code-fork hand-back gate no longer passes a phase that skipped its review and wrote any stop.md."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:15:44-06:00"}
seq: 54
kind: "fix"
components: ["script/fork-review", "skill/code"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_fork_review_gate.py::ForkReviewGateTests.test_a_stop_that_does_not_say_the_phase_stopped_is_sent_back"
---

## Change

`claude/.claude/scripts/lib/fork_review.py` is the one decision both hand-back hooks call (`gates/turn_end_gate.py` on SubagentStop, `code/coder_gate.py hook` on SubagentHandback). After the phase's first coder dispatch, a phase counts as reviewed on one of three things. First, an incomplete stop: a Write of `stop.md` in a `code-phase` folder of a git dir, whose result is no error, whose text does not open with the phase-complete line and holds a reason and a `To go on:` line. A Bash heredoc, an Edit, a rejected write, a write elsewhere and a `Phase <N> complete` stop no longer count. Second, the prose loop's end: a `plan_edit.py tick` of the phase that the plan now marks done, or for a planless phase a targeted `full_check.py` followed by a passing `phase_change_file.py` whose targeted-check receipt covers the tree as it stands, or no diff against the phase base. Third, the scripted driver, kept during its watch. When the work tree changed a test file against the phase base, a test-reviewer report must have come back after the coder. A background test-reviewer's report also counts when it arrives as a task notification that carries the reviewer's result, or a `code_wait.py agent <id>` result that prints the report. A `plan_edit.py tick` and a targeted check count only when their call returned no error. `starts_review()` is unchanged. The block text names what is missing and no longer sends the code-fork to `code_phase.py after-coder`. New owners: `plan_format.phase_is_done`, `source_paths.changed_test_paths`, `full_check_receipt.targeted_check_covers_tree`, `shell_command_words.expand_assigned`.

## Evidence

The second review reproduced both hooks passing a synthetic code-fork that dispatched a coder, ran no review and wrote `stop.md`. The new tests send back each stop shape that does not say the phase stopped, a tick of another phase, a tick the plan does not show, changed tests with no reviewer report, and a planless phase with no receipt for the final tree.

## Result

Over the real code-fork transcripts on this machine, the six prose-loop code-forks that ticked their phase pass with the tree read live (two needed `cd` and `$P`/`$PWD` expansion to find the plan); code-forks still running are sent back with the missing step named. 47 fork-review and 109 coder-gate tests pass.

## Watch

A code-fork sent back with `Missing:` text after a real finished phase: read which evidence the reader failed to find.

## Back-out

Revert the change; no state file or setting changed.
