---
type: "Change"
change_type: "fixed"
title: "A Claude bg-spare no longer blocks herdr worktree removal"
description: "worktree_processes marks processes whose command line carries --bg-spare, and the prune holder check and close wait ignore them, so an idle spare cannot keep a lane worktree alive."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T11:55:21-06:00"}
seq: 7
kind: "fix"
components: ["script/herdr-worktree-prune"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "385"
---

## Change

worktree_processes reads each process's /proc cmdline and marks a Claude Code bg-spare (`--bg-spare` argv token, present in the installed Claude binary) with `bg_spare=True`. `wait_for_processes_to_leave` and `check_process` ignore marked spares when judging whether a process holds a worktree. The lsof fallback cannot see argv, so it marks nothing (fail closed, as before).

## Evidence

Work sighting 2026-12-08: a `claude bg-spare` daemon with its working directory in a lane worktree blocked `herdr-lane-resume --close` removal seconds after the workspace closed; a bg-spare is idle spare capacity no session writes from, unlike a live agent the close already waits out through the herdr agent lists. New tests/scripts/test_worktree_processes.py: a spawned sleeper with `--bg-spare` in argv is marked and a plain sleeper is not; the wait returns at once over a spare-only holder list; check_process returns no keep for a spare holder and a keep for a live one. tests/lint.sh passed on both edited lib files and the test file; test_worktree_processes.py (3 tests) and test_herdr_worktree_prune.py (159 tests) passed through tests/parallel_tests.py from the edited worktree.

## Result

`herdr-lane-resume --close` and `herdr-worktree-prune --remove` no longer stay blocked by an idle Claude bg-spare that respawns into a closing worktree. A live process inside the tree still keeps it, named by pid.

## Watch

-

## Back-out

Revert the `bg_spare` marking in worktree_processes and its two holder filters.
