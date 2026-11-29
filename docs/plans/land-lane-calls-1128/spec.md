# The land_lane gate reads the command behind launcher options

> Ticket: ./00-ticket.md
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-28

## Summary

`land_lane_calls.launched_command_starts` skips launcher options with an empty value table, so `xargs -n 1 land_lane.py` and `watch -n 1 land_lane.py` read `1` as the command and pass the gate. A new `lib/launched_command.py` owns each launcher's option facts and gives what the launcher runs, as words or as shell text. `land_lane_calls.py` judges that with the readers it already has.

## Phase Status

- [x] Phase 1: Deny the script behind launcher options (risk: high)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Where the facts live — new `lib/launched_command.py`. Trade-off: one owner line, proposed to the orchestrating session and never written by this lane.
2. Coverage — xargs (GNU and BSD), watch and flock in full, parallel's common options; exact long names only. Trade-off: abbreviated long options and unlisted parallel options pass.
3. Launched text — plain watch and parallel join their words into shell text, and flock `-c`/`--command` hands one over. That text is read through `runs_land_lane`. For plain watch and parallel the shell `-c`, eval or ssh text among the unjoined words (`nested_code_text`) is read too. Trade-off: plain `watch bash -c 'python3 X x'` stays denied although watch does not reach the script there.
4. Any Python word — kept as a backstop. Trade-off: `xargs rg -e python3 land_lane.py` stays denied.
5. How a launched command is judged — through `step_runs_land_lane`.
6. First plain word — kept as a candidate beside the new reader (03-decisions.md, 11).
7. Launchers told to exec — watch with `-x`/`--exec` and parallel with `-q`/`--quote`, alone or in a short cluster (`-tx`, `-xn 1`), run words and not text. The rest of a cluster after a value letter is a value and no flag: `-nx` and `-dx` are no exec.
8. Strictly additive — no form goes from denied to allowed (03-decisions.md, 11). A launcher inside another launcher or its text is judged as the bare launcher is, over-denials included; text that is data stays allowed.

## Approaches Considered and Not Taken

- Deny when any later word of a launcher is land_lane.py: denies `xargs rg land_lane.py`.
- No table, try the word after any option both ways: denies `xargs -r rg land_lane.py` and `xargs -0 rg land_lane.py`.
- Add the launchers to `WRAPPER_VALUE_OPTIONS`: changes every gate that peels wrappers, and cannot express attached-only values or flock `-c`.

## Constraints

- `shell_command.py` (1059 lines) holds no launcher value options: `exercised` (read). The toolkit size rule bars growing it.
- xargs `-e -i -l`, `--eof`, `--replace`, `--max-lines` and watch `-d`, `--differences` take an attached value only: `exercised` for xargs, `declared-only` (help text) for watch. `xargs -in X` sets the replace string to `n`: `exercised`.
- After flock's lock word only `-c`/`--command` is special; `flock f -- X` tries to run `--`: `exercised`.
- parallel is not installed here; its options, `-q` and the `:::` words are `declared-only`.
- `watch -x` runs its words through exec: `exercised`.
- Only `nested_code_text` reads the unjoined words of plain watch and parallel. `step_runs_land_lane` on them would deny `watch -n 1 'cat tools/X'` by the word's basename.
- `LAUNCHER_PROGRAMS`, `runs_through_launcher`, `skip_options` and `CODE_RUNNERS` stay unchanged: other gates read them.
- `shell_command.value_letter_ends_cluster` and `skip_options` have no attached-only letters and walk past `--`, so neither is used for launcher options.
- Python 3.10, line length 120, complexity at most 10, named intermediates, early returns.
- Never run land_lane.py. Never edit a CLAUDE.md, `settings.json` or `orchestration.md`.
- No full suite on this machine. Review launches pass `--skip-gate full-check`.

## External Contracts

- PreToolUse hook contract: the gate exits 0 and prints one JSON deny with a reason that starts `[git-discipline-gate] land_lane.py pushes to master`, or prints nothing. Broken: the hook or the omp bridge misreads a deny. `exercised` by `GateCaseBase`. The gate file is not edited.
- Internal: `check_land_lane` fails closed on any exception, so a new index read that ran past the end would deny an unrelated call. `launched_commands` raises on no input.

