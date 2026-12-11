---
type: "Change"
change_type: "fixed"
title: "Done-when lists and plan-verifier output rules"
description: "A ticket keeps every Done when item in a numbered, star or blank-separated list, and the plan-verifier body matches its JSON output format."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:54:13-06:00"}
seq: 6
kind: "fix"
components: ["shared/plan-criteria", "agent/plan-verifier"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_queue_ticket.py::IssueTicketTest.test_a_done_when_followed_by_numbered_star_or_blank_separated_items_keeps_every_item"
---

## Change

queue_ticket lifts `Done when:` followed by a numbered list, a `*` list, or items after a blank line into criteria; before, they stayed in the context and an empty `## Done when` made it refuse. The plan-verifier body now says `not_applicable: true` for no criteria, starts each row's `item` with its label, drops the HEAD-in-report sentence, and maps covered or bar-exempt to done, manual to needs-manual and MISSING to missing.

## Evidence

judgment

## Result

A ticket written from a GitHub issue keeps every criterion, and the verifier's instructions no longer contradict its schema.

## Watch

-

## Back-out

Revert the commit.
