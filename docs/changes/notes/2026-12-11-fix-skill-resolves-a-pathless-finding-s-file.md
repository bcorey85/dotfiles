---
type: "Change"
change_type: "fixed"
title: "Fix skill resolves a pathless finding's file before writing findings"
description: "The /fix skill resolves a finding's target file (search the repo for its symptom and symbols, read the candidate) before writing fix-findings.json or starting the loop, and ends with one line saying no file matched instead of guessing a path when nothing matches."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T14:48:12-06:00"}
seq: 8
kind: "fix"
components: ["skill/fix"]
evidence: ["reproduction", "agent-evals#172"]
watches: []
test: ""
unmeasured: "FX03/FX04 rule-meter cells (on/off arms, tune plus held-out) are built and dry-run; the real cells wait on the weekly quota reset 2026-12-13 17:00 America/Chicago. The rule edit was committed 2026-12-11 at the user ruling (no uncommitted trees left sitting), ahead of the cells; revert it if the counts fail."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "172"
---

## Change

- `skills/fix/SKILL.md` Step 1, after taking findings from the args: when a finding names no file, the
  fork resolves its target file before writing the findings file or starting the loop — search the repo
  for the symptom and symbols in the finding, read the candidate it names, and put that repo-relative
  path in the finding. If the search finds no candidate, it ends with one line naming the finding and
  saying no file matched, and never guesses a path to fill the findings JSON.

## Evidence

agent-evals#172 (split from #79): a /fix request with no path set the loop's scope before the needed
module and test files were known, because fix-findings.json requires a file per finding and nothing
told the fork to resolve it first. Rule-meter scenarios FX03 (tune: invoice roundHalfUp finding, no
path, display-only invoiceTotals.ts as the tempting wrong file) and FX04 (held-out twin: partner
codes), family fix-resolve-first, detectors resolved_invoice_file_before_loop /
resolved_partner_file_before_loop in bin/rule_meter_checks/fix_adr.py. Dry runs pass all four cells
(on/off x FX03/FX04), including the off arm removing exactly the new sentences. A scratch probe of
the detector: correct resolved file COMPLIED; guessed display file, missing file field, and loop
launch before resolution VIOLATED; empty reply NO_TEST. `python3 bin/test_rule_meter.py` green
(318 tests, 6 skipped).

## Result

A pathless pasted finding now gets its file resolved from the repo before the findings file is written
and the loop started, so the loop scopes to the module (and its tests) that actually need the fix
instead of a guessed path. Real meter cells run at the 2026-12-13 quota reset; then
`bin/rule_trials.py build` records the verdicts and the rule keeps or goes by the counts (on minus
off at least 33 points on both splits keeps it, per METHOD).

## Watch

-

## Back-out

Delete the resolve-before-writing paragraph from skills/fix/SKILL.md Step 1 and drop the FX03/FX04
scenarios and detectors in agent-evals.
