---
date: 2026-11-28
git_commit: 2b911de224e4fcbd792e8c31dbc037b44ec0c050
branch: fix/land-lane-launcher-options
topic: How the land_lane call detector reads a shell command, the shell word helpers it uses, its caller and tests
tags: [land_lane_calls, shell_command, shell_command_words, shell_quoting, shell_statements, git_discipline_gate]
status: complete
---

# Research: land_lane call detection

All paths are under `claude/.claude/scripts/` unless noted as `tests/`.

## Findings

### Q1. How `lib/land_lane_calls.py` decides

Entry: `runs_land_lane(command)` (`lib/land_lane_calls.py:108-112`).

1. `code = shell_statements.shell_code(command)` (heredoc bodies, comments cut, line continuations joined).
2. `shell_command.step_words(code)` gives one word list per step, wrappers peeled.
3. Result is `any(step_runs_land_lane(words) ...)`.

`step_runs_land_lane(words)` (`:94-105`):
- `program = memory_cap_scope.program_words(words)` (`lib/memory_cap_scope.py:134-141`). It runs `command_after_wrappers`, then `program_after_systemd_run`, then `command_after_wrappers` again. An empty program gives False.
- `program_runs_script(program)` gives True.
- `launched_runs_land_lane(program)` gives True.
- Otherwise `nested_code = shell_command.nested_code_text(program)`. When it is not None, the result is `runs_land_lane(nested_code)`, which recurses.

There is no separate command-word finder. The "command word" is `program[0]` after `program_words` peels wrappers. `shell_command_words.command_word_index` is not used here.

`program_runs_script(program)` (`:44-63`) returns True when:
- `names_script(program[0])` is true. This is `os.path.basename(word) == "land_lane.py"` (`:17`, `:21-22`).
- `shell_runs_launched_script(program)` is true (`:31-41`). `program[0]` is in `shell_command.SHELL_INTERPRETERS`, the first non-option word is a `hook-python` launcher (`is_python_launcher`, `:25-28`), and `program_runs_script` is true on the words from that launcher on.
- `program[0]` is a Python interpreter (`shell_command.interpreter_family(...) == "python"`, or `is_python_launcher`), and `skip_options(program, 1, value_options)` (value options `-W -X -Q`) lands on a word that names the script. Or the word before it is `-m` and it equals `land_lane` (`MODULE_NAME`, `:18`).
- Any other interpreter family returns False.

`launched_command_starts(program)` (`:66-80`):
- It returns `[]` unless `shell_command.runs_through_launcher(program)`. That holds for `xargs`, `parallel`, `watch`, `flock`, or `find` with `-exec` or `-execdir` (`lib/shell_command.py:60`, `:146-153`).
- Candidate start indexes are the word after `-exec` or `-execdir`, the first non-option word (`skip_options(program, 1, set())`), and every Python interpreter word.
- `launched_runs_land_lane` (`:83-91`) tests each start with `program_runs_script`, and with `nested_code_text` followed by a recursive `runs_land_lane`.

### Q2. Command-word identification and wrappers

`lib/shell_command.py`:
- Wrapper tables:
  - `WRAPPER_VALUE_OPTIONS` (`:82-106`). Keys: env, sudo, doas, timeout, nice, nohup, time, command, exec, builtin, stdbuf, setsid, detach, ionice, unbuffer, taskset, nocorrect, noglob, `-`. Each maps to its value-taking options.
  - `WRAPPERS_WITH_A_LEADING_VALUE = {"timeout","taskset"}` (`:107`).
  - `RUNNER_WRAPPERS` (`:109-119`): uv, poetry, pipenv, peeled only when followed by `run`.
  - `GROUP_WORDS` (`:57`).
  - `LAUNCHER_PROGRAMS` (`:60`).
  - `CONTAINER_PROGRAMS` and `COMPOSE_PROGRAMS` (`:62-64`).
  - `ARGUMENT_RUNNER_PROGRAMS = ("eval","su","script","ssh")` (`:66`).
  - `SHELL_INTERPRETERS` (`:58`).
  - `INTERPRETER_FAMILIES` (`:120-136`).
  - `CODE_RUNNERS` regex (`:72`).
