---
type: "Change"
change_type: "changed"
title: "queue_ticket.py writes a ticket from GitHub issues"
description: "queue_ticket.py reads GitHub issue numbers, urls or owner/name#n refs and writes the ticket from the issue; the eng-spec ticket phase names the issue form."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:41:28-06:00"}
seq: 44
kind: "fix"
components: ["script/queue-ticket", "skill/eng-spec"]
evidence: ["tests/scripts/test_queue_ticket.py"]
watches: []
test: "tests/scripts/test_queue_ticket.py::IssueTicketTest::test_labels_are_written_sorted_and_complete_and_hitl_makes_the_owner_the_user"
---

## Change

`queue_ticket.py <ticket> <issue>... [--repo owner/name]` reads each issue with `gh issue view` and writes the ticket: one `Source:` line per issue with its sorted labels, the body under its title, a `## Done when` list when the issue has criteria, and the issue comments. A bare or inline `Done when:` line in the body is read as the criteria. The slug form stays beside it. The eng-spec ticket phase runs the issue form in place of the `Write`.

## Evidence

Tests: tests/scripts/test_queue_ticket.py::IssueTicketTest.

## Result

A ticket from issues reads back with the issue criteria, labels and comments, and nothing is written when any issue cannot be read.

## Watch

-

## Back-out

Revert the commit.
