---
type: "Change"
change_type: "fixed"
title: "Fix SIGTERM rollback, file_backup symlinks, script utils, notify/telemetry, and zombie held-files code"
description: "Fix SIGTERM os._exit backup loss, file_backup symlink corruption, script_utils/LoopTranscript crashes, gate/launch bugs, WSL notify injection, telemetry fallback, and zombie held-files code."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:01:33-06:00"}
seq: 3
kind: "fix"
components: ["script/review-loop", "script/script-utils", "script/code-flow", "script/telemetry"]
evidence: ["queue/fix-sigterm-rollback-file-backup-symlinks-script.md"]
watches: []
test: "tests/scripts/test_review_loop_script.py::test_sigterm_restores_untracked_file_deleted_by_interrupted_child"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `review/review_loop_main.py`: `stop_on_sigterm` ignores re-entrant SIGTERM, kills live child process groups, removes live base worktrees, and raises `SystemExit(143)` instead of calling `os._exit(143)`, so `finally:` blocks restore untracked-file backups and save `partial-fix.json`.
- `lib/file_backup.py`: handle symlinks (including dangling symlinks) via `is_symlink()` and `follow_symlinks=False`, and unlink/remove symlinks or directories at restore destinations before copying so targets are never overwritten or corrupted.
- `lib/script_core.py`, `lib/script_state_io.py`, `lib/loop_transcript.py`, `lib/lane_entries.py`: force UTF-8 and remove `stat()` TOCTOU in `write_text_atomically` (removing the local workaround in `lane_entries.py`); loop on short writes in `append_jsonl`; skip torn JSONL lines in `LoopTranscript.__init__` while still raising `ValueError` when a non-empty transcript has no valid JSONL records; filter through `makes_own_calls()` in `bash_commands()` and `written_paths()`.
- `code/gate_commands.py`, `code/phase_start.py`, `review/review_launch.py`: exclude whole-suite cargo commands from `listed_cargo`; validate `start_record()` before `move_aside()` in `phase_start.py`; guard `stop_earlier_loops` + `Popen` + `loop.pid` with `lib/file_lock.py` in `review_launch.py`.
- `tools/notify`, `telemetry/ledger-write`, `telemetry/log-scan`, `telemetry/log-spec-run`: base64-encode title/message and use WinRT `CreateTextNode` on WSL to prevent PowerShell/XML injection; add `--fallback` to `ledger-write` and use it in `log-scan` and `log-spec-run`.
- `review/review_loop_*`: remove dead `held files` / `held-by` stubs and stale docstrings while preserving test-verified compatibility shims.

## Evidence

Read-only toolkit audit (`queue/fix-sigterm-rollback-file-backup-symlinks-script.md`).

## Result

17 relevant test suites (1,366 tests), `bash tests/lint.sh`, and `bash -n` pass.

## Watch

None (bug-fix batch).

## Back-out

Revert this commit.