- `command_after_wrappers(words, peel_containers=True)` (`:650`) takes the last list of `_peeled_word_lists` (`:667`). That generator drops assignments (`without_assignments`) and calls `_peel_wrapper_once` (`:683`). The peel order is: docker/podman exec or run, a `GROUP_WORDS` word, a `RUNNER_WRAPPERS` word, then a `WRAPPER_VALUE_OPTIONS` word.
  - `_peel_option_wrapper` (`:706`) uses `skip_options(..., clusters_take_values=True)` and, for timeout and taskset, drops one leading value. `command -v` and `command -V` are not peeled.
- `wrapper_chain(words)` (`:660`) gives the wrapper basenames.
- `step_words(command)` (`:732`): `split_simple_commands`, with a fallback of `segment_words` per `split_command_steps` step when shlex fails. It then runs `peeled_commands` (`:716`).
- `resolved_command_words` (`:722`) does the same with `join_line_continuations`. It returns `[]` when shlex fails.
- `nested_code_text(words)` (`:834`) returns a shell `-c` text (`shell_code_argument`, `:815`), an `eval` joined text, or an `ssh` last word that contains a blank.
- `skip_options` (`:513`) skips words that start with `-`, together with their values.

`lib/shell_command_words.py`:
- `command_word_index(raw_words, name)` (`:42-65`):
  - It unquotes each raw word and skips leading `(`-only words.
  - It strips leading `(`, then calls `command_after_wrappers(unquoted[first:], peel_containers=False)`.
  - It computes `command_index = len(raw_words) - len(peeled)` and returns it when `raw_word_names_command(raw_words[command_index], name)`; otherwise None.
- `raw_word_names_command` (`:32`) and `word_names_command` (`:26`) compare by `os.path.basename`.
- `script_call_arguments(command, script_name)` (`:84`) and `command_call_arguments(command, command_name)` (`:73`) read `shell_code`, then `resolved_command_words(code) or step_words(code)`.
  - `script_call_arguments` scans every word of each step for a basename match. It does not check position, so `grep -n x /x/code_wait.py` counts (`tests/scripts/test_shell_command_words.py:126`).
  - `command_call_arguments` matches `words[0]` only.

### Q3. Quoted strings, heredocs, comments

`lib/shell_quoting.py`:
- `quoted_positions(command, unclosed_is_quoted=True)` (`:27`) uses `_QuoteScan` (`:87`). It returns the indexes inside quotes, inside a comment, or after a backslash outside single quotes. A `$(...)` or backtick span inside double quotes is read with its own quote state. A quote that never closes covers the rest, unless `unclosed_is_quoted=False`.
- `literal_positions` (`:41`), `starts_comment` (`:49`).
- `strip_comments(command)` (`:188`) cuts from `#` to end of line outside quotes. After an unclosed quote the tail is re-read as its own command.
- `join_line_continuations` (`:64`), `unquoted_matches(pattern, text, extra_hidden)` (`:209`), `without_quote_characters` (`:21`), `shell_word` (`:12`).

`lib/shell_statements.py`:
- `shell_code(command)` (`:125-132`) is `strip_heredocs`, then `strip_comments`, then `join_line_continuations`.
- `strip_heredocs` (`:101`):
  - It cuts the body and terminator of each heredoc.
  - The body of a heredoc fed to a shell (`bash <<EOF`) stays, wrapped in `(`/`)` lines.
  - `$(...)` and backtick spans in an unquoted-delimiter body stay (`substitution_pieces`, `:92`).
  - `<<` inside quotes, comments or arithmetic, and `<<<`, open none. A heredoc with no terminator is not cut.
