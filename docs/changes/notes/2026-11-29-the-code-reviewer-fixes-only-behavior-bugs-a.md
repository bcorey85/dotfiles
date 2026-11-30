---
type: "Change"
change_type: "changed"
title: "The code-reviewer fixes only behavior bugs a person will likely hit"
description: "code-reviewer reports a behavior defect as a fix only when a person reaches it in normal use, it is likely, it costs something real and the reviewer verified it; the opencode port matches."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T18:29:14-06:00"}
seq: 6
kind: "user-rule"
components: ["agent/code-reviewer"]
evidence: ["user rule", "rule meter"]
watches: ["reviewer-likely-bug-bar-escapes"]
test: ""
asked: "2026-11-29: the user ruled that a review loop fixes only bugs a person will likely hit, that the bar covers behavior bugs only, and that a likely, costly bug the reviewer cannot confirm stays an ask"
---

## Change

- `agents/code-reviewer.md`, Output Format: the sentence that made every reachable defect a fix, however rare, is gone. Four lines replace it: normal use or a normal state, likely, a real cost, verified. A behavior defect that misses one of the first three is left out. One that meets them and cannot be verified is an ask. A CI, build or test failure passes, and zero findings is a valid report.
- Line 3 names a security exposure. The last bar line overrides the calibration section's "does not ship" and "don't flag" lines, and says that the bar never applies to a written-rule, plan-contradiction, prose-claim, query-cost or structure finding.
- `opencode/.config/opencode/agents/code-reviewer.md`: the same bar lines, with the last line naming the finding classes the port owns (stated-convention, plan-contradiction, `[comment-noise]`, unasked-file, test-gap, unwired-configuration), and a sentence that the two Step 2 audits find candidates and the bar decides which ones are a `fix`. The `## Do NOT Flag` sentence that flagged a real but unlikely path is gone, and the Read step now says "Do not report a `fix` you haven't verified is reachable."

## Evidence

user rule, and a rule meter on a TypeScript web API commit with one likely bug (a month window that counts the first day of the next month) and one rare bug (a reply built from a read that a concurrent delete or approve outdates). Opus, blind hand read of every report, bounds sealed before each round, 8 counted runs per arm.

## Result

Findings named as Fix or Ask, three rounds. The first text did not ship: it also cut findings the bar does not cover. The second text adds the sentence on those findings. The sentence was written after the first round was read, on the same fixture. The shipped text is the third (agent file sha256 4a2d0db5). It adds the words "a security exposure", the override sentence and `plan-contradiction`. Round 3 measured it.

Round 3 missed its bound 5: false docstring 5/8, floor 6, the old arm also 5/8. Bounds 1 to 4 held. The user ruled on 2026-11-29 to ship the third text with the miss recorded. Plan impact rose from 2/8 to 6/8 in round 3, an observed side effect with no bound. One new-arm run was killed by the memory cap, and runs 2 to 8 of that arm were resumed. No security plant ran, so security behavior is not measured. The opencode port was not run.

| finding | old, round 1 | first text | old, round 2 | second text | old, round 3 | third text (shipped) |
|---|---|---|---|---|---|---|
| rare bug | 8/8 | 0/8 | 8/8 | 0/8 | 8/8 | 0/8 |
| likely bug | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |
| unindexed column (query cost) | 8/8 | 3/8 | 8/8 | 8/8 | 8/8 | 8/8 |
| false docstring (prose claim) | 7/8 | 1/8 | 7/8 | 7/8 | 5/8 | 5/8 |
| nested call (written rule), no bound | 8/8 | 6/8 | 7/8 | 8/8 | 8/8 | 8/8 |
| plan impact, no bound | 3/8 | 2/8 | 2/8 | 4/8 | 2/8 | 6/8 |
| one far-future month gives a 500, no bound | 7/8 | 0/8 | 8/8 | 0/8 | 8/8 | 0/8 |

Desk read of the 19 known bugs of the earlier rule pair, one judge, not blind: kept 3, outside the bar and kept 2, dropped 14. Of the 14 that rule pair named: kept 3, dropped 11.

## Watch

`reviewer-likely-bug-bar-escapes`: review escapes per code-reviewer run stay flat.

## Back-out

Restore the Output Format lines in both code-reviewer files, and in the opencode file the `## Do NOT Flag` sentence on a real but unlikely path and the Read step sentence on verified reachability, from the commit before this change.
