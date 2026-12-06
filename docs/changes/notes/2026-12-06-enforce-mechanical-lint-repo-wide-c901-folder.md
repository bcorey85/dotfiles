---
type: "Change"
change_type: "changed"
title: "Enforce mechanical lint, repo-wide C901, folder ratchet, and eval-provenance checks"
description: "Fix all owner-rule, hook-safety, atomic-write, 4-patch, and C901 > 10 violations and enforce them with zero allowlists plus a per-folder line ratchet and eval-provenance test."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:07:41-06:00"}
seq: 3
kind: "fix"
components: ["script/lint", "script/test-quality"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_eval_provenance.py::EvalProvenanceTest.test_tracked_toolkit_files_contain_no_eval_provenance"
queue: ["add-owner-rule-hook-safety-and-size-checks-to", "per-folder-line-ratchet-in-dotfiles-lint-a-script", "enforce-repo-wide-c901-10-across-all-dotfiles", "dotfiles-test-refuses-eval-provenance-in-tracked"]
---

## Change

- Fixed all raw `fcntl`, `.fromisoformat()`, `shlex.split()`, non-atomic `.write_text()` / `open(..., 'w')`, and silent hook `except Exception` / `contextlib.suppress(Exception)` sites across `claude/.claude/scripts/` and `claude/.claude/skills/*/scripts/`.
- Implemented the documented `>= 4` `patch.object` self-mocking rule in `tests/test_quality.py` and de-mocked the 3 offending tests in `tests/scripts/test_review_loop_script.py`.
- Refactored all 40 `C901 > 10` functions across 30 toolkit scripts to `C901 <= 10`, deleted the hardcoded 25-file list and report-only `reportComplexity` step in `tests/lint.sh`, and enabled repo-wide `C901 <= 10` gating.
- Added `tests/toolkit_lint.py` (owner rules, hook safety, `scripts/CLAUDE.md` hygiene, zero-reference check, and per-folder file/line ratchet in `tests/folder_ceilings.json`) wired into `tests/lint.sh`, and documented the ratchet in `docs/toolkit-script-rules.md`.
- Added `tests/scripts/test_eval_provenance.py` to refuse eval provenance in tracked `claude/.claude/` files.

## Evidence

census

## Result

`bash tests/lint.sh` and `python3 tests/duplicate_code.py` pass with zero allowlists; all 9,136 tests across 296 test files pass.

## Watch

-

## Back-out

-