- `shell_code` does NOT blank quoted strings. Quoted words stay in the text, and `shlex` in `step_words` resolves them to words.
- `clean(command, quotes=None)` (`:551`) is separate. It blanks heredocs, quoted strings (`QUOTED`, `:36`) and comments. It is used by `statements` (`:581`) and `statement_word_pairs` (`:601`). `land_lane_calls` does not use it.
- Other helpers: `strip_stored_heredocs` (`:172`), `without_ansi_c_quotes` (`:653`), `runs_script_file` (`:270`), `launcher_as_interpreter` (`:305`), `trusted_script_path` (`:316`), `INTERPRETER_LAUNCHER_SCRIPTS = {"hook-python": "python3"}` (`:27`).

How a mention stays a non-run in `land_lane_calls`: a quoted string such as `echo "python3 tools/land_lane.py x"` is one word of `echo`, so `program[0]` is `echo`. A heredoc body is cut by `shell_code`. A comment is cut.

Callers of `shell_code` (files that import or call it): gates/rg_path_gate.py, tools/pipe_shell_check.py, gates/quality_check_cap.py, gates/inline_interpreter_hint.py, gates/git_discipline_gate.py, lib/fork_review.py, lib/docker_run_names.py, lib/directory_emptying_deletes.py, lib/land_lane_calls.py, lib/git_calls.py, lib/memory_cap_scope.py, lib/shell_command_words.py (defined in lib/shell_statements.py).

Files that use `quoted_positions` or `unquoted_matches`: tools/pipe_shell_check.py, gates/quality_check_cap.py, gates/inline_interpreter_hint.py, lib/shell_steps.py, lib/shell_expansion.py, lib/git_calls.py, lib/shell_command_words.py (`before_subshell_closer`), lib/shell_command.py, lib/shell_statements.py.

### Q4. Callers of `runs_land_lane`

- One production caller: `gates/git_discipline_gate.py:462`, in `check_land_lane(command)` (`:459-465`). It is called from `run()` at `:448`, after `check_shared_clone_commit` and before `judged_push_folders`.
- When true it raises `DenyError("[git-discipline-gate] land_lane.py pushes to master, so only the user runs it, as a `!` line. Do not run it. Hand the user the `!` line that runs it instead.")`.
- `main()` (`:799-812`) catches `DenyError` and calls `hook_input.emit_decision("deny", str(denied))`.
- The gate is wired in `claude/.claude/settings.json:355` as `sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/git_discipline_gate.py`, in the PreToolUse Bash list. It has no `if` filter, and sits after `inline_interpreter_hint` and `rg_path_gate` and before `quality_check_cap` and `coder_gate bash-hook`.
- Also referenced: the docstring rule 12 (`gates/git_discipline_gate.py:49`) and the owner line (`CLAUDE.md:41`).
- The internal calls (`launched_runs_land_lane` `:89`, `step_runs_land_lane` `:105`) are recursive. No other script, skill or agent calls it.

### Q5. How `tools/land_lane.py` is invoked

- Searching outside `tests/`, `docs/plans/` and `docs/changes/` finds no invocation in a skill, agent or hook command. The files naming it are `scripts/CLAUDE.md`, `gates/git_discipline_gate.py`, `lib/land_lane_calls.py` and `tools/land_lane.py`.
- `tools/land_lane.py:1-2` usage: `land_lane.py <lane worktree> [--main <main checkout>] [--base master] [--remote origin]` and `land_lane.py --help`. Its steps end by running `pull_keep_index.py`. Its `rerun: <command>` line is printed on stops.
- `docs/changes/notes/2026-11-24-land-lane-lands-a-dotfiles-lane-on-the-first-run.md:21` gives `tools/land_lane.py <lane worktree> [--main ~/dotfiles] [--base master] [--remote origin]`.
- Forms in the test fixtures (`tests/scripts/test_git_discipline_gate.py:1881-1904`): `python3 claude/.claude/scripts/tools/land_lane.py my-lane`; `python3 -u ~/.claude/scripts/tools/land_lane.py`; bare `~/.claude/scripts/tools/land_lane.py`; `python3 -X dev`; `python3 -W ignore`; `python3 -m land_lane ~/lane` after a `cd` into `tools`; `sh ~/.claude/scripts/tools/hook-python .../land_lane.py`; and the bare `~/.claude/scripts/tools/hook-python .../land_lane.py`.
- `tests/scripts/toolkit_paths.py:25` defines `LAND_LANE_SCRIPT` (env `LAND_LANE_SCRIPT` or `TOOLS_DIR / "land_lane.py"`).

