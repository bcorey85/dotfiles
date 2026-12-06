---
type: "Change"
change_type: "added"
title: "Add harness-agnostic merge-base review_credit primitive (#99 Slice 1)"
description: "Add lib/review_credit.py (merge-base code-path fingerprint CLI and library) and wire reviewed_tree.py to write/read it so clean base merges (#47) and post-review change-note commits (#98) preserve review credit across Claude Code and agy."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:18:37-06:00"}
seq: 10
kind: "fix"
components: ["script/reviewed-tree", "script/git-discipline-gate"]
evidence: ["proposals/2026-12-06-git-gate-and-review-credit-collapse-design.md"]
watches: []
test: "tests/scripts/test_review_credit.py::test_clean_merge_of_base_keeps_credit"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Added `claude/.claude/scripts/lib/review_credit.py` (`record_credit`, `check_credit`, `code_fingerprint`, and CLI `record`/`check`): computes a SHA-256 fingerprint of code paths against `merge-base(base_ref, HEAD)` via `reviewed_tree.tree_fingerprint`, excluding `.claude/notes-paths`, `docs/**/*.md`, and `docs/changes/`.
- Wired `lib/reviewed_tree.py` (`record_reviewed` and `push_review_state`) to also write and consult `review_credit`, so clean merges of the base branch keep review credit while edited merges or new code commits void it.
- Added `claude/.claude/scripts/tools/push_branch.py` (harness-agnostic pull + preflight + notes-only/suites-on-GitHub/`review_credit` + `push_asks` + push CLI) and updated `skills/_shared/lane-brief.md` (`## Final report`) to call it (#46).
- Updated `gates/git_discipline_gate.py` (`check_destructive`) to deny `--no-verify` / `commit -n` / `core.hooksPath` in linked worktrees as well as main checkouts (#41).
- Registered `lib/review_credit.py` and `tools/push_branch.py` in `claude/.claude/scripts/CLAUDE.md` and added `review_credit.py` to `tests/scripts/toolkit_paths.py`.

## Evidence

- `proposals/2026-12-06-git-gate-and-review-credit-collapse-design.md` (#99, superseding #47).

## Result

- `tests/scripts/test_review_credit.py` verifies clean base merge keeps credit, edited merge voids credit, post-review `docs/changes/` commit keeps credit, open asks block when `--require-no-open-asks` is passed, and split commits of a reviewed working tree keep credit.

## Watch

None.

## Back-out

Revert the commit adding `lib/review_credit.py` and the two hooks in `lib/reviewed_tree.py`.
