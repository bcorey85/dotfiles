# A close pass is done only with its boxes ticked or /close-branch rerun

> Ticket: ./00-ticket.md
> Decisions: ./03-decisions.md
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger. -->

## Summary

Two script checks stop a close pass from being recorded as done when /close-branch did not finish. `verify-log` refuses a `done` row for a close pass whose criteria boxes are open. A /code run that ticked the close pass cannot end without a `/close-branch` call in that run, or with a counted criteria box still open.

## Phase Status

- [x] Phase 1: verify-log refuses a done close-pass row with open boxes (risk: high)
- [x] Phase 2: A /code run cannot end on a ticked close pass without /close-branch and ticked boxes (risk: high)
- [x] Phase 3: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Row check — refuse (exit 2, nothing written), never rewrite the verdict.
2. Which boxes count — every top-level unticked box in the phase except N/A, Manual Verification and deferred (CI-verified, human-only, Agent-run) boxes.
3. Run-end check — the fork's end is judged on transcripts: a coder of this fork ticked a close pass and the fork made no close-branch Skill call.
4. The same check refuses a close pass ticked in this run whose counted boxes are open; both checks read boxes through one module.
5. The check fails open on anything it cannot read, with a stderr line.

## Approaches Considered and Not Taken

- Deny the Write of stop.md, with the tick kept in resume.json: it catches 1 of the 3 recent cases. Two wrote stop.md from Bash, one of them called no `phase_start.py`, and a resume that calls none leaves a stale record.
- Log the row as partial: the verdict is the caller's, and a partial row on a finished pass logs NEEDS CHANGES.
- New prose in closing-phases.md: a prompt rule ships only after rule-meter runs, and a script check holds the same contract.

## Constraints

- `exercised`: 3 close-pass rows were ever sent in 1089 transcripts, with items `Phase 2: close pass`, `Plan Phase 3: close pass recorded, tests green` and `Phase 3 close pass`.
- `exercised`: after 2026-11-25, 3 resumes ticked a close pass with no `Skill` `close-branch` call in their fork: piped-check-commit (agent-a2e579eef90fbd9e9), watch-action-items (agent-aed06dcec191e4ad9), one-script-suite-deny (agent-a4157871ba9795b2e). In each, a coder the fork dispatched made the tick. Forks that ran the pass record `{"name": "Skill", "input": {"skill": "close-branch"}}` in their own transcript.
- `exercised`: of the close-pass ticks in all subagent transcripts, 35 of 35 are a coder's Edit whose `old_string` holds `[ ] Phase N` and whose `new_string` holds `[x] Phase N`. `sed` ticked other phases a few times; a Bash tick is not read. The child agent's meta file names its fork in `parentAgentId`.
- `exercised`: close-pass sections hold boxes directly under `### Success Criteria`, under `#### Automated Verification` (with or without a colon), prose-only criteria, `- [ ] N/A: ...`, `- [ ] **Manual-verified**: N/A`, `- N/A`, and Manual Verification boxes. `[X]` and `[x]` both count as ticked. Nested boxes are not read.
- `lib/plan_format.py` (over 1000 lines) gets no new function; it stays the owner of the phase grammar.
- `resume_review_gate.py`, `phase_start.py` and `fork_write_scope.py` do not change.
- No skill, agent, settings.json or CLAUDE.md text changes, except an owner line in `claude/.claude/scripts/CLAUDE.md`.

## External Contracts

- SubagentStop and PreToolUse SubagentHandback events of a code-fork: read only through `fork_review.transcript_path_of` and the agent-type test `fork_review.missing_review_reason` already makes (its docstring names the `exercised` fields).
- `verify-log --rows`: exit 2 with the reason on stderr and nothing written (`exercised`: callers /close-branch Step 5 and /verify-branch already handle exit 2).

## Approach

- One new shared module, `lib/close_pass_boxes.py`, reads a plan's close-pass phases, their open boxes and their tick, over `plan_format.parse_plan_with_closing_phases`. Only a closing phase whose skill is `/close-branch` counts.
- `verify-log` and the run-end check both import it, so they count the same boxes.
- The run-end check sits beside `fork_review.missing_review_reason` at its two callers: `staged_claim_gate.py` (SubagentStop) and `coder_gate.py` (SubagentHandback). It keeps no state file.

## Dependencies

None.

## Implementation Plan

## Phase 1: verify-log refuses a done close-pass row with open boxes

### Changes Required

**File**: `claude/.claude/scripts/lib/close_pass_boxes.py` (new)