### Q6. Other gates finding a named command behind wrappers

- `lib/git_commit_calls.py`:
  - `runs_commit_call(words)` (`:191`) runs `command_after_wrappers(words)`, then `git_call_starts` (`:218`).
  - `git_call_starts` returns `[0]` when `is_git_word(words[0])`. Otherwise, when `runs_through_launcher(words)`, it returns every index whose word `is_git_word`. Otherwise `[]`.
  - `git_call_commits(words)` (`:163`) reads `git_options`, the subcommand and the arguments.
  - `git_commit_dirs` (`:262`) places each commit through `shell_steps.placed_commands` and `commit_read_steps` (`:254`), which uses `strip_stored_heredocs`.
- `lib/check_scope.py`: `runs_tests(command)` (`:657`) uses `split_simple_commands` and `without_assignments`. It returns False on ValueError. `step_runs_tests(words)` (`:687`) reads runner words anywhere in the step. `is_check` (`:896`) uses `step_words`. `path_program_runs_tests` (`:718`) reads a path-form program. `runner_family` (`:839`) is a regex over the text.
- `lib/docker_run_names.py:59` and `lib/directory_emptying_deletes.py:109` use `shell_command_words.command_word_index(raw_words, name)`.
- `lib/fork_review.py:30`, `code/fork_children.py:41` use `script_call_arguments` / `command_call_arguments` (any word position for scripts).
- `lib/memory_cap_scope.py` has `program_words` (`:134`), reused by `land_lane_calls` (the systemd-run front is peeled there).
- `lib/shell_statements.py` `runs_script_file` (`:270`) and `launcher_as_interpreter` (`:305`) handle `hook-python`.

### Q7. `tests/scripts/test_git_discipline_gate.py`

- Imports and path setup (`:1-34`). `SCRIPT = (HOOK_SCRIPTS_DIR env or toolkit_paths.GATES_DIR) / "git_discipline_gate.py"` (`:31-32`).
- `GateCaseBase(unittest.TestCase)` (`:37`), with no tests of its own:
  - `setUp` makes `self.tmp`.
  - `repo_on(branch, claude_md)` runs `git init` and `symbolic-ref`.
  - `run_raw(stdin, cwd, env_extra)` runs the gate as a subprocess with `HOME` and `TMPDIR` set to the temp folder.
  - `run_command(command, cwd, branch="feature", transcript_path, agent_type)` builds `{"tool_input":{"command":...}}` JSON.
  - `reason_of(finished)` asserts returncode 0, empty stderr and `permissionDecision == "deny"`, and returns the reason.
  - `assert_denied(command, expected_start)` asserts the reason starts with the text.
  - `assert_allowed(command)` asserts `(0, "", "")`.
  - `write_transcript`, `typed_prompt` (`:62-78`).
- `LandLaneGateTest(GateCaseBase)` (`:1876-1928`):
  - `DENIED = "[git-discipline-gate] land_lane.py pushes to master"`.
  - `test_every_form_that_runs_the_script_is_denied` loops 21 forms with `subTest` and also asserts the reason contains "only the user runs it, as a `!` line".
  - `test_a_mention_that_runs_nothing_passes` loops 13 mentions: echo, rg, grep, cat, `parallel_tests.py test_land_lane.py`, `-m unittest test_land_lane`, `tools/other.py land_lane.py`, `git status`, a quoted heredoc, `git log --grep`, `xargs rg land_lane.py`, `bash -c 'echo land_lane.py'`, `hook-python .../other.py land_lane.py`.
