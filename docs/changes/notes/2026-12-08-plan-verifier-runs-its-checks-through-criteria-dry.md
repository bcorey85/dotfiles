---
type: "Change"
change_type: "fixed"
title: "Plan-verifier runs its checks through criteria_dry_run"
description: "plan-verifier Job 2 runs every Automated Verification command in one criteria_dry_run.py call and reads each CHECK line's rc, never a hand-rolled batch."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T08:06:04-06:00"}
seq: 1
kind: "fix"
components: ["agent/plan-verifier"]
evidence: ["work logs"]
watches: []
test: ""
---

## Change

`agents/plan-verifier.md` Job 2's Automated Verification block now names one command, `criteria_dry_run.py <plan>/spec.md --repo <repo>`, and maps its verdicts: `GREEN` passes; `RED`, `BROKEN`, `ENV` or a `FLAG` fails; `CLOSING` is not run. It forbids hand batching and a pass without a `CHECK` line.

## Evidence

work logs: two plan-verifier runs batched their checks through a helper that read an empty PIPESTATUS, so silent checks showed no exit code; one reported 14 checks passed without reading any (queue #188).

## Result

The script already runs each command, keeps its exit code, and reads negated checks correctly. A scratch run on agent-evals `docs/plans/scout-sources-1129/spec.md` printed 28 CHECK lines with real rc values, including an `rg` absence check read as GREEN at rc=1. Procedure rule: its proof is the first real /close-branch verifier run that shows CHECK lines.

## Watch

-

## Back-out

Restore the two-line Automated Verification block in `agents/plan-verifier.md` and its row hash a01aa387 in `docs/rule-anchors.md`.
