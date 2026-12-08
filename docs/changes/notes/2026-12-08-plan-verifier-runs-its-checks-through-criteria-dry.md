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

`agents/plan-verifier.md` Job 2's Automated Verification block now names one command, `criteria_dry_run.py <plan> --repo <repo>` on the dispatch's plan file, and maps its output: `GREEN` passes; `RED`, `BROKEN`, `ENV`, `UNPARSED`, `SKIPPED`, a `FLAG` or any other output fails; `CLOSING` is not run. Items tagged N/A, none, CI-verified or human-only are not checks, and the verifier runs each Agent-run item itself. Any other listed command with no `CHECK` line fails. It forbids hand batching of the script's commands and a pass for one without a `CHECK` line. The scope table and the `failed-check` evidence rule match, and the opencode port carries the same rule.

## Evidence

work logs: two plan-verifier runs batched their checks through a helper that read an empty PIPESTATUS, so silent checks showed no exit code; one reported 14 checks passed without reading any (queue #188).

## Result

The script already runs each command, keeps its exit code, and reads negated checks correctly. A scratch run on agent-evals `docs/plans/scout-sources-1129/spec.md` printed 28 CHECK lines with real rc values, including an `rg` absence check read as GREEN at rc=1. Procedure rule: its proof is the first real /close-branch verifier run that shows CHECK lines.

## Watch

-

## Back-out

Restore the two-line Automated Verification block, the scope table row and the `failed-check` line in `agents/plan-verifier.md` and in the opencode port, and their row hashes in `docs/rule-anchors.md` (a01aa387 for the block).
