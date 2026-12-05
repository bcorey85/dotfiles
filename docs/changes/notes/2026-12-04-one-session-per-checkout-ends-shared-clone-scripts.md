---
type: "Change"
change_type: "changed"
title: "One session per checkout ends shared-clone scripts and push lines use autostash"
description: "Refuses a second live session starting work in an occupied checkout, deletes the shared-clone and pull_keep_index machinery, and switches push lines to git pull --rebase=merges --autostash && git push -u origin HEAD."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T20:52:37-06:00"}
seq: 14
kind: "user-rule"
components: ["script/pull-keep-index", "script/git-discipline-gate", "script/session-registry", "script/dirty-writers", "script/shared-clones", "script/phase-start", "script/review-loop-held", "script/code-review-start", "script/fix-coder-written", "script/suite-receipt", "rule/global-claude-md"]
evidence: ["user rule"]
watches: []
test: "tests/scripts/test_phase_start.py::PhaseStartTest::test_refuses_when_another_live_session_holds_the_checkout_and_allows_a_linked_worktree"
asked: "2026-12-04: enforce one live session per checkout, delete the shared-clone scripts and pull_keep_index.py, keep collision_retry.py for shared Django test DBs across worktrees, and switch push lines to git pull --rebase=merges --autostash && git push -u origin HEAD."
proof: []
unmeasured: "PL01 rule-meter arms waived by user on 2026-12-04 (Claude Code 5-hour usage limit); scenario PL01 is registered in agent-evals for later runs."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "one-session-per-checkout-ends-the-shared-clone"
---

## Change

- Added `session_registry.checkout_holder_refusal` and wired it into `gates/code_launch_gate.py`, `code/phase_start.py`, and `review/review_loop_main.py` so a second live session starting work in an occupied checkout refuses and names the holder (linked worktrees are their own checkouts and stay exempt).
- Deleted `lib/shared_clones.py`, `lib/dirty_writers.py`, `lib/fix_coder_written.py`, `lib/commit_pathspec.py`, `lib/merge_in_progress.py`, `review/review_loop_held.py`, `tools/pull_keep_index.py`, and their test files. Kept `lib/collision_retry.py` for Django lane worktrees sharing a test DB.
- Removed the holder/own/sessions apparatus from `code/phase_start.py`, the held-file scope and holder reads from `code/code_review_start.py` and the review loop scripts, and the `dirty` verb from `tools/suite_receipt.py`.
- Removed rule 11 (shared-clone bare commits) from `gates/git_discipline_gate.py` and updated rule 1's autostash deny message to name `git -C <repo> pull --rebase=merges --autostash && git -C <repo> push -u origin HEAD`.
- Switched push lines in `claude/.claude/CLAUDE.md` (and its opencode `AGENTS.md` symlink), `claude/.claude/skills/_shared/lane-brief.md`, `tools/land_lane.py`, and `tools/merge_gate.py` to `git pull --rebase=merges --autostash && git push -u origin HEAD`, and updated `docs/rule-anchors.md`.

## Evidence

User ruling on 2026-12-04.

## Result

PL01 rule-meter run waived by user on 2026-12-04 (Claude Code 5-hour usage limit). Full dotfiles suite (`bash tests/run.sh`) passed: 9,137 tests in 291 files, 0 failed, 0 lint errors.

## Watch

None (structural deletion and user-ruled workflow convention).

## Back-out

Revert the commit on `feat/one-session-per-checkout`.
