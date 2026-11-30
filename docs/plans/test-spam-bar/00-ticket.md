# Ticket

Source: ~/agent-evals/queue/test-reviewer-and-coder-ask-for-a-test-only-for-a.md

---
type: "QueueItem"
title: "Test reviewer and coder ask for a test only for a likely costly bug"
description: "Cuts test spam in work repos at its source: 1,090 fixed test findings in weeks 44 to 47."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T07:15:49-06:00"}
kind: "live-edit"
status: "queued"
rank: 100066
blocked_by: []
source: "findings/2026-11-22-most-tests-the-reviewers-ask-for-land-on-simple-or.md"
work_evidence: "data-ingest/fixed-test-findings.txt: test-gap and weak-assertion fixes per review run 0.16-0.27 in ISO weeks 39-43 -> 0.40-0.58 in weeks 44-47 (1,090 fixed in weeks 44-47)"
components: ["agent/test-reviewer", "skill/coder-core"]
not_dup: "the likely-bug bar covers the code reviewer's behavior findings; this puts the same bar on test-gap findings and the coder's new-test rules"
---

## Context

User, 2026-11-30: a much stricter test policy. Finding 2026-11-22: 24 of 30 test-gap asks hit low-risk functions, 0 of 30 shown to catch a bug. Counter-evidence: findings 2026-11-21-a-plan-test-budget (10 fewer planted bugs) and 2026-11-22-tests-the-reviewer-asks-for-on-low-complexity-code. The user ruled a 1-to-1 line cap too restrictive on 2026-11-22: do not bring it back.

Wording that forces tests: coder-core, a new test before each bug fix; docs/toolkit-script-rules.md, add a test that fails without the change, and walk every state and verb; test-reviewer gap findings with no bar.

What it lets the toolkit delete: those lines.

## Done when

- Rule-meter arms: the new text drops a rare-case gap and keeps a likely costly one, against the old text.
- The planted-bug counts of both texts are reported before the user lands it.
