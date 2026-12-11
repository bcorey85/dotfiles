---
type: "Change"
change_type: "fixed"
title: "Run a recorded branch review with Pi and an explicit Astra model"
description: "Pi reviewers can use Astra inside the standard review loop rather than handing the push gate a standalone opinion."
generated: {"by": "pi/codex", "at": "2026-12-09T18:39:39-06:00"}
seq: 6
kind: "fix"
asked: "2026-12-09: Support Astra in the review that earns branch push credit."
components: ["agent/review-loop"]
evidence: ["reproduction"]
watches: []
test: ""
---

## Change

Select Pi with `--harness pi --model openai-codex/gpt-6.2-astra`. Read-only reviewers share a temporary tracked diff for the round and can page through it without shell access. Pi receives the requested output schema; the driver parses the reply before using it.

## Evidence

A standalone Astra review of a branch supplied no review credit. The driver previously accepted only Claude Code and Antigravity.

## Result

Astra can run the review roles inside the driver. The same loop decides whether the reviewed tree earns credit; neither an ad hoc review nor a failed driver run is sufficient.

## Watch

-

## Back-out

Remove the Pi adapter and its driver option. No credit or push-gate rule changed.
