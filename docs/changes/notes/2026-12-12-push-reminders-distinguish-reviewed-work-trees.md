---
type: "Change"
change_type: "fixed"
title: "Push reminders distinguish reviewed work trees from unreviewed commits"
description: "A stale push reminder identifies credit that matches uncommitted work or a different review base without accepting it for HEAD."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T16:00:35-06:00"}
seq: 44
kind: "fix"
components: ["script/push-branch"]
evidence: ["work incident", "tests"]
watches: []
test: ""
asked: "2026-12-12: the user requested a joint investigation of #383 and #391."
queue: "383"
---

## Change

`claude/.claude/scripts/tools/push_branch.py` checks the work tree when HEAD lacks matching credit for a code change. If the work tree matches, the reminder points to uncommitted files and check rewrites. For an explicit base, it can also identify a match against another recorded base. An unreadable comparison gets a separate reminder. None of these diagnostics grants credit or changes what gets pushed.

## Evidence

work incident, tests

## Result

An isolated Git replay ran the full check with Ruff, recorded loop credit and ran the push dry run. A formatter rewrite and a partial commit matched the work tree only. Committing the exact reviewed changes matched HEAD, including new files. A narrow review matched its own base but not master. Restoring the rewrite or editing reviewed bytes did not earn credit. All 180 focused tests passed. No new test: the change explains an existing decision without changing it.

## Watch

For another reported mismatch, distinguish the work tree, the pushed commit and the review base before attributing it to a file being untracked.

## Back-out

Revert this change.
