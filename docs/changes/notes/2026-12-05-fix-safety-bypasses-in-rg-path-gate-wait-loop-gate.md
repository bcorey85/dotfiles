---
type: "Change"
change_type: "fixed"
title: "Fix safety bypasses in rg_path_gate, wait_loop_gate, spec_budget_gate, format_changed, and stage.mjs"
description: "Excludes sed -e from rg_path_gate read-only siblings, checks timeout per statement in wait_loop_gate, fixes whitespace/dir bugs in spec_budget_gate, fails closed on unreadable format_changed snapshots, and tightens stage.mjs reexport/diff/binary checks."
generated: {"by": "claude-code/gemini-4-neon", "at": "2026-12-05T08:54:31-06:00"}
seq: 1
kind: "fix"
components: ["script/rg-path-gate", "script/wait-loop-gate", "script/spec-budget-gate", "script/format-changed", "skill/stage"]
evidence: ["judgment", "tests"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `gates/rg_path_gate.py`: removed `-e` from `SED_READING_FLAGS` so `sed -e '1e id' ... && rg foo` is denied rather than auto-allowed.
- `gates/wait_loop_gate.py`: checked `strip_timeout(words)` per statement instead of only `parsed[0]`, closing `timeout 10 true && tail -f` bypass and `cd /app && timeout 60 tail -f` false deny.
- `gates/spec_budget_gate.py`: fixed `phase_paths` to iterate `names` only (not `directories + names`) and kept `guarded`/`phases` as Python lists instead of `.split()` on whitespace.
- `gates/format_changed.py`: returned `0` on `OSError` reading the snapshot instead of falling back to `snapshot_lines = []` and reformatting every dirty file.
- `skills/stage/scripts/stage.mjs`: tightened `REEXPORT_LINE_RE` so `import ...; sideEffect();` and `/* note */ sideEffect();` are not classified as `SAFE`, added `--no-ext-diff --no-textconv --no-color` to `git diff`, and checked raw `Buffer.includes(0)` for untracked binary files.

## Evidence

Full dotfiles script audit (`fix-safety-bypasses-in-rg-path-gate-comment-bloat`). Existing tests pinned `rg_path_gate` `permissionDecision: "allow"`, `comment_bloat_gate` `NOT_A_MARKER`, `spec_budget_gate` `new_words > old_words`, and `stale_citation_gate` `planning_vocabulary_hits`, so those four behaviors were left intact pending explicit test-change approval.

## Result

`tests/lint.sh` passes and all 116 tests across `test_rg_path_gate.py`, `test_wait_loop_gate.py`, `test_spec_budget_gate.py`, `test_format_changed.py`, and `test_stage_run.py` pass with 0 failures.

## Watch

None.

## Back-out

Revert the commit on `fix/gate-safety-bypasses`.
