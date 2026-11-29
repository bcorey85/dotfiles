# The gate refuses a commit that a pipeline into tail or head guards

> Ticket: ./00-ticket.md
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

## Summary

A pipeline takes the exit code of its last stage, so `check | tail -2 && git commit` commits after a failed check. Rule 13 of the git-discipline gate denies a Bash command where a `git commit` runs only after the success of a pipeline that ends in `tail` or `head`, with pipefail off. A new `lib/shell_pipelines.py` reads steps, last stages and pipefail state; a new `lib/masked_commit_pipelines.py` holds the rule; the gate holds one thin check.

## Phase Status

- [x] Phase 1: Refuse a commit guarded by a pipeline into tail or head (risk: high)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Commit kinds — `git commit` only. Trade-off: rebase --continue after such a pipeline passes.
2. Pipelines inside `$(...)` — not read. Trade-off: `x=$(check | tail) && git commit` passes.
3. An `||` after the pipeline passes; an `||` before it does not count (13).
4. Brace group that ends in the pipeline — denied like the paren form. Trade-off: a closer step is joined to the step before it.
5. Pipefail spellings — every `set`, `emulate`, shell `-o`, `setopt`/`unsetopt` and `shopt -so`/`-uo` spelling (14). Trade-off: `set -opipefail`, `zsh --pipefail -c` and `options[pipefail]=on` are denied.
6. Nested code — read through `nested_code_text` with a depth limit; a child shell starts with its own options' pipefail, eval keeps the outer state.
7. PIPESTATUS after `&&` — denied; the `;` form passes.
8. Informational pipelines — denied too.
9. Position — last check, before the push-notes output.
10. Unread text — fails open on text the readers cannot split, except a `git commit` whose own arguments hold an unclosed quote, which is refused; the gate's catch-all stays.
11. Layout — `lib/shell_pipelines.py`, `lib/masked_commit_pipelines.py`, one thin check in the gate.
12. Superseded by 15.
15. Compound commands — a `for`, `while`, `until` or `if` command is read as a brace group in the chain check, so such a command between the pipeline and the commit, a commit in its body, and a pipeline that ends its body are refused. `case` is not read.
17. Compound reading — three regexes at a step's start; the odd spellings D17 lists are limits named in the gate docstring.
16. Pipefail in a shell-heredoc body is the outer shell's state (known limit).
13. `||` before the pipeline — refused: the chain is read from the pipeline on.
14. Option names compare in lower case without `_`; a `no` prefix flips the sense.

## Approaches Considered and Not Taken

- A regex over the raw command: reads quotes, heredocs and commit messages as code.
- Extending `quality_check_cap.piped_step`: reads only the stage after a recognized check.
- Only commands `check_scope.is_check` knows: misses build_changes.py and build_queue.py, 426 of the 619 past hits.
- `placed_commands` or `git_commit_dirs`: no operators or step index, and they raise ValueError.
- `parse_piped_commands`: drops `&&` and `;`.
- `git_call_commits`: counts merge and rebase too.

## Constraints

- `shell_command.py` (1059 lines) takes no new code; the gate (811 lines) takes only the thin check: `exercised` (`wc`).
- The gate's catch-all denies on any exception, so a reader that raises would deny unrelated Bash commands: `segment_words`, never `split_simple_commands`. `exercised` (read).
- `split_command_steps` reads a newline as `;`, joins a newline after `&&`, `||` or `|`, and keeps `|&` inside a step: `exercised`.
- A child `bash -c` does not inherit the outer pipefail: `exercised` in a real shell.
- A throwaway prototype of the lib design answered 26 deny and 23 pass shapes as wanted; over 17,231 real commands it raised nothing and denied 619 (§8 names the population): `exercised`.
- Every denial and allowance the gate has today stays, with its deny text.
- Code only for shapes a session hit or the Done when names.
- Python 3.10, line length 120, complexity at most 10, named intermediates, early returns.
- Never edit a CLAUDE.md, `settings.json` or `orchestration.md`. The owner lines in Phase 1 go to agent-evals-74 as text.
- No full suite on this machine. Review launches pass `--skip-gate full-check` or the CI gate of a pushed run.

## External Contracts

- PreToolUse hook contract: the gate exits 0 and prints one JSON deny, or prints nothing (or the push-notes JSON). Broken: the hook or the omp bridge misreads a deny. `exercised` by `GateCaseBase`.

## Approach

`run` in the gate calls `check_masked_commit(command)` right after `check_docker_run_names` and before the push-notes output. It asks `masked_commit_pipelines.has_masked_commit(command)`. That walks the steps `shell_pipelines.command_steps` gives, finds each pipeline whose last stage is tail or head with pipefail off, and asks `shell_steps.runs_only_after_success` whether a later commit step hangs on it. Nested shell code is read the same way.

