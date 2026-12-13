---
type: "Change"
change_type: "fixed"
title: "Clear old fix statuses on log-only resume"
description: "Start the log-only resume with an empty findings list in loop-end state so old fixes at the same path and line cannot mark the new catch fixed."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:44-06:00"}
seq: 30
kind: "procedure-rule"
components: ["skill/review-findings"]
evidence: ["reproduction"]
watches: []
proof: ["The local log_escape.py command run with a cleared loop-end findings list recorded the new pre-credit finding as open."]
---

## Change

Start the log-only resume with an empty findings list in loop-end state so old fixes at the same path and line cannot mark the new catch fixed.

## Evidence

The local log_escape.py command run with a cleared loop-end findings list recorded the new pre-credit finding as open.

## Result

Start the log-only resume with an empty findings list in loop-end state so old fixes at the same path and line cannot mark the new catch fixed.

## Watch

-

## Back-out

-
