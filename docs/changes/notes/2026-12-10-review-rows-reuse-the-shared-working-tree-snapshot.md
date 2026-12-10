---
type: "Change"
change_type: "changed"
title: "Review rows reuse the shared working-tree snapshot"
description: "The review row logger no longer builds its own scratch Git index."
generated: {"by": "pi/gpt-5.3-codex", "at": "2026-12-10T00:15:50-06:00"}
seq: 2
kind: "fix"
components: ["script/log-review-finding"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_log_review_finding.py::ReviewSnapshotTest.test_a_dirty_tree_is_saved_as_a_commit_on_head_and_the_index_and_working_tree_do_not_change"
---

## Change

`claude/.claude/skills/review/log-review-finding` uses `claude/.claude/scripts/lib/worktree_snapshot.py` for the tree ID both when it counts changed lines and when it saves a review snapshot.

## Evidence

census

## Result

One scratch-index implementation includes untracked files without touching the user's index. The logger keeps its existing ID output on stdout and its row fields.

## Watch

None.

## Back-out

Revert the commit.