## Dependencies

- External packages: none.
- Internal: `shell_statements` (`shell_code`, `split_on_pipe_both`), `shell_command` (`split_command_steps`, `without_substitutions`, `segment_words`, `command_after_wrappers`, `git_subcommand`, `nested_code_text`, `shell_code_argument`), `shell_steps` (`step_parts`, `group_closes`, `runs_only_after_success`), `git_commit_calls.git_call_starts`. All unchanged.

## Current State Analysis

The gate reads git calls and denies by 12 rules. No rule reads a pipeline's last stage, and nothing in the toolkit reads pipefail.

## Desired End State

A commit that only a tail or head exit code guards is refused, with the approved form in the deny text. The approved form and the pipefail form pass.

## What We're NOT Doing

- merge, cherry-pick, rebase --continue; an `||` after the pipeline; substitution bodies; a PIPESTATUS reader.
- A commit in a shell-heredoc body opened after the `&&`; a `case` command in the chain.
- `shell_steps.group_depth_change` and a `}` with a redirection (queued apart).
- Moving `quality_check_cap.piped_step` onto the new reader.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Implementation Plan

## Phase 1: Refuse a commit guarded by a pipeline into tail or head

### Overview

Contracts are folded in: this is one slice. `C` stands for `git commit -m x`. Write the gate tests first and record the failing run.

### Changes Required:

#### 1. The pipeline reader

**File**: `claude/.claude/scripts/lib/shell_pipelines.py`
**Changes**: new module. It knows shell steps only: no git, no tail.

- `command_steps(command)`: `split_command_steps(without_substitutions(shell_code(command)))`, each nested result in a named variable, then `with_closers_joined`.
- `with_closers_joined(steps)`: a step whose operator is `;` and whose text starts with `[ \t\n]*[})]` (a prefix match: a redirection may follow, as in `} 2>&1`) is appended to the step before it as `previous + " " + closer`, with no `;` kept. Blank steps with operator `;` right before it are dropped first, never the first step. A closer behind `&`, or with no step before it, stays as it is.
- `pipe_parts(step)`: `split_on_pipe_both` of the step's core (`step_parts`).
- `command_words(text)`: `command_after_wrappers(segment_words(text))`.
- `last_stage_words(steps, index)`: words of the last stage of the pipeline that ends at the step; None when the next operator is `|`, or when the step is no pipeline (its operator is not `|` and it has one pipe part).
- `pipefail_value(word)`: the one name reader. The word in lower case with `_` removed: `pipefail` gives True, `nopipefail` gives False, anything else None.
- `pipefail_option(words)`: True, False or None from each `[-+][A-Za-z]*o` word followed by a pipefail name; `-` gives the name's value, `+` the opposite; the last one wins. Used for `set`, `emulate` and a shell's own options.
- `pipefail_setting(words)`: the state a simple command sets, or None. `set` and `emulate` through `pipefail_option`. `setopt` gives the value of its last pipefail name, `unsetopt` the opposite. `shopt` counts only when its `-` words' letters, taken together, hold `o` and one of `s` or `u`; `s` gives the name's value, `u` the opposite.
- `pipefail_states(steps, start)`: one bool per step, the state as that step runs, read through `pipefail_setting`. A step that is part of a pipeline (its operator or the next operator is `|`, or it has more than one pipe part) sets nothing: it runs in a subshell. The state is saved per `( )` group `group_closes` opens and restored per group closed, after the step's own state is recorded. Braces do not save.

#### 2. The rule

**File**: `claude/.claude/scripts/lib/masked_commit_pipelines.py`
**Changes**: new module.

- `OUTPUT_CUTTERS = frozenset({"tail", "head"})`, matched on the basename of the first last-stage word. `NESTED_CODE_DEPTH = 3`, one limit for both recursions.
- `commits(step, depth)`: for each pipe part, a `git_call_starts` index whose `git_subcommand` is `commit`, or `nested_code_text` whose own steps commit (`depth - 1`).
- `has_masked_commit(command, pipefail=False, depth=NESTED_CODE_DEPTH)`: True when a step whose last-stage word is in `OUTPUT_CUTTERS`, with pipefail off, has a later commit step that hangs on it: `runs_only_after_success(steps_from_pipeline, 0, commit_index - pipeline_index)`, where `steps_from_pipeline = steps[pipeline_index:]`, so an `||` before the pipeline does not count. Only commit steps after the pipeline are asked. Else, with depth left, the same over each pipe part's `nested_code_text`: a part with `shell_code_argument(words)` starts at `bool(pipefail_option(words))`, any other nested text at that step's state. One private helper per half.
- A comment says the rule fails open: its readers do not raise, and text they cannot split passes, except a `git commit` whose own arguments hold an unclosed quote, which is refused.

