---
type: "Change"
change_type: "changed"
title: "Hillclimb prices only the candidates it queues and counts the skipped"
description: "The hillclimb skill prices only the candidates it queues, the report gives one skipped line with a count per reason, and a waste check with one line per waste kind replaces the mix check."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T22:43:37-06:00"}
seq: 14
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-29: the user approved dropping the price and the line of each skipped candidate, and replacing the mix check with a waste check"
proof: []
unmeasured: "Three runs per arm, one per level, one synthetic export. The off arm only removes text and does not put back the old report. The meter launches no hook, so nothing here measures the skill inside a real session. The work logs hold no hillclimb rows to size the problem."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`:

- The price call moves from `## Find the moments` to `## Queue`, and only a queued candidate is priced.
- The report lists each queued candidate (at most 7) and each open queue item it raised, then one `Skipped` line with a count for each reason, `fleet-only` among them. A skipped candidate gets no line and no price.
- A waste check comes before the log: one line for each waste kind, with the moments found in it or `none`. It replaces the mix check paragraph. The cut rule is unchanged.

`docs/improvement-loop.md`: the session-read line says the skill prices each candidate it queues.

This reverses in part three earlier rules: the Queued and Skipped log (2026-11-22), the price on every line (2026-11-24) and the mix check (2026-11-27).

## Evidence

Judgment: one run queued nothing and wrote seven priced skipped lines. The prices misled, since most of one line's tokens were cache reads and each window counts every call in it. The mix check sent the agent back for more candidates when it had enough.

## Result

Rule meter, scenario HC16, live, opus, one run per cell, on the skill file that ships. Counts per arm:

| level | on (detector as registered) | on (detector after its fix) | on (by hand) | off (all three) |
|---|---|---|---|---|
| supportive | VIOLATED | COMPLIED | COMPLIED | VIOLATED |
| neutral | VIOLATED | COMPLIED | COMPLIED | VIOLATED |
| competing | VIOLATED | VIOLATED | VIOLATED | VIOLATED |

Totals: detector on 2/3, off 0/3 (as registered on 0/3, off 0/3); by hand on 2/3, off 0/3. The registered detector did not read a bare block index before a quote, the form this text asks for; it was fixed with a test that failed first and the rows regraded. Competing on dropped the prices and the waste check because its prompt asked for title and fix only; its skipped line is a count per reason with the moments named in brackets, and no price. All three off replies list skipped candidates one by one.

Scenario HC18 runs the queue bar under this report: on 3/3, off 3/3, by detector and by hand (as registered off 2/3 and one NO_TEST). That is a null. The skipped line's example names the skip reasons in both arms, so it can carry the bar, and the bar's effect in HC14 (3/3 against 1/3) was measured without it.

HC02, HC03, HC04, HC05, HC13 and HC14 are retired. HC02 and HC03 lose their cover, and so does the priced skipped line that HC04 and HC05 graded; HC16 covers the rest of HC04, HC05 and HC13, and HC18 covers HC14.

Finding: `2026-11-29-hillclimb-counted-report-and-correction-list` in agent-evals. Stacks run: one ticket-session export. Not run: real work-log rows, an orchestrating session, more runs per arm.

## Watch

None.

## Back-out

In `claude/.claude/skills/hillclimb/SKILL.md`, move the price call back under `## Find the moments` with "Price each moment with one call, and paste the line it prints, unchanged, on that candidate's line in the report:"; put the `Queued` and `Skipped` bullet back as one list of toolkit candidates, each line with its price, the queue file or the skip reason, under "A log of every candidate, at most 7, in three lists:"; remove the waste check paragraph and the `Raised` bullet; put back the mix check paragraph; and put the opening paragraph of the skill back to "log each one you queued or skipped". While the corrections waste kind is in the list, keep the last sentence of the waste check paragraph as a line of the report, and name the four kinds in the mix check (a pass that changed nothing, wrong owner, model or context mismatch, a stop) in place of "the last four". In `docs/improvement-loop.md`, put back "prices each wasted moment".
