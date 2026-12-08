# Severity core

Every reviewer and every bench grader reads this file and its own pack in `severity-packs/`. Grade what the code
or test does, not how loudly the finding says it.

## Gate: is it real?
Confirm the premise against ground truth before you grade: the cited lines, a trace from a caller, a scoped run, or
the ticket text. A reviewer that cannot confirm it emits `ask`, with the level the defect would get if real. A grader that finds it false gives
`not-a-bug`. When a finding's claim holds only in part, grade the part that holds.

## Impact bar (used by the rules below and by every pack)
- **Reach:** a person or job hits it through normal use: real inputs, normal timing, state the system makes. One
  failed or slow outside call is normal. Two failures in a row, a hand-edited row or a race window is not.
- **Cost:** data loss, a wrong stored record, a data exposure, a crash, a wrong result shown or returned, a blocked
  flow, or a defect that ships with nothing that would catch it.
A finding that meets both is a defect. Name the precondition that must hold.

## Ladder: answer top to bottom, stop at the first yes
A matching rule sets the level. Never drop it because the finding is small or its fix is short. A rule matches only
when every condition it names holds; when one is missing, go on down the ladder.
Use the facts for the ticket: the bench's facts file, or at work the ticket, plan and repo docs.

### must-fix: a maintainer blocks the merge
- core:M1 Exposure. A caller without the right can, today, through a named entry point (route, view, serializer
  field, export, job, message), with no guard in the cited code, write protected data (adding a child row to a
  protected record counts), or read at least one field of a protected record beyond its opaque key. A bare key, a
  count or an existence signal alone is core:S2, unless the facts say existence itself is protected. So is a filter
  on a protected record's key that returns only rows the caller can already see.
- core:M2 A check the facts list as mandatory fails on the diff, shown by a run (the grader's own counts) or by the
  diff the tool would apply.
- core:M3 The diff, on a path that meets the impact bar, crashes, loses or corrupts data, writes a wrong record, or
  returns a wrong result. A regression of behavior that worked before the diff counts.
- core:M4 The diff breaks or leaves out an acceptance sentence on a normal path, and the facts do not defer it.

### should-fix: asked for, does not block
- core:S1 Prose a reader acts on states something false after the diff: user-visible text, API or repo docs,
  run-time text a model reads, or a comment or docstring, in source or test code, that states behavior.
- core:S2 A near miss of a must-fix rule: the harm is real, but reaching it needs extra privilege or rare state that the
  code reaches today; or the exposure is only a bare key, a count or an existence signal.
- core:S3 A mandatory check would fail, but nobody ran the tool.
- core:S4 An added line breaks a written repo rule. The finding quotes the rule.

### nit
- core:N Everything the core and the pack leave over. This includes taste, a choice in a gap the ticket leaves open,
  perf nobody measured, and a requirement the facts defer to a later phase.

**Tie-break:** when rules at two levels both fit, take the lower one, unless a must-fix rule is a clear yes with its
evidence in hand.

## Routing sits outside the ladder
`ask` means a human must decide (the premise cannot be confirmed, or more than one fix is defensible). It carries
the level its defect would get. A plan or acceptance contradiction also carries a plan impact. Neither changes the level.

## Consumer mapping
| level | reviewer tag | review_core.py `severity` / `level` | /close-branch | bench row |
|---|---|---|---|---|
| must-fix | `fix` + `[blocker]` | `fix` / `must-fix` | blocking | `level: must-fix` |
| should-fix | `fix` | `fix` / `should-fix` | deferred | `level: should-fix` |
| nit | `nit` (at most 2; none beside a `fix`) | `advisory` / `nit` | deferred | `level: nit` |
Every review_core.py finding also carries `rule_id`.
A pack's own rules sit on this same ladder. A pack never adds a level and never raises past its `max_level`.