#### 3. The gate

**File**: `claude/.claude/scripts/gates/git_discipline_gate.py`
**Changes**:

- `MASKED_COMMIT_DENIED`: "[git-discipline-gate] git commit after a pipeline into tail or head is blocked: the pipeline takes tail's or head's exit code, so the commit runs even when the command before the pipe failed. Run `cmd > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit` instead. `set -o pipefail` before the pipeline passes too, but under it a command cut short by head can exit 141 and stop a good commit."
- `check_masked_commit(command)`: early return unless `has_masked_commit`, then `raise DenyError`. Called in `run` after `check_docker_run_names`, before the push-notes output. A comment says rule 13 fails open on text its readers cannot split.
- Docstring rule 13: "a `git commit` that runs only after the success (`&&`) of a pipeline whose last stage is tail or head, with pipefail off at that pipeline (masked_commit_pipelines.py); merge, cherry-pick and rebase pass, and so does a pipeline inside `$(...)`, a chain with `||` after the pipeline, a commit in a shell-heredoc body opened after the `&&`, a `case` command in the chain, and text the readers cannot split (except a `git commit` whose own arguments hold an unclosed quote)".

#### 4. Rule tests

**File**: `tests/scripts/test_masked_commit_pipelines.py`
**Changes**: new; the script path comes from one environment variable. One subTest per shape; the case table lives here only.

Refused:

- Plain: `a | tail && C`; `python3 build_changes.py | tail -2 && python3 merge_built_page.py --check . && C`; `a | head -3 && b && C`; `a 2>&1 | tail && C`; `a 2>&1|tail -n 3&&git commit`; `a |& tail && C`; `a | timeout 5 /usr/bin/tail && C`; `! a | tail && C`; `git status | head && C`; `a | tail && [ ${PIPESTATUS[0]} -eq 0 ] && C`.
- Groups: `(a | tail) && C`; `(a | tail; ) && C`; `(\n a | tail\n) && C`; `{ a | tail; } && C`; `{\n a | tail\n} && C`; `{ a | tail;\n\n} && C`; `{ a | tail -2; } 2>&1 && C`; `{ a | tail && x; } && C`; `{ { a | tail; }; } && C`; `( { a | tail; } ) && C`; `a | { tail; } && C`; `{ a; b; } 2>&1 | tail && C`; `a | tail && { git add .; git commit; }`.
- Commit spellings after `a | tail &&`: `git -C d commit`; `git -c k=v commit`; `env X=1 git commit`; a newline; a comment line; a backslash continuation.
- Whole chain inside a body: `for f in a; do a | tail && git commit; done`; `while x; do a | tail && git commit; done`; `if x; then a | tail && git commit; fi`; `bash <<EOF\na | tail && git commit\nEOF`.
- `||` before the pipeline: `b || a | tail && C`; `b || a | tail && y && C`; `x || (a | tail) && C`; `x || { a | tail; } && C`.
- Nested: `bash -c 'a | tail && git commit'`, also after `set -o pipefail;`; `bash +o pipefail -c '...'`; `bash -c '{ a | tail; } && git commit'`; `eval 'a | tail && git commit'`; `a | tail && bash -c 'git commit'`.
- Pipefail off at the pipeline: `set -o pipefail; set +o pipefail; a | tail && C`; `(set -o pipefail; b); a | tail && C`; `(set -o pipefail; a) | tail && C`; `a | tail && set -o pipefail && C`; `setopt pipefail; unsetopt pipefail; a | tail && C`; `(setopt pipefail); a | tail && C`; and each of these before `a | tail && C`: `set -o nopipefail;`; `set -o errexit;`; `set -o PIPE_FAIL; set +o pipe_fail;`; `setopt NO_PIPE_FAIL;`; `setopt pipefail; setopt nopipefail;`; `setopt pipefail; unsetopt PIPE_FAIL;`; `shopt -so pipefail; shopt -uo pipefail;`; `shopt -s pipefail;`; `shopt -o pipefail;`; `set -o pipefail | cat;`; `x | set -o pipefail;`; `x |& set -o pipefail;`.

Passed:

