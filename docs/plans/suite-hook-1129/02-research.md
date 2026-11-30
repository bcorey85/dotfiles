---
date: 2026-11-29
git_commit: 8186e3ea9c8fb92a9b1f2f9142cb831531d19a4a
branch: fix/one-script-suite-deny
topic: Bash hook answers for test runs, change/path helpers, folder resolution, test layout and runner forms
tags: [hooks, inline_interpreter_hint, memory_cap_scope, check_scope, tests]
status: complete
---

# Research: Bash hook answers for test runs, change/path helpers, folder resolution, test layout and runner forms

## Findings

### 1. inline_interpreter_hint.py decision flow

Entry: `main()` at `claude/.claude/scripts/gates/inline_interpreter_hint.py:223-241`.

- Reads JSON from stdin, takes `payload["tool_input"]["command"]` (`:225-226`). Exits 0 silently when `CLAUDE_SKIP_HOOKS` is set or the command is not a `str` (`:227-228`).
- `is_blocked = blocked(command)` (`:229`). `blocked` (`:177-181`) is `runs_stdin_code(command)` or (`INTERPRETER.search` and `runs_inline_code` and not `grep(ALLOWED, command)`).
- `cap_available = memory_cap_scope.cap_available()` (`:230`).
- Answer order, an `if/elif` chain (`:231-238`):
  1. Inline deny: `is_blocked and not pilot_passes(payload, command)` -> `hook_input.emit_decision("deny", deny_text(payload))`. `pilot_passes` (`:188-203`) is True only when `permission_mode == "auto"`, the off switch `~/.claude/security-pilot-off` is absent, and a row was appended to `~/.claude/security-hook-shadow-log.jsonl`.
  2. Foreground full-suite deny: `runs_in_foreground(payload) and memory_cap_scope.foreground_full_suite(command)` -> deny with `memory_cap_scope.background_deny_text()`. `runs_in_foreground` (`:215-220`) is False when `payload["agent_id"]` is truthy, else `not tool_call_flags.runs_in_background(tool_input)`.
  3. Cap rewrite: `cap_available and not is_blocked and memory_cap_scope.is_rewritable_test_run(command)` -> `emit_capped_rewrite(payload["tool_input"])` (`:206-212`), which prints `hookSpecificOutput` with `hookEventName`, `permissionDecisionReason` and `updatedInput` (other tool_input keys kept, `command` replaced by `memory_cap_scope.capped_command`). No `permissionDecision` key.
  4. Cap deny: `cap_available and memory_cap_scope.uncapped_test_run(command)` -> deny with `memory_cap_scope.DENY_TEXT`.
- `except Exception: pass` then `sys.exit(0)` (`:239-241`): any error passes the call.
- The payload fields the hook reads: `tool_input.command`, `tool_input.run_in_background`, `agent_id`, `permission_mode`, `session_id`, `tool_use_id`, `transcript_path`. It never reads payload `cwd`.
- The deny is emitted by `gate_refusal.emit_decision(decision, reason)` (`claude/.claude/scripts/lib/gate_refusal.py:41`, re-exported at `lib/hook_input.py:15`); tests see the reason prefixed with `[inline-interpreter-hint] ` (`tests/scripts/test_memory_cap_scope.py:28,401`).
- The module docstring states the same order (`inline_interpreter_hint.py:20-21`).

### 2. foreground_full_suite, background_deny_text

`claude/.claude/scripts/lib/memory_cap_scope.py`:

- `foreground_full_suite(command)` (`:321-329`): False if `TEST_WORDS` (`test|jest|mocha|run\.sh`, `:46`) does not match the command; splits `shell_code(command)` with `shell_command.split_simple_commands` (False on `ValueError`); True when any step satisfies `step_is_full_suite`.
- `step_is_full_suite(words)` (`:299-318`):
  - strips assignments; False for empty words or any of `HELP_FLAGS` (`--help -h --version -V`, `:47`);
  - `final_words = program_words(words)` (wrappers and a `systemd-run` front peeled, `:148-155`);
  - True if `runs_test_script(final_words)` (a `tests/run.sh` word, directly or after `bash|sh|zsh`; regex `RUN_SCRIPT` `:44`, `:121-135`);
  - else requires `check_scope.step_runs_tests(final_words)`; then a `python*` program word is normalized to `python`; True when `is_full_unittest_run` (`python -m unittest` with no positional word, or first positional `discover`, `:290-296`) or `check_scope.direct_check_scope(final_words) == "whole"`.
