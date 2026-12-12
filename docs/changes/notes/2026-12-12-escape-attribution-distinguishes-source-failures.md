---
type: "Change"
change_type: "fixed"
title: "Escape attribution distinguishes source failures from absent credit"
description: "Unreadable credit and review streams no longer silently turn escaped defects into pre-credit findings."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:30-06:00"}
seq: 7
kind: "fix"
components: ["script/escape-rows", "script/prod-escape"]
evidence: ["reproduction"]
watches: []
test: ""
---

## Change

Read and index the findings stream once and distinguish absent files from read failures. Preserve the available facts and return a failed row when attribution cannot be determined. Allow other sessions’ runs only for named credit labels; store new CLI labels explicitly. Share the review-findings path resolver with prod attribution.

## Evidence

Scratch CLI runs with a torn credit store and a directory in place of the review stream returned 4 and wrote the available escape rows. A no-run session did not borrow another session’s run; a review-loop label did.

## Result

Unreadable credit and review streams no longer silently turn escaped defects into pre-credit findings.

## Watch

-

## Back-out

Revert the changed paths together.
