---
type: "Change"
change_type: "fixed"
title: "Verifier recognizes a ticket prefixed fallback criterion"
description: "The verifier treats a ticket-prefixed criteria-file ID as its assigned fallback label, without conflating numbered ticket labels."
generated: {"by": "pi/gpt-5.4", "at": "2026-12-10T00:33:52-06:00"}
seq: 2
kind: "fix"
components: ["script/verifier-rows"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_review_driver_pi.py::PiReviewTest.test_ticket_prefix_covers_the_criteria_file_id_used_as_ticket_fallback"
queue: "375"
---

## Change

`claude/.claude/scripts/lib/verifier_rows.py` recognizes a ticket prefix only for IDs both the criteria file and the ticket fallback actually assigned. It uses `claude/.claude/scripts/lib/markdown_spans.py` to unwrap the leading span before checking the ID. A genuinely missing ID produces one missing row even when both sources list it.

## Evidence

incident

## Result

A scripted Pi CLI reply with `Ticket AC1` yielded a done row followed by two missing `AC1` rows on the old tree. The command now reports only the one genuine gap for the omitted `AC2`, including when the verdict item starts with emphasis markup. A numbered ticket criterion remains a separate label, and a plan-only run does not accept the ticket prefix.

## Watch

-

## Back-out

Revert the commit.
