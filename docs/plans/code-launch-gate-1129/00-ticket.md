# Main session starts a second forked code run while the first fork of the same plan still runs

Source: ~/agent-evals/queue/main-session-starts-a-second-forked-code-run-while.md

## Main session starts a second forked code run while the first fork of the same plan still runs
## Context
The main session relayed a ruling to a running code fork by SendMessage, checked git too early, saw no commit, and launched a second code run on the same plan. Both ran at once in one worktree: the second run's fix coder edited four files the first fork was working on, the first fork's edits failed with "file modified since read", and it had to sort out another writer's commit. About 29 minutes of both forks' work overlapped.

## Done when
- A Skill code launch (fresh or resume) on a plan whose code fork from this session is still running is denied with a message to use SendMessage to that fork instead. A test starts a fake live fork for a plan, then a second launch on it, and sees the deny; a launch after the fork ends passes.

## Comments

none