## Approach

`shell_command.runs_through_launcher` still decides whether a program is a launcher. `launched_command.launched_commands(program)` then names what it runs. `land_lane_calls.launched_runs_land_lane` sends text to `runs_land_lane` and words to `step_runs_land_lane`, which peel wrappers, systemd-run, nested launchers, shell `-c` and hook-python. Recursion gets fewer words or shorter text each time, so it ends.

## Dependencies

- External packages: none.
- Internal: `shell_command` (`runs_through_launcher`, `LAUNCHER_PROGRAMS`, `is_short_cluster`, `flags_before_value`, `one_letter_options`, `interpreter_family`), `memory_cap_scope.program_words`.

## Current State Analysis

`lib/land_lane_calls.py:71` calls `skip_options(program, 1, set())`. The gate reaches it through `gates/git_discipline_gate.py:459`. The only tests of it are in `LandLaneGateTest` in `tests/scripts/test_git_discipline_gate.py`.

## Desired End State

Each launcher form that runs land_lane.py behind an option with a value is denied. Each form that only names it passes.

## What We're NOT Doing

- `find -ok`/`-okdir`, `ssh host X` as separate words, `parallel ::: 'X'`, `su -c` and `script -c` text.
- Moving `git_call_starts` or `wait_loop_gate` onto the new reader.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Implementation Plan

## Phase 1: Deny the script behind launcher options

### Overview

Contracts are folded in: this is one slice. X below stands for `land_lane.py`. Write the gate tests first and record the failing run.

### Changes Required:

#### 1. Gate tests

**File**: `tests/scripts/test_git_discipline_gate.py`
**Changes**: in `LandLaneGateTest`, add nine methods, each a `subTest` loop; the five below, then `test_over_denials_of_bare_and_nested_launchers_are_denied`, `test_launcher_forms_that_run_something_else_pass`, `test_cut_off_launcher_commands_that_run_nothing_pass` and `test_a_script_behind_each_listed_value_option_is_denied`. One row, `flock /tmp/l xargs rg X`, is also added to the existing allow list. Leave the existing deny and allow forms untouched.

