---
type: "Change"
change_type: "added"
title: "queue_ticket script builds a lane ticket with Source lines from queue items"
description: "A new queue_ticket script builds a lane ticket from queue items and carries each item's Source line into the ticket."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T21:49:53-06:00"}
seq: 5
kind: "fix"
components: ["script/queue-ticket"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_queue_ticket.py::QueueTicketTest::test_a_ticket_built_from_several_session_items_reads_session"
---

## Change

New `tools/queue_ticket.py` and `lib/queue_ticket_text.py` write a lane ticket from queue items: one Source line per item, each item's text under its title, one criteria list in item order. The script reads the ticket back and stops, with nothing written, when a criterion or a source differs from the items' own. `plan_format.criteria_heading_choice` is extracted from `ticket_criteria`, so the script and the plan reader share one heading choice. `plan_format.named_queue_items` and `plan_format.queue_source_path` are extracted from `criteria_owner`, so the script's source check and the owner reader count the same items; the `check_sources` docstring names that reader. The `verify-prep` exit 4 message names the script for queue items, beside the tracker fetch.

## Evidence

Incident: a lane ticket copied the criteria of four session-written queue items with no Source line, so the owner check read `user` and a master merge waited on the user.

## Result

The four items of the incident build one ticket that reads `session`; one human-written item keeps `user`. Over the real queue the script builds 1672 of 1796 items; the stops are 100 items with no criteria heading, 23 with prose beside the criteria list and 1 with an empty criteria section. The owner reader is unchanged.

## Watch

—

## Back-out

Revert the change; a lane writes its ticket by hand again.