- The approved form, also with `2>&1` and `tail -5 log | head -2;`; `a | tail; [ ${PIPESTATUS[0]} -eq 0 ] && C`.
- Pipefail on: `set -o pipefail` joined by `;`, `&&` and a newline; `set -eo pipefail`, `-euo`, `-e -o`, `-o errexit -o pipefail`; `setopt pipefail;`; `setopt PIPE_FAIL &&`; `(set -o pipefail; a | tail) && C`; `{ set -o pipefail; a | tail; } && C`; `set -o pipefail; { a | tail; } && C`; `set -o pipefail; eval 'a | tail && git commit'`; `bash -o pipefail -c`, `bash -euo pipefail -c`, `zsh -o pipefail -c`; and each of these before `a | tail && C`: `set -o PIPE_FAIL;`; `set -o pipe_fail;`; `set -o PIPEFAIL &&`; `set -euo PIPE_FAIL` + newline; `set +o NO_PIPE_FAIL;`; `unsetopt NO_PIPE_FAIL;`; `unsetopt nopipefail;`; `emulate -R zsh -o pipefail;`; `shopt -so pipefail;`; `shopt -os pipefail;`; `shopt -s -o pipefail;`; `shopt -o -s pipefail &&`; and `zsh -o pipe_fail -c '...'`; `zsh +o nopipefail -c '...'`.
- No `&&` chain: `a | tail; b && C`; a newline in place of `;`; `a | tail & C`; `{ a | tail & } && C`; `{ a | tail; }; C`; `a | tail && { x; y; }; C`; `{ a | tail; x && git commit; }`.
- `||` after the pipeline: `a | tail || b && C`; `a | tail && b || c && C`; `{ a | tail; } || x && C`.
- Shell-heredoc body: `a | tail &&` before `bash <<EOF\ngit commit\nEOF`. An `if` whose condition is the pipeline: `if a | head; then b; fi && C`.
- Refused (compound commands, 15): `a | tail && for f in x; do y; done && C`; the same with `while`, `until`, `if`; with another `&&` step before and after; `a | tail && for f in x; do git commit; done`; `a | tail && if x; then git commit; fi`; `for f in x; do a | tail; done && C`; `while x; do a | tail; done && C`; `if a; then b | tail; fi && C`; nested compound commands; `done > log`.
- Not the last stage, or no pipeline: `a | tail | grep x && C`; `{ a | tail; } | grep x && C`; `tail log && C`.
- No commit: `a | tail &&` before merge, cherry-pick, rebase --continue, commit-tree and `git log`.
- Data: quoted text; a commit message that holds the form; `cat > f <<EOF` and `git commit -F - <<EOF` bodies; `f=$(ls | head -1) && git add "$f" && C`.
- Odd text, no exception: `echo 'x`, `)`, `} && C`, an empty string, and a `-c` chain deeper than the limit.

#### 5. Reader tests

**File**: `tests/scripts/test_shell_pipelines.py`
**Changes**: new; one direct test per public function: closers joined (`;` joined, blank steps dropped, `&` closer and first closer left alone); `last_stage_words` for a middle stage, a last stage, `|&` and a step with no pipe; `pipefail_value` and `pipefail_setting` per form; `pipefail_option` last wins and None; `pipefail_states` in a subshell, a brace group and with start True.

#### 6. Gate tests

**File**: `tests/scripts/test_git_discipline_gate.py`
**Changes**: new class `MaskedCommitGateTest(GateCaseBase)`:

- the plain form, the three-step form, the paren form, the brace form and `head` are denied, and the text holds the approved form verbatim (`assertIn`);
- the approved form, `set -o pipefail`, `setopt pipefail` and a quoted form pass;
- precedence: `git stash | tail && C` keeps the stash text; `a | tail && C` on branch `main` keeps the commit-on-main text.

#### 7. Replay corpus

**File**: `tests/scripts/gate_replay_corpus.json`
**Changes**: three rows next to the `gdg-` rows, `redundant: false`, source `queue/a-check-piped-into-tail-lets-a-commit-chained`:

- `gdg-commit-after-check-piped-to-tail`: `python3 build_changes.py | tail -2 && python3 merge_built_page.py --check . && git commit -m x`, deny, mustDeny true.
- `gdg-commit-after-brace-group-piped-to-tail`: `{ bash tests/lint.sh x.py | tail -1; } && git commit -m x`, deny, mustDeny true.
- `gdg-commit-after-rc-form`: `bash tests/lint.sh x.py > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit -m x`, allow, mustDeny false.

#### 8. Change file

