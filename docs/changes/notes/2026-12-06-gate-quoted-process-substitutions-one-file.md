---
type: "Change"
change_type: "fixed"
title: "Gate quoted/process substitutions, one-file unittest discover, and self-matching pgrep loops"
description: "Scan quoted and process substitutions in land_lane/merge_gate checks, allow one-file unittest discover patterns in foreground, and deny self-matching pgrep -f wait loops in main and subagent sessions."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:52:14-06:00"}
seq: 5
kind: "fix"
components: ["script/git-discipline-gate", "script/memory-cap-scope", "script/wait-loop-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_wait_loop_gate.py::WaitLoopGateTest.test_self_matching_pgrep_wait_loop_denied_in_main_and_subagent"
queue: ["git-discipline-gate-does-not-see-land-lane-py-or", "the-full-suite-hook-reads-unittest-discover-with-a", "wait-loop-gate-lets-a-pgrep-wait-loop-match-its"]
---

## Change

- Added `all_step_words` to `lib/shell_command.py` (recursively descending into `substitution_spans` and `process_substitution_bounds`) and wired `lib/land_lane_calls.py` to use it so quoted `$(...)` and `<(...)` running `land_lane.py` or `merge_gate.py` are denied.
- Updated `is_full_unittest_run` in `lib/memory_cap_scope.py` to treat `python -m unittest discover` with a concrete one-file `-p`/`--pattern` (no glob wildcards) as a scoped run allowed in the foreground inside the cap, while bare `discover` and wildcard patterns remain full-suite denials.
- Added `self_matching_pgrep_reason` in `gates/wait_loop_gate.py` (active for both main sessions and subagents) to deny `until`/`while` wait loops whose `pgrep -f` pattern matches the command line itself, while allowing bracketed patterns (`[r]un_round3.sh`) and standalone `pgrep -f`.
- Updated `tests/folder_ceilings.json` for `lib` and `gates`.

## Evidence

census

## Result

`bash tests/lint.sh`, `python3 tests/duplicate_code.py`, `test_git_discipline_gate.py` (224/224), `test_memory_cap_scope.py` (59/59), and `test_wait_loop_gate.py` (30/30) pass.

## Watch

-

## Back-out

-