- The land-lane check is reached through the gate subprocess: `run()` then `check_land_lane` (`gates/git_discipline_gate.py:448`).
- Other classes in the file: GitDisciplineGateTest, DestructiveGitCallsTest, PushReviewedTreeTest, PushUnruledAsksTest, PushNotesOnlyTest, DirectoryEmptyingGateTest, UnnamedDockerRunGateTest, SharedCloneCommitTest, NamesProtectedBranchTest.

### Q8. Other tests

In `tests/scripts/`:
- test_shell_command_words.py (`command_word_index`, `raw_word_names_command`, `script_call_arguments`, `command_call_arguments`)
- test_shell_command.py
- test_shell_quoting.py
- test_shell_statements.py
- test_memory_cap_scope.py
- test_hook_python.py
- test_land_lane.py (tests `tools/land_lane.py` itself, not the detector)
- toolkit_paths.py

No file named `test_land_lane_calls.py` exists. `rg` finds no reference to `land_lane_calls` or `runs_land_lane` anywhere under `tests/`; the detector is exercised only through `LandLaneGateTest`.

### Q9. Deny reporting and fail mode

- `lib/gate_refusal.py`: `decision_line(decision, reason)` (`:31`) writes one JSON line `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":<reason>}}`. `refusal_reason` (`:24`) prefixes `[hook_name]` when the reason has no tag. `emit_decision` (`:41`) writes it to stdout. Exit code 0.
- `git_discipline_gate.py`:
  - `main()` (`:799`) returns 0 under `CLAUDE_SKIP_HOOKS`.
  - A `DenyError` gives `emit_decision("deny", ...)`.
  - Any other exception gives a deny "internal error (exit 1) — failing closed".
  - Unparsable input gives a deny "hook input did not parse — failing closed".
  - The docstring says "Fails closed on internal error". `check_land_lane` docstring says "Fails closed like the rest of the gate: a step the parser cannot read is still cut on its operators."
  - `hook_input.run_gate(main)` (`lib/hook_input.py:367`) exits 2 with a stderr line when an exception escapes `main`.
- Other gates: `rg_path_gate.py:11` fail-open. `wait_loop_gate.py:287` fail-open (`except Exception`). `quality_check_cap.py:35`: "Fails closed only on the PreToolUse Bash path; state errors fail open".
- `import_guard.guard("git-discipline-gate", __name__)` (`gates/git_discipline_gate.py:~73`) gives exit 2 when an import crashes.

## Dormant scaffolding

- `runs_land_lane`: one production caller (`gates/git_discipline_gate.py:462`).
- `shell_command_words.command_word_index` and `raw_word_names_command` have production callers only in `docker_run_names.py:59` and `directory_emptying_deletes.py:109`. `land_lane_calls` does not call them.
- `shell_command.wrapper_chain` (`lib/shell_command.py:660`): one production caller, `gates/wait_loop_gate.py:260`; none in tests.
- `shell_statements.clean`/`statements`/`statement_word_pairs` are not used by `land_lane_calls`.

## Code References

- `lib/land_lane_calls.py:108` — `runs_land_lane`
- `lib/land_lane_calls.py:94` — `step_runs_land_lane`
- `lib/land_lane_calls.py:44` — `program_runs_script`
- `lib/land_lane_calls.py:66` — `launched_command_starts`
- `lib/land_lane_calls.py:31` — `shell_runs_launched_script`
- `lib/memory_cap_scope.py:134` — `program_words`
- `lib/shell_command.py:82` — `WRAPPER_VALUE_OPTIONS`
- `lib/shell_command.py:650` — `command_after_wrappers`
- `lib/shell_command.py:732` — `step_words`
- `lib/shell_command.py:834` — `nested_code_text`
- `lib/shell_command.py:146` — `runs_through_launcher`
- `lib/shell_command_words.py:42` — `command_word_index`
- `lib/shell_statements.py:125` — `shell_code`
- `lib/shell_quoting.py:27` — `quoted_positions`
- `gates/git_discipline_gate.py:459` — `check_land_lane`
- `gates/git_discipline_gate.py:799` — `main`
- `claude/.claude/settings.json:355` — hook wiring
- `tests/scripts/test_git_discipline_gate.py:1876` — `LandLaneGateTest`

