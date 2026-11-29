# The suite hook denies a full suite for a one-script change

> Ticket: ./00-ticket.md (queue item a-full-test-suite-runs-for-a-one-script-toolkit)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

The Bash hook `inline_interpreter_hint.py` denies a full-suite command when the uncommitted change is one script under `claude/.claude/scripts` plus its test file. The deny names the scoped run: `parallel_tests.py` on that test file, then lint on the two files. Every doubt lets the call pass.

## Phase Status

- [x] Phase 1: Deny a full suite for a one-script change — contracts folded in, single slice (risk: low)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

"The pair": one script and its test file, and nothing else in the change outside `docs/`. "Place": the file or folder that says which repo a suite step runs in.

1. D1 A new `lib/one_script_change.py` holds the change rule and the deny text; `memory_cap_scope` gets the walk over suite steps; the gate calls both.
2. D2 Diff reader — `worktree_snapshot.status_entries(root, strict=True)`. Trade-off: an edit staged and then reverted counts as changed; the call has no timeout.
3. D3 Toolkit checkout — a top level with `tests/run.sh`, `tests/parallel_tests.py`, `tests/lint.sh` and `claude/.claude/scripts/`.
4. D4 A script edited with no test edit passes.
5. D5 Background and subagent calls are denied too.
6. D6 Order — after the inline deny, before the foreground deny.
7. D7 and Q3 A new script or a new test is still the pair.
8. D8 Each step that `step_is_full_suite` matches counts, judged at its place; one qualifying place denies. A `unittest discover -s <dir>` is judged at `<dir>`. Trade-off: that function's gaps stay.
9. Q1 Judged on the uncommitted diff; a committed tree passes.
10. Q2 A file under `docs/` neither counts nor lifts the deny, a rename inside `docs/` included; any other file outside the pair lifts it.
11. Q4 The text says what to do for a user-asked suite by reader. No flag.
12. Doubt passes — no or relative `cwd`, a folder the shell expands, a wrapper, option or program outside the listed forms, a substitution, a git error, an unborn HEAD.
13. The test of a script is the exact `test_<stem>.py` name; another name passes.

## Approaches Considered and Not Taken

Four.

- Extend `foreground_full_suite` and `background_deny_text` with the diff: ties git state to a pure matcher and misses background and subagent calls.
- `tests/changed_scope.py`: reads the merge base with origin/master, not the uncommitted diff.
- A check inside `tests/run.sh`: also stops the user's `!` run, CI, `full_check.py` and `land_lane.py`.
- The text of `uncommitted_change.hunk_lines`: parses rendered lines.

## Constraints

