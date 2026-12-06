---
type: "Change"
change_type: "changed"
title: "Split ledger_cli and finding_paths out of script_utils and drop dead git helpers"
description: "Extract lib/ledger_cli.py and lib/finding_paths.py out of lib/script_utils.py (-231 LOC from script_utils), remove three dead git helpers, and update all 19 callers."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T12:25:00-06:00"}
seq: 5
kind: "fix"
components: ["script/script-utils"]
evidence: ["judgment"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Extracted two unrelated domains out of `claude/.claude/scripts/lib/script_utils.py` (943 → 712 lines, -231 LOC) with zero re-export facades:
- `lib/ledger_cli.py`: agent-ledger CLI lookup, bounded retry runner (`run_retrying`, `attempts_within`), and `read_ledger` / `missing_ledger_warning` / `Ledger*Error`.
- `lib/finding_paths.py`: repo-relative path matching inside review findings and prose (`names_path`, `texts_relative_to`, `texts_name_path`, `path_has_tail`, `path_in_repo`, `matching_repo_path`, `texts_name_path_by_suffix`, `texts_name_repo_file`).
- Deleted three zero-caller git helpers (`remote_ref_state`, `branch_merge_ref`, `branch_remote`).
- Updated all 19 callers, `claude/.claude/scripts/CLAUDE.md`, and `docs/toolkit-script-rules.md`.

## Evidence

Slice 1 of the #100177 TAO collapse design (`script_utils.py` was #1 live churn hotspot at 16 fix commits in 90 days). Verified with `tests/lint.sh`, `tests/duplicate_code.py`, and the 11 affected script test suites.

## Result

`script_utils.py` shrinks 943 → 712 LOC; `lib/` remains under both `max_files` (148/150) and `max_lines` ceilings.

## Watch

None (pure structural refactor; behavior unchanged).

## Back-out

Revert the commit on `refactor/split-script-utils-slice1`.
