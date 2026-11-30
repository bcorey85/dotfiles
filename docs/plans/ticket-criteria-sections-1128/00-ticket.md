# ticket_criteria reads only the first criteria section, so later items of a batch ticket are never checked

Source: ~/agent-evals/queue/ticket-criteria-reads-only-the-first-criteria.md

## ticket_criteria reads only the first criteria section, so later items of a batch ticket are never checked
## Context
`ticket_criteria` in plan_format.py returns at the first criteria section that holds items. Reported by the lane-ticket-source-lines lane: the batch ticket gate-false-positives-nov25 has nine `Done when` sections and is read as one, and review-loop-nov23 has seven and is read as one. Reading the code and the two headings lists confirms the early return and the section counts. The criteria file can still hold the other items, so check that path first. Deletes: nothing.

## Done when
- A ticket with several criteria sections at the same level yields the items of each section, numbered in document order, and a test shows it.
- A test covers a ticket with one section under a top-level heading and one nested under it, so the existing preference for the higher-level section is kept or its change is stated.

## Comments

none
