---
type: "Change"
change_type: "fixed"
title: "Match verifier verdicts to their dispatched source labels"
description: "Ticket verdicts cannot silently cover separate criteria-file IDs, and both dispatch paths name the decision log for sign-offs."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T08:56:01-06:00"}
seq: 2
kind: "fix"
components: ["agent/plan-verifier", "skill/close-branch"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_driver_pi.py::PiReviewTest.test_ticket_rows_do_not_verdict_separate_criteria_file_ids"
asked: "2026-12-12: The user selected issue 375 to finish the verifier label and sign-off handoff fix."
---

## Change

`claude/.claude/skills/_shared/review-loop.md` lists ticket and comment labels separately from the remaining criteria IDs. Both it and `claude/.claude/scripts/lib/verifier_rows.py` point the verifier to the task decision log when present. Match only the leading label of each row. Accept Ticket/AC1 and Ticket AC1 only when AC1 itself was dispatched as the ticket fallback.

## Evidence

The review_driver.py CLI replay with a numbered ticket and Ticket **AC1** reported no gaps before the change, even though the separate file criterion had no verdict.

## Result

The replay now reports AC1 missing. A ticket without a criteria section and a Ticket/AC1 verdict left only AC2 and AC3 missing. Its dispatch named the task folder’s 03-decisions.md. No model behavior was measured.

## Watch

-

## Back-out

Revert the dispatch and matching changes together.
