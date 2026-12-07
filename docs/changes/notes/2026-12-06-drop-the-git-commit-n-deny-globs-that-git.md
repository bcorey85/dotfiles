---
type: "Change"
change_type: "removed"
title: "Drop the git commit -n deny globs that git-discipline-gate already covers"
description: "settings.json no longer denies `git commit -n` by glob; git-discipline-gate denies skipped hooks in a main checkout and judges a linked worktree by its skips_hooks rule."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:00:18-06:00"}
seq: 34
kind: "user-rule"
components: ["script/git-discipline-gate"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: delete the two git commit -n deny globs as part of #99"
proof: []
unmeasured: "Deny count on git commit -n before and after; checked by hand that the gate denies `git commit -n -m x` and `git commit -am x -n` in a main checkout."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `settings.json` permissions.deny: removed `Bash(git commit -n *)` and `Bash(git commit * -n *)`.

## Evidence

User rule, 2026-12-06, closing a #99 done-when part. git-discipline-gate denied both forms in a main checkout when run by hand.

## Result

The gate is the one judge of skipped hooks on commit.

## Watch

Any `git commit -n` that reaches a main checkout's history.

## Back-out

Restore the two deny lines.
