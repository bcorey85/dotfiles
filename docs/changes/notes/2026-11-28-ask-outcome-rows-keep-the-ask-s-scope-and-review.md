---
type: "Change"
change_type: "fixed"
title: "Ask outcome rows keep the ask's scope, and review-loop run rows carry the pass kind"
description: "An ask's outcome row keeps the lane, scope and phase of the review loop run that filed the ask, and each review-loop run row says in source which pass ran the reviewer."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T19:58:28-06:00"}
seq: 1
kind: "fix"
components: ["script/handback", "script/review-loop-script", "script/log-review-finding"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_fix_script.py::ReviewFixScriptTest.test_a_phase_ask_ruled_under_the_standalone_scope_keeps_its_lane_gate_and_phase_in_its_outcome_row"
asked: ""
proof: []
unmeasured: "The over-cap watch reads iter, so it needs a later change in agent-evals edit_watch.py to read source."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- The review loop puts a `row_identity` (lane, scope, and phase when there is one) on every ask of its packet, and
  `handback.ask_row_fields` uses it for the ask row and the outcome row. An ask with no identity reads the run's context
  as before. No old row is rewritten.
- `phase_asks.py` now reads `handback.SCOPE_PHASE` (its own copy is removed), and the `review_fix.py` header and
  `ask_context` docstring, with `write_phase_run` in `code_wait.py`, describe asks with no `row_identity`.
- Each review-loop run row carries `source=round`, `last-pass` (the final read) or `fix-diff` (the scoped re-review),
  and each `fix` finding row of the run carries the same word.
- A `/review` run with a base logs its run, finding, ask and outcome rows at scope `branch-exit`, as the launch passes
  to the ask commands; a run with no base stays `standalone`.
- `lib/review_scope_names.py` owns the branch-exit and standalone scope words. The Python scripts `refactor_flow.py`,
  `review_launch.py`, `review_fix.py`, `review_loop_main.py` and `verify-log` import it; the bash scripts
  `log-review-finding` and `log-review-check` hold the words as literals.
- A fix a round found and the final read or the scoped re-review reports again keeps the source word of the pass that
  first filed it, so its finding row says `round` and matches its run row.
- An approval or wanted-change ask saved for a later loop is saved with its `row_identity` in `approval-asks.json`, and
  a later loop that puts it back keeps the first run's lane, scope and phase on the packet entry and the outcome row,
  also across two resumes. An entry saved by an older version has no identity and takes the resuming run's.
  A new ask on a path that a kept packet still holds takes its own run's identity.

## Evidence

The queue item's ledger census: from 2026-11-23, 54 of 61 outcome rows carry scope standalone and gate other with no
phase, and 48 of the 54 sit in sessions with phase asks. 75 code-reviewer run rows reach iter 3 to 5, because iter counts
post-cap passes, and 0 run rows carry review_round.

## Result

A reading of new outcome rows by scope keeps the phase asks that were ruled, and a reader of run rows can tell a review
round from a post-cap pass. Gate other on a row is the ledger's word for gate coder and stays.

## Watch

None: see `unmeasured`. The spot join in `edit_watch.py` stays for old rows.

## Back-out

Revert the commit. Packets that hold a `row_identity` still parse: the key is extra.