- `CLOSE_PASS_SKILL = "/close-branch"`: every closing title `plan_format` maps to it counts (`Close pass` and the older `Recap`).
- `close_pass_phases(plan_lines)`: the parsed Phase Status entries (done and open, not moved) whose `closing` is that skill, each with its section.
- `open_criteria_boxes(plan_lines, entry)`: `(file line, text)` of each top-level unticked box in the entry's section that is not N/A or none (`plan_format.NO_AUTOMATED_CHECK`), not deferred (`plan_format.deferred_verification_tag`) and not under a Manual Verification heading (`plan_format.MANUAL_HEADING`). Text inside a code fence is not read.
- `close_pass_row_number(item)`: the phase number of a row item that names the close pass itself: at its start (bold or backtick marks allowed) `Phase N` or `Plan Phase N`, and `close pass` (any letter case) later in the item. Else None: `Phase 2: the fix-diff gate passed`, `Close pass: a test that ...` and `AC2: ... close pass` are not the phase row.

**File**: `claude/.claude/scripts/review/verify-log`

- In `log_rows`, after `load_rows` and before any write: for each row with verdict `done` whose item names a close-pass phase of `context["plan"]`, raise `VerifyError` when the phase has an open box. The message names the row, each open box as `<plan path>:<line> <text>`, and the fix by caller: inside /close-branch Step 5, leave the row out; anywhere else (/verify-branch included), finish the pass and tick the boxes, or send the row as `partial`. Leaving the row out is named only for /close-branch Step 5. It says that nothing was written.
- No plan in the context, no close-pass phase, or no open box: no new output and no new exit code. A plan that names a close-pass row but does not parse fails with the parser's own line.

**File**: `claude/.claude/scripts/CLAUDE.md`

- One owner line: a plan's close-pass phases, their open criteria boxes and their tick: `lib/close_pass_boxes.py`.

**File**: `docs/changes/` change file for verify-log, made with build_changes.py.

### Success Criteria

#### Automated Verification:

- [x] `python3 tests/parallel_tests.py test_close_pass_boxes.py` passes; its fixtures hold each box shape under Constraints
  - Evidence: 11 tests, 0 failed (exit 0); pinned by tests/scripts/test_close_pass_boxes.py
- [x] `python3 tests/parallel_tests.py test_verify_branch_script.py` passes, with the tests for AC3 to AC5, which fail without the change
  - Evidence: 192 tests, 0 failed (exit 0); the AC3 to AC5 tests in tests/scripts/test_verify_branch_script.py pin it
- [x] `bash tests/lint.sh claude/.claude/scripts/lib/close_pass_boxes.py claude/.claude/scripts/review/verify-log tests/scripts/test_close_pass_boxes.py tests/scripts/test_verify_branch_script.py` passes
  - Evidence: lint.sh on the four files: All checks passed (exit 0)

#### Manual Verification:

- N/A: no interactive behavior.

## Phase 2: A /code run cannot end on a ticked close pass without /close-branch and ticked boxes

### Changes Required

**File**: `claude/.claude/scripts/lib/fork_review.py`

- `code_fork_transcript(hook)`: the transcript path of the hook's agent when it is a code-fork and the file exists, else None. `missing_review_reason` uses it. No behavior change.

**File**: `claude/.claude/scripts/lib/loop_transcript.py` and `claude/.claude/scripts/code/fork_children.py`

- `children_named_by_meta` moves from `fork_children.py` to `loop_transcript.py`; `fork_children.py` imports it. No behavior change.

**File**: `claude/.claude/scripts/lib/fork_close_pass.py` (new)

- `close_pass_reason(hook)`: None unless the hook's agent is a code-fork whose transcript is a /code run.
- The ticks of the run: in the transcripts of the coders whose meta names this fork as parent, each Edit whose `old_string` holds `[ ] Phase N` and whose `new_string` holds `[x] Phase N`, on a file that is a plan now and whose phase N is a close-pass phase (`close_pass_boxes`) that is ticked now. A plan that is gone, or a phase that is open now, is no tick.
- No `Skill` call of `close-branch` or `claude:close-branch` in the fork's own calls: the reason names the plan and the phase, and the two ways on: run /close-branch to its end with the Skill tool, or dispatch a coder to set the phase back to `- [ ]`.
- Otherwise, open counted boxes in a ticked phase: the reason lists each as `<plan path>:<line> <text>`. It says: a coder ticks a box only when its command or record passed on this tree, and writes that evidence under the box; those box edits are allowed in the coder call that answers this message; with no such evidence for a box, the coder sets the phase back to `- [ ]`. It never reads as ticking in order to pass.
- Fails open: an unreadable transcript, meta file or plan, or a plan that does not parse, passes with a stderr line that names the check. A module comment says so.

