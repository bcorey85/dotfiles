# A passing merge gate lands dotfiles lane branches on master without the user

Source: ~/agent-evals/queue/a-passing-merge-gate-lands-dotfiles-lane-branches.md

Lane branches that pass the suite, verify-branch, change-file, rule-meter and rule-anchor checks merge and push to dotfiles master with no user step.

## Context
User ruling 2026-11-28: dotfiles lane merges no longer wait on the user's approval when a gate passes. Today every dotfiles commit waits on the user (agent-evals CLAUDE.md), so lanes idle on a human step. land_lane.py, on unmerged dotfiles branch fix/land-lane-helper, already merges a moved base and reruns the suite; build on it.

## Done when
- One gate command checks a lane branch: suite green on the merged tree, /verify-branch done, a change file per behavior change with its kind fields, rule-meter counts in Result for any rule edit, rule-anchors check clean. Pass: merge and push master (pull_keep_index first). Fail: print each failed check, no merge.
- Excluded files still go to the user: settings.json, every CLAUDE.md, orchestration.md, and the safety gates (bash-safety-gate, git-discipline-gate, write-edit gate). A branch touching one never auto-merges.
- git-discipline-gate lets the gate's own push through, and no other master push.
- Tests in tests/scripts/ cover pass, each failed check, and an excluded-file branch.
- Proposed CLAUDE.md wording for the global and agent-evals rules goes to the orchestrator; the lane does not edit them.

## Deletes

The user's commit-approval step for lane merges.