- `test_a_script_behind_launcher_options_is_denied`: `xargs -n 1 X my-lane`, `watch -n 1 X my-lane`, `xargs -n1 X`, `xargs -0n 1 X`, `xargs -rn1 X`, `xargs -I {} X {}`, `xargs -I{} X {}`, `xargs -i X {}`, `xargs -in X`, `xargs -e X`, `xargs -l X`, `xargs --max-args 1 X`, `xargs --max-args=1 X`, `xargs --max-lines X`, `xargs --replace X`, `xargs -a list X`, `xargs -n 1 -- X`, `xargs -P2 -n 1 X`, `/usr/bin/xargs -n 1 tools/X`, `echo a | xargs -n 1 X`, `timeout 5 xargs -n 1 X`, `watch --interval 1 X`, `watch --interval=1 X`, `watch -d X`, `watch -dn X`, `watch -d -n 1 X`, `watch -x X`, `parallel -j 4 X ::: a`.
- `test_a_script_behind_flock_is_denied`: `flock /tmp/l X x`, `flock -n /tmp/l X x`, `flock -w 5 /tmp/l X`, `flock -w5 /tmp/l X`, `flock -nE 7 /tmp/l X`, `flock --timeout=5 /tmp/l X`, `flock -- /tmp/l X`, `flock /tmp/l -c 'X x'`, `flock /tmp/l --command 'python3 X x'`.
- `test_a_launched_command_is_read_through_its_wrappers_and_text`: `xargs env X`, `xargs timeout 5 X`, `xargs watch -n 1 X`, `xargs -n 1 bash -c 'X x'`, `xargs -n 1 hook-python X`, `xargs -n 1 sh hook-python X`, `find . -exec env X {} \;`, `find . -execdir X {} +`, `watch -n 1 'X x'`, `watch 'python3 X x'`, `watch -n 1 'bash -c "X x"'`, `watch -nx 'X x'`, `watch -dx 'X x'`, `watch rg 'a|X' docs`, `parallel 'X {}' ::: a`, `bash -c 'xargs -n 1 X x'`, `eval "watch -n 1 X"`, `parallel --unlisted v python3 X`.
- `test_a_shell_text_behind_watch_or_parallel_is_denied`: `watch bash -c 'X x'`, `watch -n 1 bash -c 'python3 X x'`, `watch eval 'X x'`, `watch -x eval 'X x'`, `watch -x bash -c 'python3 X x'`, `watch --exec sh -c 'env X x'`, `watch -tx bash -c 'timeout 5 X'`, `watch -xn 1 X`, `watch -xn 1 bash -c 'X x'`, `watch -n 1 -x bash -c 'X x'`, `parallel bash -c 'X {}' ::: a`, `parallel -q bash -c 'X {}' ::: a`, `parallel --quote sh -c 'env X {}' ::: a`, `parallel -kq bash -c 'X {}' ::: a`, `parallel -j 4 -q X ::: a`, `parallel -q X :::: list`.
- `test_a_launcher_that_only_names_the_script_passes`: `echo "xargs -n 1 X x"`, `rg 'watch -n 1 X' docs`, `xargs rg X`, `xargs -n 1 rg X`, `xargs -n 1 echo "X x"`, `watch -n 1 rg X`, `watch -n 1 'rg X'`, `watch 'echo "python3 X"'`, `watch bash -c 'rg X docs'`, `watch -x bash -c 'rg X docs'`, `watch -x rg 'a|X' docs`, `watch -x rg '(X)' docs`, `watch --exec rg 'a;X' docs`, `watch -tx rg 'a|X' docs`, `watch -xn 1 rg 'a|X' docs`, `flock /tmp/l rg X`, `flock /tmp/l -c 'rg X'`, `parallel -j 4 'rg X' ::: a`, `parallel -q rg 'a|X' {} ::: docs`, `parallel rg {} docs ::: 'a;X'`, `parallel rg {} docs :::+ 'a;X'`, `parallel rg {} docs :::: 'a;X'`, `parallel rg {} docs ::::+ 'a;X'`.

#### 2. The launched-command reader

**File**: `claude/.claude/scripts/lib/launched_command.py`
**Changes**: new module.

- `LauncherOptions(NamedTuple)`: `value_options` (frozenset, options that take the next word when no value is attached), `attached_value_letters` (frozenset, letters whose value is only ever attached, so they end a short cluster), `takes_leading_word` (flock's lock word), `runs_joined_text` (the launcher joins its words into shell text), `exec_options` (frozenset, options that make it run the words as they are), `ends_at_argument_source` (parallel's `:::` words end its command).
- `LAUNCHER_OPTIONS`: keys exactly `shell_command.LAUNCHER_PROGRAMS`.

| Program | value_options | attached letters | leading word | joined text | exec_options | ends at `:::` |
| --- | --- | --- | --- | --- | --- | --- |
| xargs | `-a -d -E -I -L -n -P -s -J -R -S --arg-file --delimiter --max-args --max-procs --max-chars --process-slot-var` | `e i l` | no | no | none | no |
| watch | `-n -q -s --interval --equexit --shotsdir` | `d` | no | yes | `-x --exec` | no |
| flock | `-w -E --timeout --wait --conflict-exit-code --start --length` | none | yes | no | none | no |
| parallel | `-j -P -N -n -L -I -a -S -d -C -E -s -U --jobs --max-procs --max-replace-args --max-args --arg-file --sshlogin --sshloginfile --delimiter --colsep --max-chars --delay --timeout --joblog --results --workdir --wd --tmpdir --load --memfree --retries --halt --tagstring --block --nice --env --header --recstart --recend` | `e i l` | no | yes | `-q --quote` | yes |

