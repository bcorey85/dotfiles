---
type: "Change"
change_type: "changed"
title: "review_driver logs each harness call's prompt and system append sizes"
description: "Before each claude or agy call the driver prints the prompt and system append sizes in chars to stderr, so a large start-up names its part."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:55:31-06:00"}
seq: 25
kind: "fix"
components: ["script/review-driver"]
evidence: ["work incident"]
watches: []
test: ""
queue: "252"
---

## Change

`invoke_harness` prints `review_driver: <harness> call: prompt N chars, system append M chars` to stderr before the call. The identity map of harness binaries is gone.

## Evidence

work incident

## Result

On a mid-size diff (11 files, +238/-127) a code-reviewer call starts at about 18k tokens; the driver's own prompt is 12.7k chars and reviewers get no system append.

## Watch

-

## Back-out

Revert the commit.