- `check_scope.direct_check_scope` (`check_scope.py:256-291`): `"whole"` for `BUILD_PREFIXES` matches; for `python manage.py test` with no labels; for a `CHECK_RUN_PREFIXES` match whose `check_run_scope` (`:294-309`) has no scope words; `"targeted"` for a unittest module name, for `python <...>/parallel_tests.py` with a non-flag argument (`:287-289`; `"whole"` with no non-flag argument), or when `runner_names_part_of_suite`; else `"none"`.
- The cap does not matter: capped or not, a full suite is matched (docstring `:17-19`).
- `background_deny_text()` (`:94-100`) returns:
  `A full test suite in the foreground blocks the conversation until it ends. Rerun the test command with the Bash tool's run_in_background set to true{cap_clause}, then go on with other work or end the turn until the completion notice arrives. {EXIT_CODE_CLAUSE} A run of one or a few named test files may stay in the foreground.`
  - `cap_clause` is `, inside the cap (`{CAPPED_PREFIX} <test command>`)` only when `cap_available()`, else empty.
  - `EXIT_CODE_CLAUSE` (`:56-60`): send output to the log with `> /tmp/check.log 2>&1` (`CHECK_LOG`, `LOG_REDIRECT`, `:49-50`), no pipe and no later step, read the log in a later call; use a log name of your own when another session may be running checks.
- `DENY_TEXT` (`:61-67`) is the cap-deny text; it names `CAPPED_PREFIX`, `tests.slice`, and `EXAMPLE_COMMANDS` (`:54-55`: `... python3 -m unittest test_x > /tmp/check.log 2>&1` and `... bash tests/run.sh > /tmp/check.log 2>&1`), and says the full suite in a main session needs `run_in_background` true.
- The background text does not mention scoped/changed-file runs beyond "A run of one or a few named test files may stay in the foreground."

### 3. Return values of the four helpers

- `lib/uncommitted_change.py`:
  - `NO_CHANGE_LINE = "no uncommitted change"`, `NOT_READ_LINE = "not read: a git call failed"` (`:10-11`).
  - `RawChanges(changed: set, deleted: set, submodules: set)` NamedTuple (`:14-19`).
  - `parse_raw_changes(raw_text) -> RawChanges` (`:22-33`): rename/copy counted by new path; status `D` goes in `deleted`; mode `160000` in `submodules`.
  - `hunk_lines(repo) -> list[str]` (`:36-65`): runs `git diff ... --relative HEAD`, `git diff --raw -z --relative HEAD`, and `script_utils.untracked_paths`. Returns `[NOT_READ_LINE]` when any is None; else `path:first-last`/`path:N` run lines (via `diff_ranges.range_line`), `path (changed)`, `path (deleted)`, `path (untracked)`; `[NO_CHANGE_LINE]` when nothing. Paths relative to `repo`.
- `lib/change_added_ranges.py`:
  - `change_added_ranges(repo, base="", detect_renames=False, literal_pathspecs=False, text_only=False, relative=False, no_renames=False) -> dict | None` (`:20-46` of file; `{path: [(first, last)]}`). Untracked files map to `WHOLE_FILE = [(1, sys.maxsize)]` (`:12`); `None` when git fails; raises `ValueError` on a diff `diff_ranges` cannot parse. Base defaults to `HEAD`. Diff paths are repo-root-relative unless `relative=True`; untracked paths are relative to `repo`.
  - `UntrackedRead(kind, lines)` and `read_untracked(repo, name)` (`:47-62`); kinds `UNTRACKED_SYMLINK="symlink"`, `UNTRACKED_NOT_A_FILE="not a file"`, `UNTRACKED_BINARY="binary"`, `UNTRACKED_TEXT=""` (`:13-16`).
