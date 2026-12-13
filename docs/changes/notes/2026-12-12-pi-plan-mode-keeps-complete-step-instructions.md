---
type: "Change"
change_type: "fixed"
title: "Pi plan mode keeps complete step instructions through execution and resume"
description: "Pi plan mode keeps the action and details of each numbered step in the execution message and saved plan. Only the progress widget shortens it."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:52:39-06:00"}
seq: 56
kind: "fix"
components: ["script/plan-mode"]
evidence: ["local replay"]
watches: []
proof: ["2026-12-12: scratch/527_replay.mjs drove the Pi extension callbacks with a simulated host and Pi's installed TUI. Add and Remove both became Discount code before the change. The replay now preserves both steps and the distinct ends of long steps after a JSON round trip."]
queue: "527"
---

## Change

`pi/.pi/agent/extensions/plan-mode/utils.ts` saves each accepted numbered line without its list marker. `pi/.pi/agent/extensions/plan-mode/index.ts` limits the widget label to 50 columns when rendering it. The execution message, remaining steps and `/todos` use the saved text.

## Evidence

The parser stripped action verbs, stopped at an asterisk and clipped the remaining text before saving it. The two discount-code actions became identical, as did two changes for different stores.

## Result

A seven-step replay kept the opposite actions, both store names, Markdown, a glob and repeated spaces inside code. After step 1 completed, a fresh extension restored steps 2–7 with their original numbers. Completing those steps cleared execution on the next resume. No model ran.

## Watch

Older sessions still have only the labels they saved. This change cannot recover discarded details. The parser still expects one numbered line per step.

## Back-out

Revert the parser and widget changes together. No session migration is needed.
