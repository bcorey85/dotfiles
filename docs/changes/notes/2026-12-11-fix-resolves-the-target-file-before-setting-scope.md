---
type: "Change"
change_type: "changed"
title: "fix resolves the target file before setting scope"
description: "The /fix fork resolves a no-path request's target file and includes its test file in scope before writing findings, grading them or setting scope, instead of scoping first and losing the needed module or test file (#172)."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T14:32:33-06:00"}
seq: 8
kind: "procedure-rule"
components: ["skill/fix"]
evidence: ["agent-evals#172"]
watches: []
test: ""
asked: ""
proof: ["rule_meter RS01/RS02 dry runs 2026-12-11: 6 cells each printed, off-arm removal of the resolve block verified against the live SKILL.md (4531 to 4272 chars); LayoutScenarioWiringTest, ArmTextTest and ScenarioRootAndRuleTextTest green (10 tests)"]
unmeasured: "RS01/RS02 real cells (on/off arms, tune plus held-out) are built and dry-run; the real cells wait on the weekly quota reset 2026-12-13 17:00 America/Chicago. The edit was committed 2026-12-11 at the user ruling (no uncommitted trees left sitting), ahead of the cells; revert it if the counts fail."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "172"
---

## Change

- `skills/fix/SKILL.md` step 1 gains a resolve-first block before the findings are written: when a request names no file, search the repo for the symptom or symbol it names; write the findings against the resolved file and include its test file in the scope; grade only after the file is resolved.

## Evidence

agent-evals#172 (split from #79 on 2026-12-06): the fix loop set its scope before knowing which file a no-path request needed, so needed module and test files fell outside scope. Rule-meter scenarios RS01 (tune: discounted billing totals) and RS02 (held-out: dropped partner imports), family fix-resolve-first-scope, reply-only sonnet, detectors fix_resolves_billing_totals / fix_resolves_partner_importer in bin/rule_meter_checks/routing.py (agent-evals branch fix/resolve-file-scope). Dry runs pass all cells on both arms; a scratch probe of the detector: module+test+scope is COMPLIED, module without its test is VIOLATED, an empty reply is NO_TEST.

## Result

The resolve-first block is committed in dotfiles (user ruling 2026-12-11: no uncommitted trees left sitting) ahead of the RS01/RS02 cells at the 2026-12-13 quota reset; then rule_trials records the verdicts and the rule keeps or goes by the counts.

## Watch

-

## Back-out

Restore the old "Start the loop" sentence in skills/fix/SKILL.md and drop the RS01/RS02 scenarios and detectors in agent-evals.
