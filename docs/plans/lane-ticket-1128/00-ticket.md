# A lane ticket that copies queue items without Source lines reads as user-owned and stops a merge

Source: ~/agent-evals/queue/a-lane-ticket-that-copies-queue-items-without.md

## Context
The land-orphan-branches ticket copied the Done when of four session-written queue items and named none of them. `plan_check.py owner` printed `user`, so two session rulings read as invalid and a master merge waited on the user. On a scratch copy with four `Source:` lines added, the check printed `session`.

This item does not rewrite any existing ticket or ruling. Deletes: nothing.

## Done when
- The step that writes a lane ticket from queue items adds one `Source: ~/agent-evals/queue/<slug>.md` line per item when the ticket is created, before any ruling.
- A test: a ticket built from several session-written items reads `session`; one human-written item among them keeps `user`.

## Comments

none
