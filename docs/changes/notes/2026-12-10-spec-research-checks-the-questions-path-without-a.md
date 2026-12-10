---
type: "Change"
change_type: "fixed"
title: "Spec research checks the questions path without a search"
description: "Spec research distinguishes a removed questions file from an excluded search result."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T00:07:33-06:00"}
seq: 1
kind: "fix"
components: ["agent/spec-research"]
evidence: ["reproduction"]
watches: []
test: ""
proof: "2026-12-10 Astra step-7 replay: explicit existing questions file exit 0; absent file exit 1 with cancellation."
queue: "388"
---

## Change

Use a direct file-existence check before writing research. Keep the task directory exclusion on every content search.

## Evidence

In the Astra step-7 replay, the existing excluded-path questions file gave exit 0 and an absent questions file gave exit 1 and cancellation. The replay did not read either file or write output files.

## Result

Research proceeds only if the explicit questions path resolves to a regular file; the search exclusion does not affect this check.

## Watch

-

## Back-out

Revert the step-7 change.