- `ARGUMENT_SOURCE_WORDS`: `:::`, `:::+`, `::::`, `::::+`.
- `EXEC_WORDS` moves here from `land_lane_calls.py`.
- `LaunchedCommand(NamedTuple)`: `words: list`, the launched words as typed; `text: str | None`, what a shell reads, or None when the launcher execs `words`. flock `-c` gives `text` with empty `words`. Plain watch and parallel give both.
- `LauncherRead(NamedTuple)`: `start: int`, the index after the options; `flags: frozenset`, the options read, each short-cluster flag on its own.
- `option_takes_next_word(word, value_options, attached_value_letters)`: True for an exact match in `value_options`; for a short cluster, True only when its first value-taking letter (required or attached-only) is its last letter and is a required one.
- `read_launcher_options(words, options)`: a `LauncherRead`, from index 1. A bare `--` ends the options. `start` never goes past `len(words)`. A cluster adds only the letters `flags_before_value` gives for the required and attached-only letters together (`-xn` gives `-x`; `-nx` and `-dx` give none). A `--long` word is added whole. A word taken as an option's value adds none.
- `launched_commands(program)`: empty when `runs_through_launcher` is False. find: one entry per `-exec`/`-execdir`, the words after it, no text. flock: skip the lock word, then `-c`/`--command` gives `text` (the next word, or an empty string), else words. parallel: cut the words at the first `ARGUMENT_SOURCE_WORDS` word. watch and parallel: with no flag in `exec_options`, `words` plus `text`, the words joined with blanks; with one, `words` only. xargs: words.
- The docstring names the known limits: abbreviated long options, unlisted parallel options, a parallel `--arg-sep`, `parallel ::: 'cmd'`, and `find -ok`/`-okdir`.

#### 3. Reader tests

**File**: `tests/scripts/test_launched_command.py`
**Changes**: new; the script path comes from one environment variable, as in `test_shell_command_words.py`. Cover:

- the `LAUNCHER_OPTIONS` key set;
- `option_takes_next_word` per shape (`-n`, `-n1`, `-0n`, `-in`, `-i`, `-dn`, `-nE`, `--max-args`, `--max-args=1`, `--max-lines`);
- `read_launcher_options` flags: `-x`, `--exec`, `-tx` and `-xn 1` read as exec; `-nx`, `-dx` and `-n -x` (the value word) do not;
- `launched_commands` per program: exec gives words and no text; plain watch and parallel give both; flock `-c` gives text only; parallel stops at each of the four argument-source words;
- two `-exec` clauses;
- no exception on cut-off input (`xargs`, `xargs -n`, `xargs --`, `flock`, `flock f`, `flock f -c`, `flock 9`, `watch`, `watch -n`, `watch -x`, `watch -xn`, `watch -x --`, `parallel`, `parallel -q`, `parallel -q :::`, `find . -exec`, `[]`).

#### 4. The detector

**File**: `claude/.claude/scripts/lib/land_lane_calls.py`
**Changes**: import `launched_command`. Keep base's `launched_command_starts` and its `program_runs_script` and `nested_code_text` reads unchanged, as candidates (`EXEC_WORDS` is imported from `launched_command`). Beside them, `launched_runs_land_lane` goes through the `launched_commands` entries: `text` is None: `words` through `step_runs_land_lane`; `text` is set: `text` through `runs_land_lane`, then `shell_command.nested_code_text(words)`, when not None, through `runs_land_lane`. A function of its own judges one entry. Update the module docstring.

#### 5. Change file