**File**: `docs/changes/` (the note that `build_changes.py new` prints, and the pages it rebuilds)
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "git-discipline gate refuses a commit a pipeline into tail guards" --by claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-piped-check-commit/docs/changes`. `kind: fix`, `change_type: added`, components `script/git-discipline-gate`, evidence `incident`, test the first `MaskedCommitGateTest` deny test. Sections Change, Evidence (three sightings; 619 hits among 43,478 distinct Bash commands collected from transcript lines that mention git, commit and tail or head, about 50 informational), Result, Watch, Back-out, in the form of `docs/changes/notes/2026-11-28-land-lane-gate-denies-the-script-behind-launcher.md`. Rebuild with the same `--root`.

Proposed owner lines for `claude/.claude/scripts/CLAUDE.md`, sent to agent-evals-74 and not edited here:

- The last stage of a pipeline (`last_stage_words`), the steps of a command with each group closer joined to the step before it (`command_steps`), and whether pipefail is on at a step (`pipefail_states`, `pipefail_option`): `lib/shell_pipelines.py`.
- Whether a git commit runs only after the success of a pipeline into tail or head, with pipefail off: `lib/masked_commit_pipelines.py` (`has_masked_commit`).

Size estimate: about 205 production lines, about 230 test lines, 35 lines of change file. More than 410 production or 910 hand-written lines in total: stop and report.

### Success Criteria

The gate refuses a `git commit` that follows `&&` after a pipeline whose last stage is tail or head, any number of `&&` steps later, and its text names the approved form. The pipefail form and the approved form pass. Every existing test and corpus row passes unchanged. The deny tests of `MaskedCommitGateTest` fail when the `check_masked_commit` call is removed from `run`.

#### Automated Verification:

- [ ] **Test-verified**: the rule, the readers, the gate and the corpus — `python3 tests/parallel_tests.py test_shell_pipelines.py test_masked_commit_pipelines.py test_git_discipline_gate.py test_gate_replay.py`
- [ ] **Lint-verified**: no findings — `bash tests/lint.sh claude/.claude/scripts/lib/shell_pipelines.py claude/.claude/scripts/lib/masked_commit_pipelines.py claude/.claude/scripts/gates/git_discipline_gate.py tests/scripts/test_shell_pipelines.py tests/scripts/test_masked_commit_pipelines.py tests/scripts/test_git_discipline_gate.py`
- [ ] **Agent-run**: the change log is valid — `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-piped-check-commit/docs/changes`
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green

#### Manual Verification:

- N/A: the gate tests run the real gate process on each command.

## Phase 2: Close pass

### Overview

`/close-branch`. Review launches pass `--skip-gate full-check` or the CI gate of a pushed run.

### Success Criteria

- [ ] Quality checks green on the touched test files and lint; the GitHub script-tests run on the pushed hash is green
- [ ] Every reviewer finding fixed, shown wrong, or put to the orchestrating session
- [ ] The fix-diff gate passed
- [ ] Every acceptance criterion mapped to a test or explicitly retired
- [ ] Concentration counts stated
- [ ] Recap and smoke-test checklist delivered

#### Automated Verification:

- [ ] **Agent-run**: `/close-branch` reports no open finding

#### Manual Verification:

- N/A: the close pass holds no behavior of its own.

## Testing Strategy

The case table sits at the rule module; the gate tests run the gate as a process and wire it once per form the ticket names.

## Plan Deviations

- 2026-11-29: the lane session rejected the Phase 1 run's reading of those `&&` steps as simple `&&` steps; AC2 (a commit that follows a guarded pipeline through two or more `&&` steps is refused) stands as written, and compound commands are read as groups (D15, supersedes D12). Pipefail in a shell-heredoc body: D16. The compound reading is rebuilt small after a review cap (D17).
- 2026-11-29 (session ruling): D10 reworded: the rule fails open on text its readers cannot split, except a `git commit` whose own arguments hold an unclosed quote, which is refused; the rule 13 docstring and the check's comment carry that text.
- 2026-11-29 (session ruling): `command_words` uses `step_words` (redirect words dropped, `ValueError` caught inside so it does not raise) in place of `command_after_wrappers(segment_words(text))`.
- 2026-11-29 (session ruling, this lane): the process-substitution strip ordered at the v3 merge (`without_process_substitutions`) sits in `shell_command.py`, beside `process_substitution_bounds` and `without_substitutions`. It is an exception to the Constraints line "takes no new code", to the Dependencies line "All unchanged" and to D11.
- 2026-11-29 (session ruling, this lane): at the close pass `pipe_parts` (§1) is replaced by `with_pipe_both_split`, the last act of `command_steps`, and `select` joins the group keywords `for`, `while`, `until` and `if`.

## References

- `./00-ticket.md`, `./02-research.md`, `./03-decisions.md`
