---
type: "Change"
change_type: "removed"
title: "The batch-reads nudge hook is removed"
description: "The hook that told the model to batch its reads after three single-read responses in a row is removed, with its settings entry."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:28:19-06:00"}
seq: 11
kind: "user-rule"
components: ["script/batch-reads-nudge"]
evidence: ["census"]
watches: []
asked: "2026-12-07: approved cutting the batch-reads nudge and its settings entry after the counts showed no lift"
---

## Change

`gates/batch_reads_nudge.py` and its PostToolUse entry on Bash, Read, Grep and Glob are removed. No text is added after three single-read responses in a row, in the main session or in a coder. The hook had no test file.

## Evidence

census

## Result

Work logs (hook-fires, transcripts since 2026-08-31, toolkit sessions filtered out): the hook ran 334,095 times and spoke 5,290 times. The work logs hold no row per fire, so they cannot say what the next response did.

Agent-ledger sessions on the home machine, next response after a fire: main 1596 fires, batched two or more reads 70 (4.4%), one read again 913 (57%); coder 1004 fires, batched 86 (8.6%), one read again 562 (56%).

Control on the same sessions, the response after a third single read in a row: main 45 of 1387 batched with the nudge (3.2%) against 4 of 100 with none (4.0%); coder 44 of 825 (5.3%) against 2 of 41 (4.9%); other subagents, where the hook never fires, 177 of 3344 (5.3%). The nudge shows no lift.

The note of 2026-09-23 that added the hook states its effect as unmeasured. The HOLD finding of 2026-10-12 rests on calls per response before and after the hook went live (1.105 to 1.322), with no control and with sessions twice as long after the split.

A dependent-chain skip was built first and dropped on the cut ruling: replayed over the agent-ledger fires it cut main fires from 1457 to 1125 and coder fires from 876 to 766.

Finding: 2026-12-07-the-batch-reads-nudge-does-not-raise-batching, in agent-evals.

## Watch

-

## Back-out

restore the script from 86e53fdf3 and add its PostToolUse entry (matcher Bash|Read|Grep|Glob, timeout 5) with settings_hook.py
