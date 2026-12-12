---
type: "Change"
change_type: "fixed"
title: "Review resume stops when the work tree changed during an ask"
description: "The shared review loop compares the work tree at resume with the snapshot saved when it asked for a ruling, before dispatching a fix."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T08:41:39-06:00"}
seq: 1
kind: "procedure-rule"
asked: "2026-12-12: the user directed the session to fix #392 so review resume does not reapply a manual revert"
components: ["agent/review-loop"]
evidence: ["work incident"]
watches: []
proof: ["2026-12-12 local Git replay: unchanged e3efd329 twice; manual revert 51f932f3 listed example.py; staged and untracked edits f3192331 listed example.py and new.py. The real index and edits survived."]
queue: "392"
---

## Change

`claude/.claude/skills/_shared/review-loop.md` Step 6 saves `ask_tree` in the loop state before handing back user asks. On resume it repeats Step 5's alternate-index snapshot. A mismatch or unavailable comparison blocks the run before a fix pass and requests a fresh review.

## Evidence

work incident

## Result

The Git replay detected a hand revert even though the work tree was clean against HEAD. The shared step covers `/review`, `/review findings=` and `/code` ask resumes. No model run.

## Watch

Check the next reported resume after a manual revert for `resume_refused` and the changed paths.

## Back-out

Revert this change.
