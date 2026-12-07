---
type: "Change"
change_type: "removed"
title: "Delete the old review loop modules, tests, and dead gate imports"
description: "Deletes 63 unreachable old-loop modules (61 under review/, code_review_start.py, waiting_review_launch.py) and their 35 test files, and updates surviving callers and gates."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T17:01:00-06:00"}
seq: 19
kind: "user-rule"
components: ["script/review-core", "script/code-wait", "script/code-relay", "script/git-discipline-gate", "script/fork-write-scope"]
evidence: ["user ruling"]
watches: []
asked: "2026-12-06: delete the old review loop once /code and /fix move onto review_driver.py."
---

## Change

- Deleted 61 unreachable modules under `claude/.claude/scripts/review/`, `claude/.claude/scripts/code/code_review_start.py`, and `claude/.claude/scripts/gates/waiting_review_launch.py` (found by AST import-graph walk), along with 35 test files that tested only deleted code.
- Trimmed `claude/.claude/scripts/review/review_loop_prompts.py` to only the helpers `review_driver.py` uses.
- Trimmed `claude/.claude/scripts/code/code_wait.py` to the `agent` verb and shared run-folder helpers (removing its `review` verb and all `review/` imports).
- Updated `claude/.claude/scripts/code/code_relay.py` to check `reviewed_tree` and `<run folder>/review-result.json` instead of `handback.py`.
- Updated `claude/.claude/scripts/code/resume_review_gate.py` and `claude/.claude/scripts/gates/fork_write_scope.py` to recognize `review-core-state.json` and drop `review-fix` pending-launch checks.
- Updated `claude/.claude/scripts/gates/git_discipline_gate.py` to drop the lazy `push_asks` check (unresolved asks in `review_core` earn no reviewed-tree credit).
- Updated `claude/.claude/scripts/lib/fork_review.py` to recognize `review_driver.py` as a completed phase review.
- Updated `claude/.claude/scripts/tools/capture_packets.py` to keep `tree` mode (`coder_report`) and drop `store` mode (`handback`).
- Deleted `claude/.claude/scripts/lib/review_fix_names.py`, which nothing read once `review_fix*` was gone.
- `claude/.claude/settings.json`: removed the `PostToolUse` Agent hook `handback.py hook ran`, the `PreToolUse` Agent hook `handback.py hook dispatch`, the `handback.py hook handback` entry under `SubagentHandback`, and the `SessionStart` `resume|compact` hook `waiting_review_launch.py`. Each called a deleted script.
- Updated `claude/.claude/scripts/CLAUDE.md`, `docs/glossary.md`, and `docs/rule-anchors.md` to remove references to deleted files.
- Fixed stale references after the delete. `fork_children.py` now recognizes a running `review_driver.py` of the code-fork (command line, first run inside the fork's lifetime) and drops the `review_fix.py` and `not_code_phase` branches; `review_driver.py` writes its pid to `<git dir>/code-phase/pid` at start, where `fork_children.py` reads it, and `REVIEW_DRIVER_SCRIPT` moved to `lib/code_run_names.py`, which drops `REVIEW_START_SCRIPT`, as does the dead branch in `lib/fork_review.py`. `lib/ask_outcome_words.py` lost its `phase_asks.py` command builders. `docs/rule-anchors.md` rows 59d57531 and 904e5976 describe the current `/code` step 5 and link `2026-12-06-code-and-fix-run-review-driver-in-place-of-old-loop.md`; stale docstrings in `git_discipline_gate.py`, `loop_transcript.py` and `handback_store.py` and the `/code` plan-impacts line no longer cite deleted loop parts. `review_driver.py` now runs the repo's configured formatters (`format_files.run_formatters`, on the files changed since the review base) before each `--check` and review record, each fix round and on resume, as the old loop did, so diffs no longer ship unformatted. Tests: `test_fork_children.py` and `fork_transcript.py` use `review_driver.py` as the review command, and the test for the deleted `review_fix.py` branch is removed.
- After the merge: `review_driver.py`'s formatter helper is named `format_review_files` (it clashed by name with `gates/format_changed.py`'s `format_changed_files`), two docstrings are wrapped to 120 columns, and the `/code` `## Instructions` anchor row carries the new hash f0991e13.

## Evidence

AST import-graph walk from `review_core.py`, `review_driver.py`, all skills, agents, gates, and tools.

## Result

Not measured on live sessions yet.

## Watch

None.

## Back-out

Revert the `feat/review-core-everywhere` branch.
