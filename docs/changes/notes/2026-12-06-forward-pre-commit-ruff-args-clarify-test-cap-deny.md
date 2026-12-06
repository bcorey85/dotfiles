---
type: "Change"
change_type: "fixed"
title: "Forward pre-commit ruff args, clarify test-cap deny text, and drop moment_price ledger fallback"
description: "Forward pre-commit ruff hook args (such as --preview) in format_files, clarify scoped-test cap in memory_cap_scope background deny text, and remove the unused ledger fallback from moment_price."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T09:52:56-06:00"}
seq: 3
kind: "fix"
components: ["script/format-changed", "script/moment-price"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_format_files.py::RunFormattersTest.test_pre_commit_ruff_hook_args_are_forwarded"
queue: ["format-files-drops-args-such-as-preview-from-pre", "test-run-hook-refuses-the-repo-s-documented-check", "moment-price-reads-a-live-session-from-its-2"]
---

## Change

- `claude/.claude/scripts/lib/format_files.py`: parse `args:` (flow, multi-line flow, and block sequence) on pre-commit `ruff-format`, `ruff`, and `ruff-check` hooks and forward them to `ruff format` / `ruff check` (omitting `--check`/`--diff`/`--force-exclude`/`--fix` duplicates).
- `claude/.claude/scripts/lib/memory_cap_scope.py`: state `(still inside the cap)` on the scoped-test sentence of `background_deny_text()` so one refusal gives the full accepted form on the first try.
- `claude/.claude/scripts/tools/moment_price.py`: remove the `ledger query` fallback path (`window_clause`, `ledger_sql`, `ledger_command`, `read_live_rows`, `live_call`) so `--session` reads transcripts only and stops cleanly naming the session when no transcripts exist. Removed 11 ledger-only tests from `tests/scripts/test_moment_price.py` and switched the remaining live-window tests to transcripts.

## Evidence

- `tests/scripts/test_format_files.py` (68/68), `tests/scripts/test_moment_price.py` (68/68), `tests/scripts/test_memory_cap_scope.py` (58/58), and `tests/lint.sh` all pass.

## Result

- `/review` formatting matches `.pre-commit-config.yaml` `args: [--preview]`.
- Foreground full-suite refusal names the memory cap for scoped foreground retries too.
- `moment_price.py` has zero `ledger` code paths and stops immediately on missing transcripts.

## Watch

None.

## Back-out

Revert this commit on `~/dotfiles`.
