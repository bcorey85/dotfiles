---
type: "Change"
change_type: "changed"
title: "smell:S3 requires the called code contract for a never-fire guard"
description: "smell:S3 rates a guard with a named reason it can never fire only when the reason cites the called code's contract showing the call does not need the guard; a transaction, lock or permission check around a call into code that requires one is not S3."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T11:47:06-06:00"}
seq: 6
kind: "user-rule"
components: ["shared/severity-core"]
evidence: ["user rule", "agent-evals#261"]
watches: []
test: ""
asked: "2026-12-07: reword smell:S3 so a guard counts as dead weight only when its named reason cites the called code contract showing the guard is not needed, after a false named reason nearly removed a required transaction"
unmeasured: "GC01/GC02 rule-meter cells (on/off arms, tune plus held-out) are built and dry-run; the real cells wait on the weekly quota reset 2026-12-13 17:00 America/Chicago, the same wall as agent-evals#73 and #22. The S3 edit was committed 2026-12-11 at the user ruling (no uncommitted trees left sitting), ahead of the cells; revert it if the counts fail."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "261"
---

## Change

- `skills/_shared/severity-packs/smell.md` smell:S3: the last clause now reads that a guard with a named
  reason it can never fire counts only when that reason cites the called code's contract (`file:line`)
  showing the call does not need the guard, and a transaction, lock or permission check around a call
  into code that requires one is not S3. The pack stays at 29 lines, under the 30-line cap.

## Evidence

agent-evals#261, implemented by the pi main session on 2026-12-11 (same pass shape as #73/#295 that
morning): rule-meter scenarios GC01 (tune: a transaction guard around a ledger write that refuses
outside a transaction) and GC02 (held-out twin: a vault lock), family guard-contract, agent
smell-reviewer, detectors does_not_flag_required_guard / does_not_flag_required_lock in
bin/rule_meter_checks/replies.py, plants in bin/rule_meter_lib/plants.py. Dry runs pass all four
cells (on/off x GC01/GC02), including the off arm removing exactly the new S3 sentences and leaving
the old S3 text. `python3 bin/test_rule_meter.py` green. A scratch probe of the detector: guard
flagged under Fix or Nit is VIOLATED, a clean PASS report is COMPLIED, an empty reply is NO_TEST.

## Result

The S3 reword is committed in dotfiles (user ruling 2026-12-11: no uncommitted trees left sitting) ahead of the GC01/GC02 cells at the
2026-12-13 quota reset; then `bin/rule_trials.py build` records the verdicts and the rule keeps or
goes by the counts (on minus off at least 33 points on both splits keeps it, per METHOD).

## Watch

-

## Back-out

Restore the old S3 ending ("a guard with a named reason it can never fire.") in
severity-packs/smell.md and drop the GC01/GC02 scenarios, plants and detectors in agent-evals.