## Patterns Found

- Detectors pass the command through `shell_code`, then `step_words` or `resolved_command_words` (wrappers peeled), then test the program word by basename.
- Launcher handling goes through `runs_through_launcher`, which `git_commit_calls.git_call_starts` also uses.
- Nested command text (`-c`, `eval`, `ssh`) goes through `nested_code_text` and a recursive call.
- Gate tests drive the gate as a subprocess and assert on the deny JSON reason prefix.
- Scripts CLAUDE.md names each fact's owner. `land_lane_calls.runs_land_lane` is the owner line for whether a command runs land_lane.

## Reuse Inventory

- `runs_land_lane(command) → bool` — `lib/land_lane_calls.py:108`
- `step_runs_land_lane(words) → bool` — `:94`
- `program_runs_script(program) → bool` — `:44`
- `launched_command_starts(program) → list[int]` — `:66`
- `names_script(word) → bool` — `:21`
- `is_python_launcher(word) → bool` — `:25`
- `memory_cap_scope.program_words(words) → list` — `lib/memory_cap_scope.py:134`
- `shell_command.command_after_wrappers(words, peel_containers=True) → list` — `lib/shell_command.py:650`
- `shell_command.wrapper_chain(words) → list[str]` — `:660`
- `shell_command.step_words(command) → list[list]` — `:732`
- `shell_command.resolved_command_words(command) → list[list]` — `:722`
- `shell_command.nested_code_text(words) → str|None` — `:834`
- `shell_command.shell_code_argument(words) → str|None` — `:815`
- `shell_command.runs_through_launcher(words) → bool` — `:146`
- `shell_command.interpreter_family(word) → str|None` — `:191`
- `shell_command.skip_options(words, index, value_options, clusters_take_values=False) → int` — `:513`
- `shell_command.runs_shell(words) → bool` — `:809`
- `shell_command.names_code_runner(command) → bool` — `:804`
- `shell_command_words.command_word_index(raw_words, name) → int|None` — `lib/shell_command_words.py:42`
- `shell_command_words.script_call_arguments(command, script_name) → list[list]` — `:84`
- `shell_command_words.command_call_arguments(command, command_name) → list[list]` — `:73`
- `shell_command_words.word_names_command(word, name)`, `raw_word_names_command(raw_word, name)`, `unquoted_word(raw_word)` — `:26`, `:32`, `:20`
- `shell_statements.shell_code(command) → str` — `lib/shell_statements.py:125`
- `shell_statements.strip_heredocs(command)` — `:101`
- `shell_statements.runs_script_file(words)` — `:270`
- `shell_statements.launcher_as_interpreter(words)` — `:305`
- `shell_statements.INTERPRETER_LAUNCHER_SCRIPTS` — `:27`
- `shell_quoting.quoted_positions(command, unclosed_is_quoted=True)` — `lib/shell_quoting.py:27`
- `shell_quoting.strip_comments(command)` — `:188`
- `shell_quoting.unquoted_matches(pattern, text, extra_hidden=())` — `:209`
- `gate_refusal.decision_line/emit_decision/refusal_reason` — `lib/gate_refusal.py:31/41/24`
- `hook_input.run_gate(main)` — `lib/hook_input.py:367`
- Test helpers: `GateCaseBase.assert_denied/assert_allowed/run_command/repo_on` — `tests/scripts/test_git_discipline_gate.py:37-94`; `toolkit_paths.LAND_LANE_SCRIPT` — `tests/scripts/toolkit_paths.py:25`
