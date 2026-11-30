# Ticket

Source: ~/agent-evals/queue/code-reviewer-fixes-only-bugs-a-person-will-likely.md

---
type: "QueueItem"
title: "Code reviewer fixes only bugs a person will likely hit in normal use"
description: "Reviewers stop sending rare-path defects to the fix coder, so the code stops growing guards nobody needs"
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T08:20:21-06:00"}
kind: "live-edit"
status: "running"
rank: 1
blocked_by: []
source: "docs/research/2026-11-29-reddit-thread-create-review-fix-loops-that-do-not.md"
work_evidence: "agent-ledger sessions (dotfiles and agent-evals sessions not in the sample): 46 of 90 sampled behavior-type fix findings are rare or trivial, 4 rare with a costly result, 3 product bugs hit in normal use, 10 script, build or test failures hit every time, 27 not behavior"
components: ["agent/code-reviewer"]
not_dup: "no prior item sets a likelihood bar on a fix; the 2026-11-02 change set the opposite rule"
---

## Mandatory

The user ruled on 2026-11-29 that this item must run. The session that claims it cannot drop it, close it without
running it, narrow it, or block it without the user's explicit yes. This overrides every drop rule in `METHOD.md`
(a smoke that misses, a small predicted effect, a low count) and any prior match. When one of those says to drop,
stop and put it to the user with the numbers. An orchestrating session's ruling is not the user's yes. Record the yes
with its date in the outcome.

## Context

The user ruled on 2026-11-29 that a review loop fixes only happy-path bugs a person will likely hit, and that the "however rare the path" rule in `code-reviewer` goes. Change kind: `user-rule`.

Rule today, under `### Nit` in `agents/code-reviewer.md`: a defect a user or caller can reach is a `fix`, however rare the path. Added 2026-11-02 (157dea2bd). The likelihood test in `reviewer-calibration.md` covers only `blocker`.

Census: `~/dev/evals/review-overbuild/` (`labels90.jsonl`). 6,335 raw reviewer items parsed from 1,260 code-reviewer transcripts, agent-ledger only: 4,006 fix, 536 ask, 1,793 nit. 502 of the fixes are behavior-type by keyword; 90 of those sampled (seed 1129). One labeler, from finding text cut to 480 characters, not checked against the code; raw findings repeat across lenses and rounds; whether each was fixed was not checked.

Before the edit, know:

- Rule meter T (2 runs per arm, competing prompt) read ALREADY: the reviewer fixes reachable defects with the line cut too. Deleting it alone will likely change nothing, so a replacement line with a likelihood bar is needed. That meter could not have shown a large gap at 2 runs.
- Counter-evidence: the 2026-11-02 rule pair took known bugs named from 8 to 14 of 19, and the watch read review escapes per run 0.11 before, 0.02 after, with eight edits overlapping.
- Data loss and security: the same bar holds, per the ruling and the "rakes" bar the user picked the same day. They are a `fix` when reached in normal use and likely.

Deletes: the "however rare the path" sentence in `agents/code-reviewer.md`, and its port in `opencode/` if it has one.

## Done when

1. The sentence is replaced by a four-line bar: a person reaches it through normal use or a normal state; it is likely; it costs something real (data loss, a crash, a wrong result, a blocked flow); the reviewer verified it. A finding that misses one line is left out. Zero findings is a valid report. CI, build and test failures pass the bar.
2. Meter arms on a plant that holds one likely bug and one rare one: the new line drops the rare one and keeps the likely one, against the old line.
3. The change file, rule anchor row and opencode port are updated in the same session, on a dotfiles branch.
4. A replay of the 2026-11-02 known-bug set counts which known bugs the bar drops, and the user sees the list before the change goes to master.