**File**: `docs/changes/` (the note that `build_changes.py new` prints, and the pages it rebuilds)
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "land_lane gate denies the script behind launcher options" --by claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-land-lane-launcher-options/docs/changes`. `kind: fix`, components `script/git-discipline-gate` and `script/land-lane`, evidence `judgment`, test `tests/scripts/test_git_discipline_gate.py::LandLaneGateTest::test_a_script_behind_launcher_options_is_denied`. Rebuild with the same `--root`. Result holds the failed-before, passes-after runs and the transcript sweep numbers.

#### 6. Transcript sweep (report only)

Run the draft over the Bash calls in `~/.claude/projects` that hold a launcher step or name land_lane, and compare old and new `runs_land_lane`. Report "parsed N of M" and the differing calls by class:

- An exception: stop the phase.
- Denied to allowed: stop the phase and report the call.
- Allowed to denied: continue when the launcher runs the script by a form in #1. Any other one stops the phase.

Owning criterion: AC9, every land_lane.py denial and allowance that held before this change still holds, except that AC2-AC6 forms become denied, and a launcher inside another launcher or its text is judged as the bare launcher is, over-denials included. "Its text" means only text the launcher itself runs (AC4, AC6); a land_lane.py name in a quoted string that is data (`xargs rg 'land_lane.py'`, AC7) stays allowed.

Size estimate: about 160 lines in the new module, +30/-30 in the detector, about 270 test lines. More than twice that: stop and report.

### Success Criteria

A launcher whose options take a value is read past them, and the script behind it is denied with the existing reason. A command that only names the script is allowed. `test_a_script_behind_launcher_options_is_denied`, `test_a_script_behind_flock_is_denied` and `test_a_launched_command_is_read_through_its_wrappers_and_text` fail before the change. `test_a_shell_text_behind_watch_or_parallel_is_denied` holds today's denials, so some of its forms pass before the change.

#### Automated Verification:

- [ ] **Test-verified**: the gate denies the launched forms, passes the mentions, and the reader handles cut-off input — `python3 tests/parallel_tests.py test_git_discipline_gate.py test_launched_command.py`
- [ ] **Lint-verified**: no findings — `bash tests/lint.sh claude/.claude/scripts/lib/launched_command.py claude/.claude/scripts/lib/land_lane_calls.py tests/scripts/test_launched_command.py tests/scripts/test_git_discipline_gate.py`
- [ ] **Agent-run**: the change log is valid — `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-land-lane-launcher-options/docs/changes`
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green

#### Manual Verification:

- N/A: the gate tests run the real gate process on each command.

## Phase 2: Close pass

### Overview

`/close-branch`. Review launches pass `--skip-gate full-check`.

### Success Criteria

- [ ] Quality checks green on the touched test files and lint; the GitHub script-tests run on the pushed hash is green
  - Scoped checks green; CI on pushed hash pending. Scoped runs on the final tree: test_git_discipline_gate.py 228 pass, test_launched_command.py 16 pass, lint clean on the four .py files. The GitHub script-tests run on the pushed hash is NOT yet run; it is read after the push and reported to agent-evals-c3-owner.
- [x] Every reviewer finding fixed, shown wrong, or put to the orchestrating session
  - code-reviewer 2 fix + 1 plan-impact (the held-denials reword, ruled by session agent-evals-c3-owner 2026-11-28, applied); smell-reviewer 1 nit fixed; test-intent 2 culls + 11 weak all fixed; plan-verifier clean.
- [x] The fix-diff gate passed
  - Round 1 flagged one held-denials sub-clause without a test plus lows; round 2 passed with 4 lows, fixed.
- [x] Every acceptance criterion mapped to a test or explicitly retired
  - Each live criterion maps to a LandLaneGateTest method; the withdrawn one is retired (decision 11).
- [x] Concentration counts stated
  - lib 195 added lines (trigger 100), branch 195 (trigger 300), TRIGGERED; diff split docs 64%, tests 18%, code 19%; OVERSIZED docs 63%: all new docs are plan-folder files, the change note and change-log counters; review-round1-shard-a.md (12 lines) kept.
- [x] Recap and smoke-test checklist delivered
  - Delivered in the close pass report.

#### Automated Verification:

- [x] **Agent-run**: `/close-branch` reports no open finding
  - "none open; the held-denials reword was ruled by session agent-evals-c3-owner".

#### Manual Verification:

- N/A: the close pass holds no behavior of its own.

## Testing Strategy

The gate tests run the gate as a process. The reader tests cover parsing and cut-off input.

## References

- `./00-ticket.md`, `./02-research.md`, `./03-decisions.md`
