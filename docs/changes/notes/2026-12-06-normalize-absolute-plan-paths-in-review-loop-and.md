---
type: "Change"
change_type: "fixed"
title: "Normalize absolute plan paths in review loop and code_review_start"
description: "Normalize absolute plan paths to repo-relative in review_loop_prompt_file, review_loop_main, and code_review_start so plan-folder exclusion holds."
generated: {"by": "antigravity/gemini", "at": "2026-12-06T14:16:28-06:00"}
seq: 6
kind: "fix"
components: ["shared/review-loop"]
evidence: ["issue-91"]
watches: []
---

## Change

Added `normalized_plan(repo, plan)` in `review_loop_prompt_file.py` (wrapping `script_utils.repo_relative`) and called it in `reviewer_brief`, `review_loop_main.build_loop`, and `code_review_start.main`.

## Evidence

Issue #91: `/review` and `/fix` normalized `--plan` via `review_launch.launch_plan`, but `/code` (`code_review_start.py`) and direct `review_loop_script.py` callers passed absolute paths straight through to `plan_format.plan_folder`, dropping the plan-folder exclusion, `03-decisions.md` no-ask rule, and `:(exclude)` diff pathspec.

## Result

Absolute and repo-relative plan paths produce the exact same `reviewer_brief` output and `outside_plan_folder` filtering.

## Watch

-

## Back-out

Revert the commit on `fix/normalize-abs-plan-path`.
