---
type: "Change"
change_type: "fixed"
title: "moment_price prices a session from its transcripts"
description: "price --session prices a session id or a subagent id from its transcripts with no ledger, reads the ledger when the id names no transcript, and names a compaction inside a window."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T11:00:00-06:00"}
seq: 1
kind: "fix"
components: ["script/moment-price"]
evidence: ["transcript and ledger comparison"]
watches: []
test: "tests/scripts/test_moment_price.py::test_a_session_is_priced_from_its_transcripts_with_each_call_once, tests/scripts/test_moment_price.py::test_an_agent_id_is_priced_from_its_own_transcript"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`price --session <id>` reads the transcripts of a session id, or the one transcript of a subagent id, and needs no ledger. When the id names no transcript, it reads the ledger as before. A compaction is inside a window when its `compact_boundary` row's time is; it is named in the label, and a compaction request is never priced.

Details: a message id counts once, with the tokens of its last row. A row whose top-level counts are all 0 is priced from its `usage.iterations`. A call starts at the latest time of any earlier user or assistant row of its file, or at its own time when there is none or that time is later.

## Evidence

Measured read-only on 2026-11-30 over three windows: of 5,019 ledger requests 4,979 are in the transcripts, every one with the same tokens. The 40 others all have `query_source` `compact`. No transcript request is missing from the ledger.

Session 4e33adbf, transcript against ledger, three windows from 2026-11-26T10:48:53.500Z:

- to 10:50:00.000Z: transcript 1 call / 142,479 tokens, ledger 2 calls / 282,984.
- to 10:50:43.700Z: transcript 2 calls / 223,655, ledger 2 calls / 282,984.
- to 10:51:00.000Z: transcript 5 calls / 477,948, ledger 5 calls / 528,715.

## Result

The totals differ for two causes, and they account for every token of the difference in all three windows. The compaction request is a ledger row (10:50:43.576Z, 140,505 tokens) and no transcript call; the compaction request is never priced, it is the whole difference in the first window, and it is named only in the third window's label, because the `compact_boundary` row's time (10:50:43.928Z) is after the end of the first two windows. A transcript call starts at the previous row and a ledger row starts at its end minus its duration, so a call near a window's end can be in one total only: 81,176 tokens in the second window (transcript start 10:50:43.642, ledger start 10:50:44.041) and 89,738 tokens in the third (the call ending 10:51:45, ledger start 10:51:00.010).

## Watch

A window that ends near a call's start can price that call in one source and not the other. A window that ends while a compaction runs does not name it.

## Back-out

Revert the change to `moment_price.py` and `lib/transcript_lines.py`; `--session` then reads the ledger only.
