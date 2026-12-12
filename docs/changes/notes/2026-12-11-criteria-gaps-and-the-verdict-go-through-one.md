---
type: "Change"
change_type: "changed"
title: "Criteria gaps and the verdict go through one shared record_verdict"
description: "Criteria gaps and the verdict are written by verifier_rows.record_verdict, shared by review_driver and a new record verb; the escapes verb and log-escape are deleted."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T17:43:22-06:00"}
seq: 14
kind: "fix"
components: ["script/verifier-rows", "script/review-driver", "script/log-escape"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_record_turns_a_markdown_report_into_rows_and_a_state_result"
---

## Change

verifier_rows.record_verdict writes the criteria gaps and the verdict. review_driver calls it, and a new verifier_rows.py record verb calls it too. The escapes verb and telemetry/log-escape are deleted. The escape-ratchet consumers line no longer names the two scripts.

## Evidence

tests/scripts/test_verifier_rows.py and test_toolkit_self_location.py cover the shared function and the record verb.

## Result

One code path writes gaps and the verdict for both callers.

## Watch

-

## Back-out

Revert the record_verdict function and record verb, and restore the escapes verb and telemetry/log-escape.