- `lib/source_paths.py`: pure-string predicates on paths, no git. `is_test_path(path)` (`:50`): any folder part in `test|tests|__tests__|spec|specs` or `is_test_name(name)`. `is_test_name(name)` (`:60`): `test_` prefix, `.test.`, `.spec.`, `_test.`, or `test.py`/`tests.py`. `is_runnable_test_file(path, counts_jest_tests_folder=False, discovers_django_tests=False)` (`:74`): `.test.`/`.spec.` names, or `.py` with `is_test_name`; `conftest.py`/`__init__.py` are test paths but not runnable. Others: `is_python_path` (`:43`), `is_doc_path` (`:130`), `is_counted_source` (`:116`), `is_uncounted_path` (`:108`), `counts_toward_size` (`:125`), `is_large_change` (`:137`), `is_index_file` (`:19`), `is_style_file` (`:24`), `is_package_path` (`:29`), `is_shared_path` (`:34`), `is_spec_name` (`:65`), `names_spec_file` (`:69`), `is_migration_metadata` (`:98`).
- `lib/git_raw_diff.py`: `SUBMODULE_MODE="160000"`, `RENAME_OR_COPY="RC"` (`:5-6`), `RawDiffError(ValueError)` (`:9`), `RawEntry(old_mode, new_mode, old_sha, new_sha, status, paths)` with `.path` = last path (`:13-26`), `raw_entries(raw)` (`:29`) for bytes or str of `git diff --raw -z`; raises `RawDiffError` on a bad entry. Imports nothing of the toolkit.

### 4. Resolving the repo and working folder