- No edit to `review/full_check*.py`, `lib/suites_on_github.py`, `lib/git_commit_calls.py`, `gates/git_discipline_gate.py`, any `settings.json` or any CLAUDE.md except owner lines in `claude/.claude/scripts/CLAUDE.md`.
- No full suite on this machine (the user's ruling, 2026-11-28). The gate is the GitHub script-tests run on the pushed hash. Every test command below runs with this prefix: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`.
- No second command parser: step words go through `program_words`. No opt-out flag or variable.
- A script under `claude/.claude/scripts/lib/` is never denied.
- Fail open: an exception in the new code, a failing `git status` included, passes the call and is reported on stderr with the hook's name. No repo, an unborn HEAD or an earlier git call that fails is a silent pass.
- `memory_cap_scope.py` gets no new top-level import: tests copy it alone beside a gate. `foreground_full_suite` does not change.
- Python 3.10. No new dependency. Existing tests stay unmodified.

## External Contracts

- Claude Code PreToolUse Bash payload (exercised, existing hook tests): `tool_input.command`, `tool_input.run_in_background`, `agent_id`, `cwd`. A real payload's `cwd` is an absolute path; existing hook tests send none, and then the new check stays silent.
- `git status --porcelain -z` (exercised through `status_entries`): two-letter code per path; a rename gives the new path and its old path. If broken, the call passes.
- `full_check.py` and `land_lane.py` run the suite as a subprocess (declared-only): no hook sees it, so neither is denied.

## Approach

`memory_cap_scope.full_suite_places` says where each full-suite step runs. `one_script_change` says whether that repo's uncommitted change is the pair and words the deny. The gate joins them in one helper with its own fail-open `except`.

## Dependencies

None to install.

### Reuse Map

| Unit | Location | Use |
|---|---|---|
| `step_is_full_suite`, `program_words`, `run_script_word`, `RUN_SCRIPT`, `TEST_WORDS`, `program_after_systemd_run`, `SYSTEMD_RUN_VALUE_OPTIONS`, `CAPPED_PREFIX` | `lib/memory_cap_scope.py` | suite steps and the capped prefix |
| `placed_commands` | `lib/shell_steps.py:151` | each step's folder |
| `shell_code` | `lib/shell_statements.py` | command text |
| `command_options`, `without_assignments`, `command_after_wrappers` | `lib/shell_command.py` | option and wrapper words |
| `path_word`, `UNREAD_FOLDER` | `lib/shell_directory.py:10`, `:28` | folder words |
| `step_runs_test_runner_script` | `lib/check_scope.py:752` | `python3 tests/parallel_tests.py` |
| `status_entries` | `lib/worktree_snapshot.py:24` | the uncommitted change |
| `git_output`, `work_tree_top` | `lib/script_utils.py:357`, `:788` | HEAD check, repo of a place |
| `DOCS_FOLDER` | `lib/notes_paths.py:14` | the `docs/` prefix |
| `emit_decision` | `lib/hook_input.py` | the deny |
| `git` | `tests/scripts/merge_fixtures.py` | test repo |
| `hook_input`, `RUN_WITH_SCOPE` | `tests/scripts/test_memory_cap_scope.py` | hook payload, the forced-cap child |
| `wrapper_chain`, `GROUP_WORDS`, `substitution_spans` | `lib/shell_command.py` | wrappers and substitutions |

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: Deny a full suite for a one-script change

### Overview

A full-suite Bash call in a toolkit checkout whose uncommitted change is the pair is denied, with the scoped run in the text.

### Changes Required:

#### 1. Tests first

**File**: `tests/scripts/test_one_script_change.py` (new)
**Changes**: `ONE_SCRIPT_CHANGE_HOOK` names the hook, default `toolkit_paths.GATES_DIR / "inline_interpreter_hint.py"`. The file writes its own hook runner: it reads that variable, sends the payload and takes `env` (the runners of `test_memory_cap_scope.py` use a fixed hook path). A temp git repo holds the four checkout paths and two committed scripts with their tests. All through the hook subprocess. Write it before step 2 and run it: the first Denied case must fail.

Denied (`S` is `claude/.claude/scripts`, the change is `S/tools/foo-bar.py` and `tests/scripts/test_foo_bar.py`, both modified):
- `bash tests/run.sh`; the reason names `parallel_tests.py test_foo_bar.py`, then `lint.sh` with both files.
- The same with: the cap forced on; no scope host; `run_in_background` true; an `agent_id`; `python3 tests/parallel_tests.py`; `timeout 60 bash tests/run.sh`; `python3 -m unittest discover`; an absolute `run.sh` with `cwd` outside the repo; `cd <repo> && bash tests/run.sh`; a chain of two steps, the suite second; `<CAPPED_PREFIX> bash tests/run.sh`; `nohup env A=1 timeout 5 bash tests/run.sh > /tmp/x.log 2>&1`; `if bash tests/run.sh; then echo; fi`; `python3 -m unittest discover -s tests/scripts -v`; `pytest`.
- Other shapes of the pair: untracked script and test; both staged; a docs plan and a change note beside it; a rename inside `docs/` beside it.
- Each command in the reason, run back through the hook in the foreground, exits 0 with no output; once with a space in the repo path.
- The scoped deny replaces the foreground text for an uncapped foreground suite.
- The reason tells a subagent or lane session to report to its caller, and only the main session to give the user a `!` line; it names no opt-out.

Not denied by the scoped text:
- Change: script only; test only; clean tree; a second script; the test of another script; another untracked toolkit file; root `README.md`; a lib script with its test; a script whose test has another name; a deleted test; a renamed script; a file renamed out of `docs/`; an `AA` conflict.
- Repo: one of the four checkout paths missing; an unborn HEAD; a folder in no repo.
- Doubt: no `cwd`; a relative `cwd`; `cd $X && bash tests/run.sh`; `bash $X/tests/run.sh`; `env -C <dir>`; `sudo -D <dir>`; `systemd-run --user --scope --working-directory=<dir> bash tests/run.sh`; `uv run --directory <dir> bash tests/run.sh`; `docker exec c bash tests/run.sh`; `bash $(git rev-parse --show-toplevel)/tests/run.sh`; `python3 -m unittest discover -s <other repo>`. Step 5 lists the rest at the walk.
- A targeted run; a heredoc whose body names `run.sh`.
- An inline-interpreter call keeps the inline text.
- A git stub that fails `status`: no scoped deny, stderr names the hook, and the foreground deny still answers.

#### 2. Where the suite steps run

**File**: `claude/.claude/scripts/lib/memory_cap_scope.py`
**Changes**: a step has a place only in a form listed here. Any other form is doubt and has none (decision 12).
- `full_suite_places(command, start_dir) -> list[str]`: an absolute path for each full-suite step with a known place, in order. `[]` when `TEST_WORDS` does not match; when `shell_code`, or `placed_commands` over it, raises ValueError; or when `shell_command.substitution_spans` of the shell code is not empty. It keeps a placed command whose `simple_command` (not `words`) is `step_is_full_suite`, whose `directory` is known and for which `step_stays_in_folder(simple_command)` is true. The place is `os.path.normpath` of `path_word(word)` joined to `directory`, `word` being `suite_place_word(program_words(without_assignments(simple_command)))`. No place when the word is None, when `UNREAD_FOLDER` matches it, or when the result is not absolute.
- `step_stays_in_folder(words) -> bool`, on the words after `without_assignments`: `wrappers_stay_in_folder(words)`; and, when `command_after_wrappers(words)` is a `systemd-run`, `scope_stays_in_folder` of it and `wrappers_stay_in_folder` of `program_after_systemd_run` of it.
- `wrappers_stay_in_folder(words) -> bool`: each name of `shell_command.wrapper_chain(words)` but the last is in `STAYING_WRAPPERS` or `shell_command.GROUP_WORDS`, and no `env` among the wrapper words (those in front of `command_after_wrappers(words)`) has an option as its next word. `STAYING_WRAPPERS`: `env timeout nice nohup time command exec builtin stdbuf setsid detach ionice unbuffer taskset nocorrect noglob -`.
- `scope_stays_in_folder(words) -> bool`, from `command_options(words, SYSTEMD_RUN_VALUE_OPTIONS)`: `--scope` is there, and each option is `--user`, `--scope`, `--quiet`, `--slice`, or `-p` / `--property` with a value that starts with `Memory`, in the `--x v` or `--x=v` spelling. Any other spelling, such as `-q` or `-pMemoryMax=8G`, is doubt.
- `suite_place_word(words) -> str | None`: the `run_script_word` that `RUN_SCRIPT` matches; else `words[1]` when `step_runs_test_runner_script`; else, for a python program with `-m unittest`, its start folder; else `"."` for `pytest` alone or `python -m pytest` with no further word; else None (npm, pnpm, yarn, make and cargo do not run the toolkit suite).
- `unittest_start_folder(words) -> str | None`, on the words after `unittest`, one leading `discover` dropped: None unless every word is a known option or its value, read with `command_options`. Known: `-v -q -f -b -c` and their long forms; `-s`/`--start-directory` and `-p`/`--pattern` with a value word. `-k` (any value), a `-p`/`--pattern` value other than `test*.py` or `test_*.py`, a positional word, `-t` and a joined value (`-sDIR`, `--start-directory=DIR`, `--pattern=X`, `-pX`) give None. The answer is the last `-s` value, else `"."`.
- `shell_steps`, `shell_directory` and `check_scope` are imported inside the functions that use them.

#### 3. The change rule

**File**: `claude/.claude/scripts/lib/one_script_change.py` (new)
**Changes**:
- `is_toolkit_checkout(root)`: D3.
- `test_file_for(script)`: `tests/scripts/test_<stem>.py`, each `-` of the stem read as `_`.
- `script_and_test(root)`: the `(script, test)` paths, or None. None when `git rev-parse --verify -q HEAD` fails. Reads `status_entries(root, strict=True)`. Leaves out a path under `DOCS_FOLDER` whose rename origin, if any, is under it too; any other rename origin gives None. Exactly two paths must remain, each code one of `" M"`, `"M "`, `"MM"`, `"A "`, `"AM"`, `" A"`, `"??"`. One is under `claude/.claude/scripts/`, not under its `lib/`, and not a `.md` file; the other is its `test_file_for` and is a file on disk.
- `scoped_run_text(root, script, test, cap_available)`: names the script and the test, then two backticked calls with absolute `shlex.quote`d paths: `<CAPPED_PREFIX> python3 <root>/tests/parallel_tests.py <test file name>` (prefix only with `cap_available`) and `bash <root>/tests/lint.sh <root>/<script> <root>/<test>`. Then the Q4 sentence. No flag, variable or "commit first".
- `one_script_deny_text(places, cap_available)`: the text for the first place whose `work_tree_top` is a toolkit checkout with a pair, else None.

#### 4. The hook

**File**: `claude/.claude/scripts/gates/inline_interpreter_hint.py`
**Changes**:
- `scoped_run_deny_text(payload, command, cap_available)`: None unless `payload["cwd"]` is an absolute string. Imports `one_script_change` only when places exist. Its own `except Exception as error` writes the hook name and the error to stderr and returns None; the comment says it fails open on purpose.
- `main`: the result goes into a named variable and one `elif` after the inline deny emits it. `agent_id` and `run_in_background` are not read. A helper takes over when the complexity gate (limit 10) objects.
- The docstring's order names the new answer.

#### 5. Walk tests

**File**: `tests/scripts/test_memory_cap_scope.py`
**Changes**: `full_suite_places` gives one place for each `FULL_SUITES` form but `npm_test`, which the test names as dropped, and none for each `TARGETED_RUNS` form. `unittest_discover` gives `<start>/bin`, `bare_pytest` gives `<start>`. Every form with a place is also a `foreground_full_suite`.

Doubt forms, each with no place:
- `uv run --directory <dir> bash tests/run.sh`; `uv run bash tests/run.sh`; `poetry run pytest`.
- `docker exec c bash tests/run.sh`; `docker exec -w <dir> c bash tests/run.sh`; `docker run i bash tests/run.sh`; `podman exec c bash tests/run.sh`; `docker compose exec web bash tests/run.sh`.
- `systemd-run --user --scope` with each of `-M h`, `--root-directory <dir>`, `-p WorkingDirectory=<dir>`, `-pWorkingDirectory=<dir>`, `--property WorkingDirectory=<dir>`, `--property=WorkingDirectory=<dir>`, `--working-directory <dir>`, `--working-directory=<dir>` (also behind `timeout 60`); `systemd-run --user bash tests/run.sh`; `systemd-run --user --scope docker exec c bash tests/run.sh`.
- `env -S '-C <dir>' bash tests/run.sh`; `env --chdir=<dir> bash tests/run.sh`; `nohup env -C <dir> bash tests/run.sh`; `sudo -i bash tests/run.sh`; `sudo bash tests/run.sh`.
- `npm --prefix <dir> test`; `pnpm -C <dir> test`; `yarn --cwd <dir> test`; `npm test`; `pytest --rootdir <dir>`.
- `python3 -m unittest discover <dir>`; `discover -t <dir> -s x`; `discover -s<dir>`; `discover --start-directory=<dir>`; `discover -s tests/scripts -p test_foo_bar.py`, the same with `-k test_one`, and the same with `-p 'test_foo*.py'`.
- `bash $(git rev-parse --show-toplevel)/tests/run.sh`; the backtick form; `cd $(git rev-parse --show-toplevel) && bash tests/run.sh`.

#### 6. Owner lines

**File**: `claude/.claude/scripts/CLAUDE.md`
**Changes**: one line: `lib/one_script_change.py` (`script_and_test`, `one_script_deny_text`) owns whether the uncommitted change is one toolkit script plus its test, and the scoped-run deny text; `lib/memory_cap_scope.py` `full_suite_places` owns a command's full-suite steps with the place of each.

#### 7. Change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: the main session writes it. It names each new test as `file::test`, and states that a branch of several scripts with one uncommitted is denied on the uncommitted diff, that a committed tree passes, and that `full_check.py` and `land_lane.py` run the suite as a subprocess no hook sees.

### Edge Cases

| Case | Behavior |
|---|---|
| Several suite steps | the first qualifying place decides |
| `git merge x && bash tests/run.sh` | judged on the tree before the merge |
| `merge --no-commit` that leaves the pair | denied |
| `REAL_PLANS=1 bash tests/run.sh` | denied |
| `bash -c '...'`, `bash -x tests/run.sh`, `cd tests && bash run.sh` | pass, as `step_is_full_suite` reads them |
| `cd <dir> &` | keeps the folder `placed_commands` gives |

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the new hook tests pass (RED before the change: unknown file) — `python3 tests/parallel_tests.py test_one_script_change.py`
- [ ] **Test-verified**: the hook's old tests and the import test pass (GREEN before the change) — `python3 tests/parallel_tests.py test_memory_cap_scope.py test_inline_interpreter_hint.py test_hook_module_imports.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh claude/.claude/scripts/lib/one_script_change.py claude/.claude/scripts/lib/memory_cap_scope.py claude/.claude/scripts/gates/inline_interpreter_hint.py tests/scripts/test_one_script_change.py tests/scripts/test_memory_cap_scope.py`
- [ ] **Agent-run**: the Denied tests run with `ONE_SCRIPT_CHANGE_HOOK` naming the hook in a worktree of `8186e3ea9`, and each fails; the list is recorded.
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green.

#### Manual Verification:

- [ ] N/A: the tests run the real hook by subprocess.

**Size estimate**: about 145 script lines and 230 test lines. More than twice that stops for a report before review.

---

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_one_script_change.py test_memory_cap_scope.py test_inline_interpreter_hint.py`
- [ ] **Lint-verified**: lint passes on the changed scripts — `bash tests/lint.sh claude/.claude/scripts/lib/one_script_change.py claude/.claude/scripts/lib/memory_cap_scope.py claude/.claude/scripts/gates/inline_interpreter_hint.py tests/scripts/test_one_script_change.py tests/scripts/test_memory_cap_scope.py`
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Out of Scope

A deny for a script-only change; the branch's committed change; `claude/.claude/skills/*/scripts`; the files the Constraints close; opt-outs.

## Refactor Candidates

The repeated `TEST_WORDS` and unreadable-command guard in `memory_cap_scope.py`; one shared reader of the run-script word. Not part of this plan.

## Testing Strategy

The real hook runs by subprocess on a real temp git repo. `full_suite_places` is also tested as a pure function over the existing command tables.

## Plan Deviations

None.
