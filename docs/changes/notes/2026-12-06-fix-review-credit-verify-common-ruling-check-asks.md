---
type: "Change"
change_type: "fixed"
title: "Fix review credit, verify-common, ruling-check, asks, and merge-gate integrity bugs"
description: "Fix seven review, verification, and merge-gate integrity bugs including NO_CHANGE_FINGERPRINT credit, multi-workflow GitHub checks, open-ask push credit, handback repo override order, ruling-check approval ask retention, asks-done file protection and locking, and merge-gate self-pause resume and revert rollback."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:10:52-06:00"}
seq: 3
kind: "fix"
components: ["script/reviewed-tree", "script/verify-common", "script/review-fix", "script/merge-gate"]
evidence: ["queue/fix-review-credit-verify-common-ruling-check-asks.md"]
watches: []
test: "tests/scripts/test_reviewed_tree.py::test_clean_tree_record_does_not_credit_other_session_or_later_commit"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

1. `lib/reviewed_tree.py`: Exclude `NO_CHANGE_FINGERPRINT` from `shared_record_holds()` in `is_reviewed()` and require matching HEAD for same-session clean-tree credit; protect `reviewed-trees.json` and `reviewed-bases.json` RMW with `lib/file_lock.py`.
2. `review/verify_common.py`: Check all non-skipped GitHub workflows on matching commits in `_github_full_check_state()` instead of returning on the first green run, and fall through to GitHub in `full_check_state()` when the local receipt is `not run (CI)`.
3. `review/verify-log`: Skip `reviewed_tree` push credit in `log_review()` when open `ask` findings remain unruled, and grant credit when `verify-log --asks-ruled` reaches `CLEAN`.
4. `review/handback_hook.py`: Read the loop transcript and apply `DISPATCH_REPO_KIND` via `rerecord_dispatch_repo()` and `hand_back_standing()` before evaluating `effective_status()`.
5. `review/review_loop_ruling_check.py`: Filter `filed_paths` in `drop_pass_records_of(put_back)` by `path in put_back` so unrestored approval-only edits retain their approval asks.
6. `review/review_fix_asks.py`, `review/review_fix_correct.py`, `review/review_fix_state.py`, `review/approval_asks_store.py`: Move another packet's unlaunched `ask-findings.md` aside via `move_other_findings_aside(state)` before overwriting in `command_asks_done`, and protect `state.json`, `approval-asks.json`, and `held-approval-changes.json` RMW with `lib/file_lock.py`.
7. `lib/merge_gate_state.py`, `tools/land_lane.py`, `tools/merge_gate.py`, `tools/merge_gate_revert.py`: Record a `resume` marker in `resume_gate()` so `check_and_self_pause()` counts only post-resume merges/reverts; re-check `stop_if_paused()` after CI wait under a shared `lib/file_lock.py` lock around `main`/push; roll back the local revert commit on `main` in `merge_gate_revert.py` if `git push` fails.

## Evidence

Queue item `queue/fix-review-credit-verify-common-ruling-check-asks.md`.

## Result

All 17 relevant `tests/scripts/test_*.py` suites (including `test_telemetry_switch.py` with `file_lock.py` in `CODER_GATE_LIB_MODULES`) and `bash tests/lint.sh` pass.

## Watch

None (bug fixes).

## Back-out

Revert the commit on `fix/review-credit-merge-gate`.