**File**: `claude/.claude/scripts/gates/staged_claim_gate.py` and `claude/.claude/scripts/code/coder_gate.py`

- Both call `close_pass_reason` next to `missing_review_reason`; each reason that holds is sent. At SubagentStop it runs through `guarded`, and a second stop in a row passes (`stop_hook_active`), as every check there does. At SubagentHandback it denies each time while it holds, and a crash of this check passes with a stderr line. Module docstrings updated.

**File**: `claude/.claude/scripts/CLAUDE.md`

- One owner line: whether a /code run ended on a close pass it ticked without /close-branch or with open boxes: `lib/fork_close_pass.py`. The `loop_transcript` children reader is named there too.

**File**: `docs/changes/` change file for the run-end check, made with build_changes.py.

### Success Criteria

#### Automated Verification:

- [x] `python3 tests/parallel_tests.py test_fork_close_pass.py test_fork_review_gate.py test_staged_claim_gate.py test_fork_children.py` passes, with the tests for AC1, AC2, AC6 and AC8, which fail without the change
  - Evidence: test_fork_close_pass 19, test_fork_review_gate 40, test_staged_claim_gate 81, test_fork_children 40 (180 in 4 files, 0 failed, exit 0); the AC1, AC2, AC6, AC8 tests there pin it
- [x] `python3 tests/parallel_tests.py test_coder_gate.py` passes
  - Evidence: 125 tests, 0 failed (exit 0)
- [x] `bash tests/lint.sh claude/.claude/scripts/lib/fork_close_pass.py claude/.claude/scripts/lib/fork_review.py claude/.claude/scripts/lib/loop_transcript.py claude/.claude/scripts/code/fork_children.py claude/.claude/scripts/gates/staged_claim_gate.py claude/.claude/scripts/code/coder_gate.py tests/scripts/test_fork_close_pass.py` passes
  - Evidence: lint.sh on the seven files: All checks passed (exit 0)

#### Manual Verification:

- N/A: no interactive behavior.

## Phase 3: Close pass

### Overview

`/close-branch` with `--skip-gate full-check`.

### Success Criteria

- [x] Touched test files and lint pass
  - Evidence: Rerun on the lane tree, before the merge into weekend-toolkit-fixes-v3: 521 tests in 8 test files (the branch changes 6 test files), 0 failed; lint.sh on those 8: All checks passed
- [x] Every reviewer finding fixed, shown wrong, or put to the orchestrating session
  - Evidence: close-pass.md Close pass: code-reviewer PASS; smell-reviewer 2 nits fixed, sweep finding shown wrong; test-intent-reviewer 18 WEAK fixed; Deferred findings: None
- [x] The fix-diff gate passed
  - Evidence: close-pass.md: gate round 1 FAIL, round 2 PASS with 2 nits fixed
- [x] Every acceptance criterion mapped to a test or explicitly retired
  - Evidence: close-pass.md: plan-verifier covers Ticket #1 and AC1 to AC8
- [x] Concentration counts stated
  - Evidence: close-pass.md Concentration: branch 415 (trigger 300), TRIGGERED; module lib 350; diff split stated
- [x] Recap and smoke-test checklist delivered
  - Evidence: close-pass.md holds the branch recap and the smoke-test checklist

#### Automated Verification:

- [x] **Agent-run**: `/close-branch` reports no open finding
  - Evidence: Gate round 2 PASS with both nits fixed; close-pass.md Deferred findings: None
- [x] CI-verified: the GitHub script-tests run on the pushed head is green
  - Evidence: run 46282551694 on the lane head d0b8d2d99: success. It covers that head only, not the merge into weekend-toolkit-fixes-v3 or 3eebb14bd

#### Manual Verification:

- N/A: the close pass holds no behavior of its own.

## Acceptance Criteria

See `acceptance-criteria.md`.

## Testing Strategy

Tests run as subprocesses of the real scripts, with temporary repos and plans. The incident plan's close-pass section is a fixture.

## Plan Deviations

- Ticket #1: ruling by agent-evals-6b (session), 2026-11-29: the "finished close pass, no extra step" clause covers a finished pass whose boxes are ticked. See 03-decisions.md.
- `manual_level_after` kept in claude/.claude/scripts/lib/plan_format.py (one function shared by both Manual Verification readers), excepting the Constraints line "plan_format.py gets no new function"; ruling by session agent-evals-6b (not the user), 2026-11-29.
