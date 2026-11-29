---
type: "Change"
change_type: "fixed"
title: "Every criteria section of a ticket is read, not only the first"
description: "A ticket with several criteria sections at one heading level now yields the items of every section, in document order. Before, only the first section was read and checked."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T23:58:12-06:00"}
seq: 7
kind: "fix"
components: ["script/plan-format", "script/queue-ticket-text"]
evidence: ["ticket-criteria-reads-only-the-first-criteria"]
watches: []
test: "tests/scripts/test_verify_prep_queue_ticket.py::CriteriaSectionsTest::test_every_same_level_section_yields_its_items_numbered_in_document_order"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`plan_format.criteria_sections` replaces `criteria_heading_choice`. It returns every criteria section that holds items
at the highest heading level where any section does, in document order. `ticket_criteria` reads the items of all of
them and numbers them through. `queue_ticket_text.criteria_span` takes the first section, as before.

- The level preference is kept: a section at a lower level is not read beside a higher one that holds items.
- Same-level headings with different names are read together. The 2026-11-15 note said that the first in the file wins.
- An empty section beside a filled one is skipped, as before.
- A later section that does not parse now stops with the ticket's file and line. A ticket that passed on its first
  section alone can stop.
- Indented text or an indented bullet before a section's first top-level item now stops with the file and line, in any
  section that is read. It was dropped without a message. The check moved from `queue_ticket_text` to `plan_format`,
  so both readers share one copy.
- The list read before is a prefix of the new list, so each recorded `Ticket #n` keeps its criterion.

Four readers change their result: the drift check in `plan_check.py`, the quote guard of the review loop, `verify-prep`
and `verify-log`. The owner reader gives the same owner; for a ticket that is not a queue item and
names none, it stops on a bad later section. The two queue item readers give the same result for a valid item.

`queue_ticket.py` keeps its refusal of a second criteria heading. It could go for headings at one level only if
`item_context` also cut every section that is read. A heading at another level must still be refused.

## Evidence

A batch ticket with several `Done when` sections had only its first section's items checked. Twelve tickets on this
machine hold more than one criteria section. All are at one level, and no one of them is empty.

## Result

The new tests fail on the old reader and pass on the new one, except the four that pin kept behavior: a criteria
heading nested in a criteria section stops at its line, a lower level is not parsed, the no-items error stays, and the
queue item refuses a lower-level heading.

A sweep over the 1,845 distinct texts of the ticket files and queue items on this machine found no text that parsed
before and stops now: 1,716 parse on both readers. Only the 12 tickets change, to 2 to 16 criteria each.

Six finished plans get new `ticket criterion` rows from `plan_check.py check`: code-gates-1123 0 to 1, code-skill-1122
0 to 1, review-loop-nov23 0 to 2, review-owner-1122 0 to 1, review-put-back-nov25 0 to 1, toolkit-prose-1122 0 to 3.
Each row names the missed criterion by number and text. The plans are left as they are. code-gates-1123 writes
`Ticket #2` for a queue item, and the check reads it as criterion 2.

## Watch

None. No intake number counts ticket criteria.

## Back-out

Revert the commit. Only the first section of a ticket is read again.