- `lib/shell_directory.py`:
  - `CD_WORD`, `DIRECTORY_MOVE_WORDS = ("cd","pushd","popd")` (`:6-7`).
  - `path_word(word)` (`:10`), `path_word_is_absolute(raw)` (`:21`).
  - `cd_folder(words)` (`:33`): folder a `cd`/`pushd` names, `~` for bare `cd`; None for `popd`, bare `pushd`, `cd -`, two-word zsh `cd`, stack index, or a word matching `UNREAD_FOLDER` (`[$`*?\[{]|^~[^/]`).
  - `ShellDirectory(current)` (`:48`): `saved()`, `restore()`, `move_to()`, `apply(words)`; `current` is None once the folder is unknown.
- `lib/shell_steps.py:151` `placed_commands(command, start_dir, peel_containers=True, skip_unread=False)` -> `PlacedCommand(step, simple_command, words, directory)` (`:138-142`) for each non-cd simple command, with `directory` = `start_dir` moved by earlier `cd/pushd/popd`; `( ... )` groups restore; `directory` None when unknown. Raises `ValueError` on an unreadable step unless `skip_unread`.
- `lib/shell_command.py:1008` `git_c_directory(words, directory)`: applies each `-C <dir>`; returns None for `--git-dir`, `--work-tree`, `--config-env`, other `-c`, empty/expanded `-C` values, unknown options. `-c alias.*`, `core.editor=`, `sequence.editor=`, `user.name=`, `user.email=` move nothing (`DIRECTORY_FREE_CONFIG`, `:1005`). `git_c_is_absolute(words)` follows (`:1033`).
- `lib/git_commit_calls.py`: `commit_read_steps(command, start_dir)` (`:254`) cuts stored heredoc bodies (`shell_statements.strip_stored_heredocs`) then calls `placed_commands`; `git_commit_dirs(command, start_dir, commit_call)` (`:262`) returns `CommitDirs(commit_dirs, unplaced, first_call_words)` or None when unreadable (caller uses `start_dir`).
- `gates/git_discipline_gate.py:421`: `payload_cwd = jq_str(jq_get(payload, "cwd")) or "."`, passed as `start_dir` to `git_calls`, `judged_push_folders`, `check_push_reviewed`, `check_directory_emptying` etc. (`:422-454`).
- `lib/check_scope.py:483-502`: `cwd_after_cd(words, cwd)` (only a two-word `cd X`) and `cwd_after_command(command, cwd)` (moves cwd by each bare `cd X`, returns cwd unchanged when the text cannot be split). `command_check_scope(command, cwd)` takes a cwd (`:608`).
- `inline_interpreter_hint.py` and `memory_cap_scope.py` today use no payload `cwd`, no `ShellDirectory`, no `git_c_directory`.
- `claude/.claude/scripts/CLAUDE.md` Owners: cd targets and folder -> `lib/shell_directory.py`; git placement -> `git_commit_calls` + `shell_command.git_c_directory`; "Never read the hook's cwd alone."

### 5. Test file naming and toolkit_paths.py

- Naming: `tests/scripts/test_<script>.py` where `<script>` is the snake_case module name regardless of folder. Examples present: `test_inline_interpreter_hint.py` (gates/), `test_memory_cap_scope.py`, `test_uncommitted_change.py`, `test_uncommitted_hunks.py`, `test_change_added_ranges.py`, `test_source_paths.py`, `test_git_raw_diff.py` (lib/ or review/). No `test_shell_directory.py` or `test_check_scope.py` exists in `tests/scripts/` (the rg listing for those names matched none).
- Rule: `docs/toolkit-script-rules.md:51` tests go in `~/dotfiles/tests/scripts/test_<script>.py`; `claude/.claude/scripts/CLAUDE.md` last line: paths from `tests/scripts/toolkit_paths.py`.
- `tests/scripts/toolkit_paths.py` holds:
  - Paths: `TREE_CLAUDE_DIR` (`:11`), `CLAUDE_DIR` (env `TOOLKIT_CLAUDE_DIR` override, `:12`), `REPO_ROOT` (`:13`), `OPENCODE_AGENTS_DIR`, `RIPGREP_CONFIG`, `ZSHENV_DIR` (`:15-17`), `SCRIPTS_DIR`, `CODE_DIR`, `REVIEW_DIR`, `TELEMETRY_DIR`, `LIB_DIR`, `TOOLS_DIR`, `GATES_DIR` (`:18-24`), `LAND_LANE_SCRIPT`, `FIX_DIFF_SCRIPT`, `CODE_SKILL_FILE`, `CODE_PHASE_END_FILE`, `CODE_FORK_AGENT_FILE` (`:25-30`).
  - Tuples: `WORK_HOOKS` (`:34`), `HOOK_INPUT_LIB_MODULES` (`:37`), `CODER_GATE_LIB_MODULES` (`:39-49`, includes `memory_cap_scope.py`, `shell_directory.py`, `source_paths.py`, `git_raw_diff.py`, `check_scope.py`).
  - `first_python_that_starts(names)` (`:52`), `PRE_314_PYTHON` (`:71`), `REAL_PLANS_ENABLED`, `REAL_PLANS_SKIP_REASON` (`:74-75`), `script_in(scripts_root, name)` (`:78`).
  - Ledger guard: `LEDGER_GUARD_VARIABLE`, `LEDGER_GUARD_EXIT`, `LEDGER_GUARD_SOURCE` (`:87-93`), `guard_real_ledger()` (`:96`), `absolutize_import_paths()` (`:116`); both run at import (`:127-128`).

### 6. Runner commands and how they are recognized

- `tests/run.sh` (`tests/run.sh:1-75`): no arguments read. Runs `tests/lint.sh`, `tests/duplicate_code.py`, `tests/review_gate_unchanged.py snapshot`, `tests/changed_scope.py scope`, then `python3 tests/parallel_tests.py [kept files]`, then compare and a suite receipt. `REAL_PLANS=1 bash tests/run.sh` also parses real plans (`:6`). On a markdown-only change it runs only the test files that read skills/agents (`:42-49`). Last line names `FAILED: <steps>` and exits 1.
- `tests/parallel_tests.py` (docstring `:1-14`; `main(file_names=())` `:238`; argv dispatch `:298-300`): no args = whole suite, one process per `tests/scripts/test_*.py` file; `parallel_tests.py test_a.py test_b.py` = only the named files, an unknown name exits non-zero; `--worker FILE I N` internal (5 argv words). `SHARDS = {"test_review_loop_script.py": 4}` (`:41`). `SUITE_SUMMARY_FILE` env writes a JSON summary.
- `tests/lint.sh` (header `:1-10`): no args = whole lint (ruff rules over `claude/.claude/scripts`, `claude/.claude/skills`, `scripts/.local/lib`, `tests/scripts`, `tests/duplicate_code.py`, C901 report, C901 gate on `gatedFiles`); `lint.sh <file.py>...` = ruff on those files (relative args resolved against the caller's folder, non-`.py` skipped except `review/verify-log` and `review/verify-prep`), C901 on those among the gated files. Exit 0/1/2 (2 = ruff missing).
- Recognition in `lib/check_scope.py`:
  - `TEST_RUNNER_WORDS = ("pytest","vitest","jest","mocha")` (`:153`); `TEST_RUNNER_SCRIPT = "parallel_tests.py"` (`:155`).
  - `step_runs_tests(words)` (`:687-694`): True for a runner word anywhere, `-m unittest`, a script-runner test word, or `step_runs_test_runner_script`.
  - `runner_script_arguments(words)` (`:740-749`): words after `parallel_tests.py` when a python program (`PYTHON_PROGRAM`, `:35`) runs it (basename match, so any path). `step_runs_test_runner_script` (`:752`).
  - `program_runs_tests(words)` (`:697`) includes `step_runs_test_runner_script`; `path_program_runs_tests` (`:718`).
  - Scope: `parallel_tests.py` with any non-flag word = `"targeted"`, none = `"whole"` (`:287-289`).
  - `tests/run.sh` is not in `check_scope.py` by name; it is recognized only in `memory_cap_scope` (`RUN_SCRIPT = (^|/)tests/run.sh$`, `:44`; `runs_test_script` `:121`; `RUN_SCRIPT_NAME`, `:43`). `step_is_full_suite` treats any `runs_test_script` as full (`:308-309`) with no argument check, so `bash tests/run.sh <anything>` is full.
  - `lint.sh` is not recognized by `memory_cap_scope`/`check_scope` as a test run (not in `TEST_RUNNER_WORDS`; `TEST_WORDS` regex has no `lint`). `ruff` is in `CHECK_PROGRAMS` (`check_scope.py:183`), and `LEAVES_OUT_FLAGS["ruff"]` exists (`:45`).
  - `memory_cap_scope.is_rewritable_test_run` accepts `tests/run.sh` and `tests/parallel_tests.py` paths only as `tests/<name>` or `./tests/<name>` (`:165-167`, `:242-258`).
  - Cap detection of wrapped forms: `step_is_uncapped_test_run` (`:136-145`); a `systemd-run` wrapper naming `tests.slice` or `tests` counts as capped (`SHARED_SLICE_NAMES`, `:69`).
  - Hook tests `FULL_SUITES` / `TARGETED_RUNS` (`tests/scripts/test_memory_cap_scope.py:422-439`) include `python3 tests/parallel_tests.py test_a.py` as targeted and `bash tests/run.sh` forms as full.

### 7. Existing test patterns

- `tests/scripts/test_inline_interpreter_hint.py`:
  - Drives the hook with a subprocess: `reason_for(command, **tool_input_fields)` builds `{"tool_input": {"command": ..., **fields}}`, runs `[sys.executable, HOOK]` with stdin, returns `hookSpecificOutput.permissionDecisionReason` or "" when stdout empty (`:168-175`).
  - Data tables `DENIED_COMMANDS`, `ALLOWED_COMMANDS` (`:19`, `:112`) iterated with `subTest`.
  - Full-suite test: `test_a_full_suite_run_is_denied_in_the_foreground_and_allowed_in_the_background` (`:187-193`) using `run_in_background` False/True/"true".
  - Payload with `transcript_path`, `session_id`, env `CLAUDE_CODE_TMPDIR` in `scratchpad_reason` (`:201-217`); asserts `startswith(TAG + ...)`, `assertIn` (`:219-242`).
  - Uses no git repo.
- `tests/scripts/test_memory_cap_scope.py`:
  - `run_hook(command, env)` (`:96`), `run_hook_payload(payload)` (`:448`), `hook_input(command, background=None, **extra)` (`:441`), `run_hook_with_scope(payload, env)` (`:244`, runs the hook under `python3 -c RUN_WITH_SCOPE` so `cap_available` is forced True; `RUN_WITH_SCOPE` defined `:146`).
  - Deny text asserted with `json.loads(result.stdout)["hookSpecificOutput"]`, `permissionDecision == "deny"`, `permissionDecisionReason == TAG + memory_cap_scope.background_deny_text()` under `unittest.mock.patch.object(memory_cap_scope, "cap_available", return_value=True)` (`:395-401`); substring asserts `run_in_background`, `completion notice` (`:561-564`).
  - Allowed result asserted as `(returncode, stdout) == (0, "")` (`:569,576,581`); subagent via `agent_id="coder-1"` (`:579-581`); malformed payload fail-open table (`:587-596`).
  - Deny-text examples checked by `example_commands_in` (backtick regex `BACKTICKED`, `:482-490`) and executed with a stub `systemd-run` (`write_stub` from `stubs`, `STUB_SYSTEMD_RUN` `:480`) in `DenyTextExamplesTest` (`:492-533`).
  - Host without a scope: `env -i PATH=/nonexistent` (`:465-472`).
  - No git repo is built in this file.
- Dirty-tree git repo builders exist elsewhere:
  - `tests/scripts/test_uncommitted_change.py:19-34`: `setUp` uses `tempfile.TemporaryDirectory`, `git init -q`, writes `a.txt`/`gone.txt`, `git add .`, `git commit`; `GIT_ENV` sets author/committer name/email (`:19-20`); helper `self.git(*args)` via `subprocess.run(["git", *args], cwd=repo, env=GIT_ENV, ...)`; asserts on `hunk_lines` lists. Loads the module through `importlib.util.spec_from_file_location` with env `UNCOMMITTED_CHANGE_MODULE` default `toolkit_paths.LIB_DIR/uncommitted_change.py` (`:13-17`).
  - `tests/scripts/merge_fixtures.py`: `git(repo, *args)` (`:6`), `write_and_commit(repo, name, content, message)` (`:11`), `start_conflicted_merge`, `start_clean_resolved_merge`, `start_octopus_merge`.
  - Other files holding repo builders: `tests/scripts/receipt_repo.py`, `test_branch_base.py`, `test_worktree_snapshot.py`, `test_adr_flow.py` (matched by the `git init` search).

### 8. Scoped-run rule wording

- `CLAUDE.md:77`: "Quality check: `bash tests/run.sh` (the full suite). When a change touches one script, run that script's test file and `bash tests/lint.sh` on the changed files, and stop there. Run the full suite (`bash tests/run.sh`) only when the user asks, or when a change edits existing behavior in a shared module under `claude/.claude/scripts/lib/` or spans several scripts."
- `docs/toolkit-script-rules.md:13`: "`bash tests/lint.sh <changed .py files>` must pass before hand-over (it applies the repo `ruff.toml` and the complexity gate)..."
- `docs/toolkit-script-rules.md:53`: "Run a changed test file through `python3 tests/parallel_tests.py <test file name>`, never through `python3 -m unittest` alone: the runner caps the workers and keeps each run inside a 600 s tool call."
- `docs/toolkit-script-rules.md:56`: "Before you say that the change is done, run the tests the Quality check line of `~/dotfiles/CLAUDE.md` names for it: one script's change runs its own test file, not the full suite."
- `CLAUDE.md:78`: "Before you rerun the suite to merge a lane branch, run `python3 claude/.claude/scripts/tools/suite_receipt.py check . <branch>` ..."
- `claude/.claude/CLAUDE.md` Quality Checks: "Before you hand the user an install command, run the full suite and lint yourself on the files it installs" (separate rule, full suite).
- The scoped command forms stated: `python3 tests/parallel_tests.py <test file name>` and `bash tests/lint.sh <changed .py files>`; test file named `test_<script>.py`.

## Dormant scaffolding

- `memory_cap_scope.is_own_tests_path`, `RUN_SCRIPT_NAME`, `CHECK_LOG`, `LOG_REDIRECT` are used within the module and by tests; `memory_cap_scope.CAPPED_UNIT_PREFIX`/`capped_shell_argv`/`shell_popen_args` are used by `shell_popen_args` callers (not traced beyond this file).
- `check_scope.cwd_after_cd` only matches a two-word `cd X` (`check_scope.py:483-487`); it does not use `shell_directory.cd_folder`.
- `git_raw_diff.RENAME_OR_COPY` used inside the module only.
- No enum/field written-but-unread found on the questioned surfaces beyond the above.

## Code References

- `claude/.claude/scripts/gates/inline_interpreter_hint.py:223-241` — `main`, answer order.
- `claude/.claude/scripts/gates/inline_interpreter_hint.py:215-220` — `runs_in_foreground`.
- `claude/.claude/scripts/gates/inline_interpreter_hint.py:206-212` — `emit_capped_rewrite`.
- `claude/.claude/scripts/lib/memory_cap_scope.py:94-100` — `background_deny_text`.
- `claude/.claude/scripts/lib/memory_cap_scope.py:61-67` — `DENY_TEXT`.
- `claude/.claude/scripts/lib/memory_cap_scope.py:299-329` — `step_is_full_suite`, `foreground_full_suite`.
- `claude/.claude/scripts/lib/memory_cap_scope.py:170-179` — `uncapped_test_run`.
- `claude/.claude/scripts/lib/memory_cap_scope.py:210-264` — `is_rewritable_test_run`.
- `claude/.claude/scripts/lib/check_scope.py:256-291` — `direct_check_scope`.
- `claude/.claude/scripts/lib/check_scope.py:687-760` — `step_runs_tests`, `program_runs_tests`, runner script readers.
- `claude/.claude/scripts/lib/check_scope.py:483-502` — `cwd_after_cd`, `cwd_after_command`.
- `claude/.claude/scripts/lib/uncommitted_change.py:36-65` — `hunk_lines`.
- `claude/.claude/scripts/lib/change_added_ranges.py:20-62` — `change_added_ranges`, `read_untracked`.
- `claude/.claude/scripts/lib/source_paths.py:50-96` — `is_test_path`, `is_test_name`, `is_runnable_test_file`.
- `claude/.claude/scripts/lib/git_raw_diff.py:29-53` — `raw_entries`.
- `claude/.claude/scripts/lib/shell_directory.py:33-85` — `cd_folder`, `ShellDirectory`.
- `claude/.claude/scripts/lib/shell_steps.py:138-165` — `PlacedCommand`, `placed_commands`.
- `claude/.claude/scripts/lib/shell_command.py:1008-1030` — `git_c_directory`.
- `claude/.claude/scripts/lib/git_commit_calls.py:254-300` — `commit_read_steps`, `git_commit_dirs`.
- `claude/.claude/scripts/gates/git_discipline_gate.py:421-454` — payload cwd use.
- `tests/scripts/test_inline_interpreter_hint.py:168-193` — hook driver, full-suite test.
- `tests/scripts/test_memory_cap_scope.py:421-452,554-596` — full-suite tables, foreground tests.
- `tests/scripts/test_uncommitted_change.py:19-34` — temp git repo setUp.
- `tests/scripts/toolkit_paths.py:11-128` — paths and guards.
- `tests/run.sh`, `tests/parallel_tests.py:1-14,238,298-300`, `tests/lint.sh:1-10,100-132` — runners.
- `CLAUDE.md:77`, `docs/toolkit-script-rules.md:13,51,53,56` — scoped-run wording.

## Patterns Found

- Gate answers are an ordered `if/elif` chain in `main`, wrapped in a catch-all `except Exception: pass` (fail-open).
- Command text is read through `shell_statements.shell_code` then `shell_command.split_simple_commands`, with `ValueError` -> False.
- A command's folder comes from `start_dir` (payload cwd or ".") moved by `placed_commands`/`ShellDirectory` and `git_c_directory`; None means unknown.
- Hook tests spawn the hook as a subprocess with a JSON payload and read `hookSpecificOutput`; the `[inline-interpreter-hint] ` tag prefixes reasons.
- Table-driven tests (`name -> command` dicts) with `subTest`.
- Git fixtures use `tempfile.TemporaryDirectory`, `git init -q`, env-supplied author identity.
- Test files load lib modules via `sys.path.insert(0, toolkit_paths.LIB_DIR)`.

## Reuse Inventory

- `hook_input.emit_decision(decision, reason)` — `lib/gate_refusal.py:41` (re-exported `lib/hook_input.py:15`) — print a deny.
- `hook_input.existing_session_scratchpad(transcript_path, session_id)` — `lib/hook_input.py:313`.
- `tool_call_flags.runs_in_background(tool_input)` — used `inline_interpreter_hint.py:220`.
- `memory_cap_scope.foreground_full_suite(command) -> bool` — `lib/memory_cap_scope.py:321`.
- `memory_cap_scope.background_deny_text() -> str` — `:94`.
- `memory_cap_scope.uncapped_test_run(command) -> bool` — `:170`.
- `memory_cap_scope.is_rewritable_test_run(command) -> bool` — `:210`.
- `memory_cap_scope.capped_command(command) -> str` — `:182`.
- `memory_cap_scope.cap_available() -> bool` — `:86`.
- `memory_cap_scope.step_is_full_suite(words) -> bool` — `:299`.
- `memory_cap_scope.program_words(words) -> list` — `:148`.
- `memory_cap_scope.runs_test_script(words) -> bool` — `:121`.
- `memory_cap_scope.is_full_unittest_run(words) -> bool` — `:290`.
- `memory_cap_scope.is_own_tests_path(word, name) -> bool` — `:165`.
- `check_scope.direct_check_scope(words, cwd=None) -> str` — `lib/check_scope.py:256`.
- `check_scope.command_check_scope(command, cwd) -> str` — `:608`.
- `check_scope.runs_tests(command) -> bool` — `:657`.
- `check_scope.step_runs_tests(words)`, `program_runs_tests(words)`, `path_program_runs_tests(words)`, `step_runs_test_runner_script(words)`, `runner_script_arguments(words)` — `:687,697,718,752,740`.
- `check_scope.runs_whole_check(command, cwd) -> bool` — `:638`.
- `check_scope.cwd_after_command(command, cwd)` — `:490`.
- `check_scope.names_test_runner(command)`, `is_check(command)`, `names_test_filter(command)`, `runner_family(command)` — `:811,896,853,839`.
- `shell_statements.shell_code(command) -> str` — `lib/shell_statements.py` (heredoc bodies and comments cut).
- `shell_command.split_simple_commands(command) -> list[list[str]]` — `lib/shell_command.py:275`; `parse_piped_commands` `:291`; `split_command_steps` `:868`; `without_assignments(words)` `:624`; `command_after_wrappers(words, peel_containers=True)` `:650`; `git_c_directory(words, directory)` `:1008`.
- `shell_steps.placed_commands(command, start_dir, peel_containers=True, skip_unread=False) -> list[PlacedCommand]` — `lib/shell_steps.py:151`.
- `shell_directory.cd_folder(words)`, `ShellDirectory(current)`, `path_word(word)` — `lib/shell_directory.py:33,48,10`.
- `git_commit_calls.commit_read_steps(command, start_dir)`, `git_commit_dirs(command, start_dir, commit_call)` — `lib/git_commit_calls.py:254,262`.
- `uncommitted_change.hunk_lines(repo) -> list[str]`, `parse_raw_changes(raw_text) -> RawChanges` — `lib/uncommitted_change.py:36,22`.
- `change_added_ranges.change_added_ranges(repo, base="", ...) -> dict | None`, `read_untracked(repo, name) -> UntrackedRead` — `lib/change_added_ranges.py:20,52`.
- `source_paths.is_test_path(path)`, `is_test_name(name)`, `is_runnable_test_file(path, ...)` — `lib/source_paths.py:50,60,74`.
- `git_raw_diff.raw_entries(raw) -> list[RawEntry]` — `lib/git_raw_diff.py:29`.
- `script_utils.git_output(cwd, *args, timeout=None) -> str | None` (`lib/script_utils.py:357`), `untracked_paths(directory)` (`:634`), `read_text_lines(path)` (`:659`).
- `diff_ranges.added_ranges`, `changed_ranges`, `range_line(path, first, last)`, `in_ranges`, `ranges_touch`, `ranges_cover` — `lib/diff_ranges.py:60,66,53,104,109,114`.
- Test helpers: `toolkit_paths` (`tests/scripts/toolkit_paths.py`), `merge_fixtures.git/write_and_commit` (`tests/scripts/merge_fixtures.py:6,11`), `stubs.write_stub`, `systemd_scope.systemd_scope_works` (imported at `tests/scripts/test_memory_cap_scope.py:20-21`), `receipt_repo.py` (`tests/scripts/receipt_repo.py`), `test_memory_cap_scope.run_hook_payload/hook_input/run_hook_with_scope` (`:448,441,244`).
