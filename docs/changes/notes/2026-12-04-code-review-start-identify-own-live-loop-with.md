---
type: "Change"
change_type: "fixed"
title: "code_review_start: identify own live loop with unserved requests and accept --ruled-out"
description: "code_review_start.py identifies a live loop belonging to the same lane and phase with any unserved reviewer requests, and accepts repeatable --ruled-out paths."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T00:00:00-06:00"}
seq: 25
kind: "fix"
components: ["script/code-review-start", "skill/code"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_code_review_start.py::CodeReviewStartTest::test_ruled_out_flag_writes_header_and_excludes_path_from_handoff_files"
queue: ["code-fork-reads-its-own-pending-review-loop-as", "a-file-ruled-out-in-code-resume-feedback-is-not"]
---

## Change

- `claude/.claude/scripts/code/code_review_start.py`:
  - When `--detach` refuses because a review loop is already live, read `code_wait.read_phase_run(repo)` and `reviewer_dispatch.pending_requests(active_dir)` so the refusal distinguishes this run's own loop from another session's loop and names any unserved reviewer request(s).
  - Add repeatable `--ruled-out <path>` option that validates repo-relative file paths, excludes them from the handoff file list, and writes `ruled-out files:` into the review loop prompt header (carried across `--detach`).

## Evidence

A resumed `/code` fork misread its own live review loop with an unserved round-3 reviewer request as another session's lock, and had no `--ruled-out` flag on `code_review_start.py` to pass files ruled out in resume feedback to the review loop.

## Result

Resumed runs see when a live loop is their own (with any unserved reviewer requests named) and can pass `--ruled-out <path>` through `code_review_start.py` to `review_loop_script.py`.

## Watch

-

## Back-out

Revert the `code_review_start.py` commit.
