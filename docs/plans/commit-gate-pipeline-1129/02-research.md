---
date: 2026-11-29
git_commit: fa9e6da0e
branch: fix/piped-check-commit
topic: Shell parsing, commit detection and the git-discipline gate (statements, pipeline stages, ordering, deny text, tests)
tags: [shell_command, shell_steps, git_commit_calls, git_discipline_gate, check_scope, hook-gates, tests]
status: complete
---

# Research: Shell parsing, commit detection and the git-discipline gate

All paths below are under `/home/brandon/dotfiles-piped-check-commit`. `S` = `claude/.claude/scripts`.

## Findings

### 1. How `lib/shell_command.py` splits statements and pipeline stages

Two splitters with different outputs.

**Step splitter, text level: `split_command_steps(command)`** (`S/lib/shell_command.py:868`). Returns a list of `(operator, step_text)` pairs. The operator is the one that comes before the step; the first step has `""`. It uses the `OPERATOR` regex (`S/lib/shell_command.py:16`): `\|\||&&|(?<!>)(?<!>&)\|(?!&)|(?<![<>&|])&(?![&>])|;|\n`.
- Operators it can emit: `||`, `&&`, `|`, lone `&`, `;`. A newline is emitted as `";"` (`S/lib/shell_command.py:886`).
- `|&` is not matched by `OPERATOR`: the `\|(?!&)` lookahead excludes a `|` followed by `&`, and `&` is excluded after `|` by `(?<![<>&|])`. A `|&` therefore stays inside its step's text.
- `continues_list` (`S/lib/shell_command.py:860`): a newline does not split when the step text (comments stripped) ends in `|&`, or is blank after `&&`, `||` or `|` (`LINE_CONTINUING_OPERATORS = ("&&", "||", "|")`, `S/lib/shell_command.py:18`).
- Operators inside quotes or after a backslash stay in their step (`quoted_positions`, imported from `shell_quoting`).
- Helpers over it: `and_steps(command)` (`S/lib/shell_command.py:891`) returns stripped steps when every operator is `""` or `&&`, else None; `and_steps_or_whole(command)` (`:899`) returns that or `[command.strip()]`.

**Simple-command parser, token level: `parse_piped_commands(command)`** (`S/lib/shell_command.py:291`). Returns a list of `(words, redirections, piped)` triples via `_read_commands(command, posix=True)` (`:307`), which runs `shlex.shlex` with `punctuation_chars="();<>|&\n"` and feeds `_PipedCommandReader` (`:332`).
- `piped` is True when the command reads from a pipe, i.e. a `|` or `|&` came right before it (`_end_command`, `S/lib/shell_command.py:372-380`: `separator.replace("\n","").replace("(","") in ("|","|&")` sets `next_piped`). `&&`, `||`, `;`, newline, `&` reset it. This is the only place `|&` is distinguished; the operator itself is not returned.
- Operators, `(`, `)` and an unquoted newline end a simple command; empty commands are dropped.
- Raises `ValueError` for: operator character hidden in quotes/after backslash (`HIDDEN_OPERATOR`, `:22`), a number-space-redirect (`SPACED_REDIRECT_NUMBER`, `:24`), unsorted operator characters (`:354`), unclosed quote (from shlex).
- Wrappers of it: `parse_simple_commands(command)` → `[(words, redirections)]` (`:281`); `split_simple_commands(command)` → `[words]` with redirect-only commands dropped (`:275`); `parse_raw_simple_commands(command)` → raw (quoted) words, `posix=False` (`:298`).

**Other step/word readers in the same file:** `step_words(command)` (`:732`), `segment_words(segment)` (`:742`), `closed_segment_words` (`:756`), `words_without_redirections` (`:765`), `raw_words_without_redirections` (`:779`), `resolved_command_words(command)` (`:722`), `peeled_commands` (`:716`), `command_after_wrappers(words, peel_containers=True)` (`:650`), `wrapper_chain` (`:660`).

**Nested shell code:** `shell_code_argument(words)` (`S/lib/shell_command.py:815`) returns the `-c` text of a shell interpreter after wrappers. It skips options: a short cluster whose last letter is `o` or `O` (`-o`, `+o`, `-euo`) takes the next word as its value (`:826-828`); `SHELL_VALUE_OPTIONS = {"--rcfile","--init-file","--init"}` (`:80`). `nested_code_text(words)` (`:834`) adds `eval` and `ssh`. `names_code_runner(command)` (`:804`) tests `CODE_RUNNERS` (`:72`).

**Text normalisation before splitting:** `shell_statements.shell_code(command)` (named owner in `S/CLAUDE.md`) cuts heredoc bodies and comments and joins split lines; `shell_statements.strip_stored_heredocs` is used by the commit readers (`S/lib/git_commit_calls.py:258`).

### 2. `shell_steps.py` and `shell_command_words.py`

**`lib/shell_steps.py`** works on the `(operator, step)` list from `split_command_steps`, indexed by position.
- `step_may_be_skipped(steps, index)` (`S/lib/shell_steps.py:81`): walks back from `index` to 1; a `;` or `&` returns False, a `||` returns True.
- `runs_only_after_success(steps, earlier, later)` (`:92`): False when `later <= earlier` or `step_may_be_skipped(steps, earlier)`. Reads only `steps[position][0]` (operator) and, for group depth, `steps[position][1]` through `group_depth_change`. The step right after `earlier` must have operator `&&`; after that `&&` and `|` keep the chain (docstring: "a pipe binds tighter than `&&`"); `;`, newline, `||`, `&` end it at depth 0. Depth is tracked via `( )` and `{ }` (`group_depth_change`, `:72`). Documented limit: a group closed and another opened in one step is not tracked.
- `step_runs_in_background(steps, index)` (`:110`): True when the following `&&`/`||`/`|` list is ended by a lone `&`.
- `step_surely_ran(steps, index, succeeded)` (`:120`): reads operators before `index`; after success only `||` skips, after failure `&&` and `||` skip unless the previous step matches `SETUP_STEP` (`:13`: `cd`, `source`, `.`, `export`, bare assignments). A background step never counts.
- `placed_commands(command, start_dir, peel_containers=True, skip_unread=False)` (`:151`) yields `PlacedCommand(step, simple_command, words, directory)` (`:138`) for each simple command that is not `cd`/`pushd`/`popd`; it iterates `split_command_steps` and `split_simple_commands` per step, tracking the folder with `ShellDirectory`. `has_wordless_command(command)` (`:145`).
- `placed_commands` does not carry the step's operator or index in `PlacedCommand`.

**`lib/shell_command_words.py`** (name of a command word):
- `command_word_index(raw_words, name)` (`S/lib/shell_command_words.py:45`): index of the command word after leading `(` and wrappers (`command_after_wrappers(..., peel_containers=False)`) if it reads as `name`, else None.
- `raw_word_names_command(raw_word, name)` (`:36`), `word_names_command(word, name)` (`:31`, basename compare), `unquoted_word` (`:25`).
- `command_call_arguments(command, command_name)` (`:67`), `script_call_arguments(command, script_name)` (`:76`), `variable_assignments(command)` (`:92`), `placed_raw_words` (`:166`), `joined_raw_words` (`:138`).

### 3. How a call is decided to make a commit; callers

**`git_commit_calls.git_call_commits(words)`** (`S/lib/git_commit_calls.py:163`): reads `git_options(words)` to find the subcommand index; `rebase` commits only with `--continue`/`--skip`; subcommands in `COMMITTING_SUBCOMMANDS = ("commit","merge","cherry-pick","revert","am")` (`:25`) commit unless a sole `--abort`/`--quit` (`SEQUENCE_ENDING_FLAGS`, `:28`) or a flag from `NO_COMMIT_FLAGS` (`:31`); `merge` uses `merge_stays_uncommitted` (`:140`, last-wins of `COMMIT_FLAGS`/`SQUASH_FLAGS`/`FF_FLAGS`); `commit` always True. Aliases are not read here (docstring `:164-168`).
- `runs_commit_call(words)` (`:191`): peels wrappers, then `git_call_commits` at each `git_call_starts` index (`:218`; 0 if words[0] is git, else every git word of a launcher command via `runs_through_launcher`).
- `COMMITTING_CALL` (`:127`): text-pattern version for text shlex cannot split.
- `git_commit_dirs(command, start_dir, commit_call)` (`:262`): returns `CommitDirs(commit_dirs, unplaced, first_call_words)` (`:204`), or None when `commit_read_steps` raises `ValueError` (`:278-281`, the caller falls back to `start_dir`). It reads `commit_read_steps(command, start_dir)` (`:254`: `strip_stored_heredocs` then `placed_commands`), then for each placed command `committing_calls` (`:231`) → `place_commit_call` (`:240`) which uses `git_c_directory`. `commit_call(words, directory)` is supplied by the caller; it may return `UNPLACED_COMMIT` (`:201`, a `!` shell alias). Unplaced when `current_dir is None`, `wrapper_moves_directory`, or `git_c_directory` is None.
- Pipeline handling in this module: none specific; `placed_commands` yields every simple command regardless of operator, so a commit in any stage or after any operator counts.

**`git_alias_commits.git_words_make_commit(words, directory, depth, shell_text_commits, git_timeout)`** (`S/lib/git_alias_commits.py:43`): True if `git_call_commits(words)`; else reads `alias.<subcommand>` via `config_value` (`git_commit_calls.py:150`: `-c alias.` options first, then `script_utils.configured_value`). Subcommands in `PLAIN_GIT_SUBCOMMANDS` (`:12`) or `COMMITTING_SUBCOMMANDS`, or depth >= `ALIAS_DEPTH_LIMIT = 4` (`:10`), are never aliases. `alias_commit_text` (`:22`): `!` alias → `UNPLACED_COMMIT` if `shell_text_commits(expansion[1:])`; an alias text that fails `split_simple_commands` returns True (comment: fail closed, `:36`).

**Callers (production):**
- `gates/git_discipline_gate.py:576` `git_commit_calls.git_commit_dirs(command, payload_cwd, commit_call)` inside `check_shared_clone_commit`.
- `gates/git_discipline_gate.py:535` `git_commit_calls.commit_read_steps` inside `is_sole_git_command`.
- `lib/git_calls.py:413,436` mention `git_commit_dirs` in comments/docstrings only (it documents which text `git_commit_dirs` does not read).
- `git_alias_commits.git_words_make_commit` has no production caller found by `rg` under `claude/` (only `tests/scripts/test_git_alias_commits.py:17,26,96,99`). The gate's `commit_call` (`is_bare_shared_commit`, `gates/git_discipline_gate.py:497`) calls `git_calls.git_call` and `commit_pathspec`, not the alias module.
- `git_call_commits`/`runs_commit_call` outside their module and `git_alias_commits`: only `tests/scripts/test_shell_command.py:20-22,77,430-439`.
- Linting: both modules are listed as complexity-gated review-flow files in `tests/lint.sh:26-27`.

### 4. The git-discipline gate

- File: `S/gates/git_discipline_gate.py` (812 lines), PreToolUse hook on Bash. Docstring (`:1-56`) lists 12 rules.
- **Registration:** `claude/.claude/settings.json:337` `"PreToolUse"` group with `"matcher": "Bash"` (`:338`); the entry at `:353-355` is `sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/git_discipline_gate.py` with no `if` filter (the neighbouring `rg_path_gate.py` entry has `"if": "Bash(*rg*)"`, `:350`). It sits after `bash-safety-gate.sh`, `inline_interpreter_hint.py`, `rg_path_gate.py`, and before `quality_check_cap.py` (`:357`). Also registered in `pi/.pi/agent/settings.json:37` and bridged for omp in `omp/.omp/agent/hooks/pre/claude-security-bridge.ts:9,53`.
- **Reading the event:** `main()` (`:794`) reads stdin bytes, decodes utf-8 with `replace`, calls `run(raw)`. `run` (`:410`) → `payload_of(raw)` (`:361`, `json.loads`, empty → `{}`), `command_of(payload)` (`:368`, `jq_str(jq_get(payload,"tool_input","command"))`). Empty command returns (allow). It reads `cwd` (`:421`), `agent_type` (`:390`), `transcript_path` (`:435`). `calls = git_calls(command, payload_cwd)` (`:422`).
- **Check order in `run`:** `check_coder_index` (rule 6) → stash (rule 1) → `check_autostash` → amend (rule 2) → attribution regex (rule 3, `COMMIT_OR_PR` + `ATTRIBUTION`, `:109-110`) → per call `check_destructive` (rule 7) and `check_branch` (rules 4, 5) → `check_shared_clone_commit` (rule 11) → `check_land_lane` (12) → `judged_push_folders`/`check_push_reviewed`/`check_push_asks` (8) → `check_directory_emptying` (9) → `check_docker_run_names` (10). First raised `DenyError` wins.
- **Deny output:** a check raises `DenyError(text)` (`:151`); `main` catches it and calls `hook_input.emit_decision("deny", str(denied))` (`:801`), which prints one JSON line `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":...}}` (`S/lib/gate_refusal.py:31-45`; a reason not opening with `[name]` gets `[hook_name()]` prefixed, `:24-28`). Allow = no output, exit 0. Pass-with-note: `hook_input.emit_added_context("PreToolUse", ...)` (`S/lib/hook_input.py:49`, used `:457`).
- `CLAUDE_SKIP_HOOKS` env set → return 0 (`:795`).

### 5. Detection of `set -o pipefail` / `shopt`

- No gate or library under `S/lib`, `S/gates`, `S/review`, `S/code` or `claude/.claude/skills` reads `pipefail` or `shopt` state from a command (`rg pipefail|shopt` over those folders returns only `set -euo pipefail` headers of the scripts themselves, and `shopt -s nocasematch` inside `write-edit-safety-gate.sh:83`, `agent-model-guard.sh:68`, `block-credential-read.sh:83`).
- `shell_command.shell_code_argument` skips `-o <name>`/`-euo <name>` option pairs only to reach the `-c` text (`S/lib/shell_command.py:826-829`); tests `tests/scripts/test_shell_command.py:1024-1025` (`"bash -euo pipefail -c CODE"`, `"bash -o pipefail -c CODE"`) assert only that the code text is found. The option's value is discarded.
- `S/code/plan_verification.py:97` comment mentions `bash -euo pipefail -c` as a shell code runner; `tests/scripts/test_plan_verification.py:89-90` use `bash -o pipefail scripts/check.sh` as a case that is a runner invocation.
- `shell_steps.SETUP_STEP` (`:13`) lists `cd`, `source`, `.`, `export`, assignments as setup; `set` is not in it.
- No exit-status state of a pipeline (`PIPESTATUS`) is read anywhere under those folders.

### 6. How gates word deny text naming an approved form

No shared helper builds these. Each gate holds its own strings.
- `gate_refusal.refusal_reason` / `decision_line` / `emit_decision` (`S/lib/gate_refusal.py:24,31,41`) only add the `[gate-name]` tag.
- git_discipline_gate: module constants `AMEND_DENIED` (`:129`), `CODER_INDEX_DENIED` (`:136`, ends "run `git restore <paths>` or `git checkout -- <paths>`"), `PUSH_UNREVIEWED_DENIED` / `_WITH_BASE` (`:140-143`, `run /review base={base}`), `UNPLACED_PUSH_NOTE` (`:144`, names "`git -C <literal path> push <remote> <refspec>`"), `MERGE_WITH_WORK_UNCOMMITTED` (`:115`); inline f-strings: autostash deny names ``python3 ~/.claude/scripts/tools/pull_keep_index.py <repo> && git -C <repo> push -u origin HEAD`` (`:402-407`), shared-clone commit deny names `git commit -m <msg> -- <paths>` (`:584-586`), docker deny "Run it as: {forms[0]}" (`:593-596`, form from `docker_run_names.unnamed_docker_runs`), rm deny names `rm -r <folder>` for the user (`:605-608`), land_lane deny hands the user a `!` line (`:465-466`).
- `rg_path_gate.py:50` `REASON = REASON_NO_FIX + " Run this instead: {fixed}"` (the gate builds the fixed command).
- `quality_check_cap.py` docstring (`:33-35`): the deny "names that form without rebuilding the command" for an output-cut check.
- The two other occurrences of "instead"/"Run it as" under scripts are unrelated (`telemetry_enabled.sh:10`, `human_turn_lookup.py:53`).
- Tests assert whole deny strings, e.g. `tests/scripts/test_git_discipline_gate.py:127-128`.

### 7. Check commands followed by chained steps; pipelines ending in `tail`/`head`

`lib/check_scope.py` (928 lines):
- `is_check(command)` (`:896`): `any(not step_installs_or_looks_up(words) and (words_run_a_check(words) or step_runs_tests(words)) for words in step_words(command))`. `step_words` (`shell_command.py:732`) yields every simple command's words across all operators, so a check anywhere counts, and `tail`/`head` stages are just other words lists. `NON_TEST_PROGRAMS` (`check_scope.py:171-172`) includes `head`, `tail`, `sed`, `less`, `more`, `awk`, `cut`, `sort`, `uniq`, `wc`, `jq` (programs whose arguments naming a test folder do not make them test runs).
- `runs_tests(command)` (`:657`): `split_simple_commands(command)` over the whole command; any `step_runs_tests(without_assignments(words))`; returns False when `ValueError`.
- `command_check_scope(command, cwd)` (`:608`) = `scanned_command(command, cwd).scope` (`CheckScan`, scope values ranked `SCOPE_RANK = {"none":0,"targeted":1,"unresolved":2,"whole":3}`, `:146`). `scan_command` at `:457`.
- `step_check_scope(step, cwd)` (`:615`): splits the step with `split_command_steps`, a piece joined by `;`, `||` or a pipe counts as "targeted" if any piece runs tests and is targeted; each piece is judged in the cwd moved by earlier `cd` pieces (`cwd_after_command`, `:490`). `and_step_scopes(command, cwd)` (`:628`) returns `[(step, scope)]` per `&&` step via `and_steps_or_whole`. `runs_whole_check(command, cwd)` (`:638`).
- Gates using it: `gates/quality_check_cap.py:557` `check_scope.is_check(segment)` and `:567` `check_scope.names_cargo_test_target`. Under `S/gates`, `rg` finds no other `is_check`/`command_check_scope`/`runs_tests` use.
- **Pipeline-output handling in `quality_check_cap.py`:** `OUTPUT_FILTER_START = re.compile("^(tail|head|grep|rg)(" + WS + "|$)")` (`:95`); `piped_step(steps, index)` (`:234`) returns the next step's stripped text only when `steps[index+1][0] == "|"`; `saves_output` (`:243`: `STDOUT_TO_FILE` regex or `| tee <file>` via `TEE_TO_FILE`); `cuts_output(steps, index)` (`:250`). A run piped into `tail/head/grep/rg` and not saved is recorded as cut (`CUT_MARK`, `recorded_output_was_cut`, `:229`). Docstring `:33-35`. `|&` is not an operator in `split_command_steps`, so `piped_step` does not see a `|&` stage.
- `quality_check_cap.py` docstring also says a formatter or tree-rewriting git call is never denied when every check runs only after it succeeded "joined to it by `&&`, pipes allowed" (`:29-31`), and that a check "behind `&&` or `||`" after a failure is not recorded (`:10-11`; implemented with `shell_steps.step_surely_ran`/`runs_only_after_success`, imported by that gate).
- `rg_path_gate.py:11` documents `rg foo | head` (rg first in its pipeline) as hanging.
- `wait_loop_gate.py:178` special-cases `tail` / `journalctl`.

### 8. Fail-open / fail-closed in the git-discipline gate

- Header docstring (`S/gates/git_discipline_gate.py:55`): "Fails closed on internal error."
- Hook input that does not parse (`ValueError`/`JqError`): deny "hook input did not parse — failing closed. Report this to the user." (`:414-417`).
- Any other exception in `run`: `main` sets `internal = True` and denies "internal error (exit 1) — failing closed. Report this to the user." (`:802-806`).
- Crash that escapes `main` (e.g. stdout closed): `hook_input.run_gate` writes `import_guard.crash_line(...)` to stderr and exits 2 (`S/lib/hook_input.py:367-378`). Import crash: `import_guard.guard("git-discipline-gate", __name__)` (`:68`) exits 2.
- Per-rule choices recorded in comments:
  - `user_approved_amend`: "Fails closed: a missing or unreadable transcript ... the amend stays denied" (`:256`).
  - `push_is_notes_only`: `ValueError` from the step reader prints `[git-discipline-gate] push step not read: {error}` to stderr and returns False, "Fails closed: a command the step reader rejects keeps the whole-tree check" (`:622-625`).
  - `check_land_lane`: "Fails closed like the rest of the gate: a step the parser cannot read is still cut on its operators" (`:461-462`).
  - `dir_targets_differ`: "Fails closed on harmless spellings" (`:234`).
  - `check_shared_clone_commit` docstring (`:559-562`): `git_commit_dirs` returning None means the command is judged only through runner text, "Rule 11 fails open when neither reader finds the commit."
  - `git_calls`-based rules read an unplaced call as a main checkout (`check_destructive` docstring `:761-763`).
  - `is_sole_git_command` raises `ValueError` on an unparsable command (docstring `:533-534`); `check_shared_clone_commit` calls it only after `git_commit_dirs` parsed the command.
  - `S/CLAUDE.md` rule: "A gate picks fail-open or fail-closed on purpose, and says which in a comment."
- Tests: `tests/scripts/test_git_discipline_gate.py:525-529` `test_unparseable_input_fails_closed`; `:1690-1695` `test_an_unreadable_step_is_denied_and_named_on_stderr` (asserts stderr line `[git-discipline-gate] push step not read:`); `tests/scripts/test_review_fixes.py:232-242` `test_gate_whose_decision_cannot_be_written_blocks` (returncode 2, stderr starts `[git-discipline-gate] crashed while judging the call (`); `tests/scripts/test_import_guard.py:87-96,154-156` (import crash blocks, stderr `[git-discipline-gate] crashed before it could read the call` / `crashed`).
- Contrast: `rg_path_gate.py` docstring (`:11-14`) states fail-open (unparsable command exits 0; crash exits 0 after a stderr report). `quality_check_cap.py` docstring: "Fails closed only on the PreToolUse Bash path; state errors fail open" (`:38-39`).

### 9. Tests for the gate and shell parsers

Files under `tests/scripts/`:
- `test_git_discipline_gate.py` (gate), `test_git_calls.py`, `test_shell_command.py`, `test_shell_steps.py`, `test_shell_command_words.py`, `test_shell_statements.py`, `test_shell_quoting.py`, `test_shell_expansion.py`, `test_git_alias_commits.py`, `test_import_guard.py`, `test_hook_input.py`, `test_pipe_shell_check.py` (tests `tools/pipe_shell_check.py`, a pipe-into-shell finder), `test_rg_path_gate.py`, `test_gate_replay.py`.
- Also gate-related: `test_review_fixes.py` (`run_hook("git-discipline-gate", ...)` at `:193`, GATES lists `:202-204`), `test_toolkit_self_location.py:69`.

How `test_git_discipline_gate.py` is built:
- Imports `toolkit_paths`; adds `LIB_DIR`, `GATES_DIR`, `REVIEW_DIR` to `sys.path` (`:21-23`); also imports `git_discipline_gate` directly (`:27`). `SCRIPT = Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.GATES_DIR) / "git_discipline_gate.py"` (`:29-30`).
- Base class `GateCaseBase` (`:38`): `repo_on(branch, claude_md=None)` (`:45`, `git init` + `symbolic-ref HEAD`), `run_raw(stdin, cwd, env_extra=None)` (`:52`, subprocess of the script with env `PATH`, `HOME`, `TMPDIR`), `run_command(command, cwd=None, branch="feature", transcript_path=None, agent_type=None)` (`:61`, builds payload `{"tool_input":{"command":...}}` plus optional `transcript_path`/`agent_type`; no `cwd` key is put in the payload, the process cwd is the repo), `write_transcript`, `typed_prompt`, `reason_of(finished)` (`:80`, asserts returncode 0, empty stderr, `hookEventName == "PreToolUse"`, `permissionDecision == "deny"`, returns reason), `assert_denied(command, expected_start, **options)` (`:88`, `reason.startswith(expected_start)`), `assert_allowed(command, **options)` (`:93`, asserts `(returncode, stdout, stderr) == (0, "", "")`).
- Constants for prefixes: `COMMIT_ON_MAIN`, `AMEND_DENIED_PREFIX`, `DIRECT_EDIT` (`:32-35`).
- Deny cases are driven by dicts/tuples with `self.subTest(command=...)`, e.g. `DESTRUCTIVE_COMMANDS` (`:~536`), stash cases (`:105`).
- Shared-clone cases: tests such as `test_an_unread_dash_c_value_is_judged_in_the_cwd` (`:2301`), `test_a_merge_commit_in_an_unread_folder_is_denied` (`:2181`).
- Supporting helpers imported: `fake_ledger`, `isolated_state`, `receipt_repo` (`make_repo`, `plant_receipt`), `merge_fixtures` (`git`, `start_conflicted_merge`, `write_and_commit`), `test_phase_asks` (`GIT_ENV`, `ask`, `user_only_ask`, `wanted_ask`).
- `test_shell_command.py`: defines `plain_commit_call(words, _directory)` → `git_call_commits(words)` (`:76-77`) and a wrapper `git_commit_dirs(command, start_dir, plain_commit_call)` (`:81-82`); tests of `git_commit_dirs` at `:321-365`, `runs_commit_call` at `:430-439`; `ShellCodeArgumentTest` at `:1015`.
- `test_shell_steps.py`: `PlacedCommandsTest` (`:16`) covers `placed_commands` only (moves, group cd, containers, step kept, unclosed quote raises, `skip_unread` cases `:40-48`, cd as path part `:53`); it has no test class for `runs_only_after_success`/`step_surely_ran` in the first 53 lines listed by `rg` (only `PlacedCommandsTest` matched `^class`).
- Captured-event fixtures: `tests/scripts/fixtures/hook_event_session_start_main.json`, `hook_event_session_start_agent.json`, `hook_event_code_fork_write_stop.json` (none is a Bash PreToolUse event). Other fixtures there: `script_path_quoted_heredoc.sh`, `packets/review-loop-converged-clean.txt`.
- Corpus replay: `tests/scripts/gate_replay.py:33` maps `"git-discipline-gate": ("git_discipline_gate.py", "hook")`; `tests/scripts/gate_replay_corpus.json` lines 11-32 hold `gdg-*` rows with fields `id, gate, command, expect, mustDeny, redundant, source` (and optional `repo`); `test_gate_replay.py:20,126-186` builds a small corpus and measures it.
- `test_pipe_shell_check.py:1-20`: dict of `DENIED_COMMANDS` keyed by case name; runs `toolkit_paths.TOOLS_DIR / "pipe_shell_check.py"` via subprocess.

### 10. `toolkit_paths.py`, env-var convention, lint/complexity

- `tests/scripts/toolkit_paths.py`: `TREE_CLAUDE_DIR = Path(__file__).resolve().parents[2]/"claude"/".claude"` (`:11`); `CLAUDE_DIR = Path(os.environ.get("TOOLKIT_CLAUDE_DIR") or TREE_CLAUDE_DIR)` (`:12`); `REPO_ROOT` (`:13`); `SCRIPTS_DIR`, `CODE_DIR`, `REVIEW_DIR`, `TELEMETRY_DIR`, `LIB_DIR`, `TOOLS_DIR`, `GATES_DIR` (`:18-24`); `LAND_LANE_SCRIPT` from `LAND_LANE_SCRIPT` env (`:25`); `FIX_DIFF_SCRIPT` from `FIX_DIFF_PATH` env (`:26-27`); `WORK_HOOKS`, `HOOK_INPUT_LIB_MODULES`, `CODER_GATE_LIB_MODULES` (`:34-52`); `first_python_that_starts(names)` (`:55`). Importing it also calls `guard_real_ledger` (docstring `:3-4`).
- Per-test env var for a gate script: `HOOK_SCRIPTS_DIR` in `test_git_discipline_gate.py:29`; `WAIT_LOOP_GATE_SCRIPT` per `ruff.toml` comment (test_wait_loop_gate); `docs/toolkit-script-rules.md` "Tests" section states each test file reads the script path from one environment variable defaulting to the script in the tree.
- Test runner: `python3 tests/parallel_tests.py <test file name>` (docs/toolkit-script-rules.md "Tests"); full suite `bash tests/run.sh`.
- `tests/lint.sh <files>`: `ruff check --no-cache` on the given `.py` files (also `review/verify-log`, `review/verify-prep`); a complexity gate (`--select C901`) only on `gatedFiles` = `codeFlowFiles` + `reviewFlowFiles` (`tests/lint.sh:19-33`). Gate scripts under `gates/` are not in either list (so `git_discipline_gate.py`, `quality_check_cap.py`, `shell_command.py`, `shell_steps.py`, `check_scope.py` get ruff rules only, not the C901 gate); `lib/git_commit_calls.py` and `lib/git_alias_commits.py` are in `reviewFlowFiles` (`:26-27`). A whole-tree run also prints a non-failing C901 report over `claude/.claude/scripts` (`reportComplexity`, `:70-90`).
- `ruff.toml`: `target-version = "py310"`, `line-length = 120`, `select = ["E","W","F","I","N","B","UP","SIM","C4","RUF"]`, `max-complexity = 10` (`[lint.mccabe]`); per-file ignores include `"claude/.claude/scripts/*/*.py" = ["E402"]` (gates sit in a subfolder), `tests/scripts/test_shell_command.py`, `test_shell_command_words.py`, `test_shell_quoting.py`, `test_shell_expansion.py`, `test_git_alias_commits.py` = `["E402"]`.
- `docs/toolkit-script-rules.md`: snake_case names, one-grammar rule, "Stop on any input the grammar does not parse", hook scripts need a captured real event fixture per event type, "Do not add a verb, a route or a state field to a script over 1000 lines" (`shell_command.py` is 1059 lines, `check_scope.py` 928, `git_discipline_gate.py` 812, `git_commit_calls.py` 290, `shell_steps.py` 181).

### 11. Other mentions of the git-discipline gate or its deny messages

- Registrations: `claude/.claude/settings.json:355`; `pi/.pi/agent/settings.json:37`; `omp/.omp/agent/hooks/pre/claude-security-bridge.ts:9,22,53`.
- Tests: `tests/scripts/test_git_discipline_gate.py`, `test_review_fixes.py:193,202,204,236,242`, `test_import_guard.py:15,87-96,154-156`, `test_gate_replay.py:20,126-186`, `gate_replay.py:33`, `gate_replay_corpus.json:11-32`, `test_toolkit_self_location.py:69` (asserts the gate's text prints `python3 ~/.claude/scripts/tools/pull_keep_index.py <repo>`, marker `PRINTED`).
- Docs: `docs/rule-anchors.md:96` (row for `skills/code/SKILL.md` names `git-discipline-gate` denying a push whose HEAD changed code after the last converged review); `docs/changes/notes/` entries (e.g. `2026-09-12-the-two-hand-written-gates-that-refuse-a-commit.md`, `2026-10-28-git-discipline-gate-reads-git-calls-and-blocks-autostash.md`, `2026-11-26-git-discipline-gate-lets-the-commit-that-ends-a.md`, `2026-11-26-git-commit-readers-read-stored-heredoc-cut-text.md`).
- `S/CLAUDE.md` names `lib/git_commit_calls.py`, `lib/git_alias_commits.py`, `lib/shared_clones.py`, `lib/commit_pathspec.py`, `lib/land_lane_calls.py` as owners the gate imports.
- `rg` over `claude/.claude/skills`, `agents`, `commands`, `rules` found no mention of `git-discipline` or `git_discipline` (docs/rule-anchors.md and the CLAUDE.md files are the only non-code hits).
- Other scripts calling the gate's imported libs: `git_calls.py` (`S/lib/git_calls.py`) documents the gate's call finding (docstring `:1-23`).

## Dormant scaffolding

- `git_alias_commits.git_words_make_commit` / `alias_commit_text`: no production caller under `claude/` found (callers only in `tests/scripts/test_git_alias_commits.py`). The gate's `commit_call` never imports the module (`rg git_alias_commits` hits: `S/lib/git_alias_commits.py`, `tests/lint.sh`, `ruff.toml`, `S/CLAUDE.md`, tests, docs).
- `git_commit_calls.runs_commit_call` and `COMMITTING_CALL` (`:191`, `:127`): only `test_shell_command.py` calls `runs_commit_call`; the `COMMITTING_CALL` pattern is used in `argument_word_pattern` etc. inside the same module and was not found imported elsewhere in `claude/` in the searches run.
- `git_commit_calls.git_call_commits` is called in production only by `git_alias_commits.py:48` and `runs_commit_call` (itself test-only); the gate does not call it.
- `PlacedCommand` carries no operator or step index (`S/lib/shell_steps.py:138-142`), while `runs_only_after_success`, `step_surely_ran`, `step_may_be_skipped`, `step_runs_in_background` take the `(operator, step)` list from `split_command_steps`.
- `OPERATOR` regex does not emit `|&`; `|&` appears only as a `piped` flag in `parse_piped_commands` and a `continues_list` check.
- `hook_event_*` fixtures have no PreToolUse Bash event.

## Code References

- `S/lib/shell_command.py:16` — `OPERATOR` regex (`||`, `&&`, `|`, `&`, `;`, newline)
- `S/lib/shell_command.py:291` — `parse_piped_commands` → `(words, redirections, piped)`
- `S/lib/shell_command.py:332` — `_PipedCommandReader` (sets `piped` on `|`/`|&`)
- `S/lib/shell_command.py:815` — `shell_code_argument` (skips `-o NAME` values to find `-c`)
- `S/lib/shell_command.py:860` — `continues_list`
- `S/lib/shell_command.py:868` — `split_command_steps`
- `S/lib/shell_steps.py:81,92,110,120` — `step_may_be_skipped`, `runs_only_after_success`, `step_runs_in_background`, `step_surely_ran`
- `S/lib/shell_steps.py:138,151` — `PlacedCommand`, `placed_commands`
- `S/lib/shell_command_words.py:45` — `command_word_index`
- `S/lib/git_commit_calls.py:163,191,254,262` — `git_call_commits`, `runs_commit_call`, `commit_read_steps`, `git_commit_dirs`
- `S/lib/git_alias_commits.py:43` — `git_words_make_commit`
- `S/gates/git_discipline_gate.py:410` — `run` (check order)
- `S/gates/git_discipline_gate.py:576` — `git_commit_dirs` call in `check_shared_clone_commit`
- `S/gates/git_discipline_gate.py:794` — `main` (fail-closed handling)
- `S/gates/quality_check_cap.py:95,234,243,250,557` — output-filter regex, `piped_step`, `saves_output`, `cuts_output`, `is_check` use
- `S/lib/check_scope.py:615,628,657,896` — `step_check_scope`, `and_step_scopes`, `runs_tests`, `is_check`
- `S/lib/gate_refusal.py:24,31,41` — deny tagging and emission
- `claude/.claude/settings.json:337-355` — PreToolUse Bash registration
- `tests/scripts/test_git_discipline_gate.py:38-96` — `GateCaseBase` helpers
- `tests/scripts/toolkit_paths.py:11-27` — path constants and env overrides
- `tests/lint.sh:19-33` — complexity-gated file lists
- `ruff.toml` — lint rules, `max-complexity = 10`

## Patterns Found

- Steps are passed as `(operator, step_text)` pairs; ordering helpers in `shell_steps` index into that list; token-level parsing returns separate `words` lists.
- Gate shape: `sys.path[:0]` lib line, `import_guard.guard(...)`, `main()` wrapped by `hook_input.run_gate`, deny via `emit_decision("deny", text)`, allow by silence (git_discipline_gate, quality_check_cap, rg_path_gate).
- Deny text starts with `[gate-name]`; approved forms are embedded in each gate's own strings (constants or f-strings).
- Fail-closed gate: `DenyError` + catch-all `except Exception` → deny "internal error ... failing closed"; unparsable stages fall back to a stricter reading with a stderr line naming the gate.
- Tests run the gate as a subprocess with a JSON payload on stdin and assert on `permissionDecisionReason` prefix (`assert_denied`) or `(0, "", "")` (`assert_allowed`); a corpus JSON holds replayable commands.
- Env var override of a script/folder for tests (`TOOLKIT_CLAUDE_DIR`, `HOOK_SCRIPTS_DIR`, `LAND_LANE_SCRIPT`, `FIX_DIFF_PATH`).
- Complexity gate (C901) applies only to files enumerated in `tests/lint.sh`.

## Reuse Inventory

- `split_command_steps(command) → [(operator, step)]` — `S/lib/shell_command.py:868` — operator/step split.
- `and_steps(command) → [str] | None`, `and_steps_or_whole(command) → [str]` — `S/lib/shell_command.py:891,899`.
- `parse_piped_commands(command) → [(words, redirections, piped)]` — `S/lib/shell_command.py:291`.
- `parse_simple_commands(command)`, `split_simple_commands(command)`, `parse_raw_simple_commands(command)` — `S/lib/shell_command.py:281,275,298`.
- `step_words(command) → [words]`, `resolved_command_words(command)`, `segment_words(segment)`, `words_without_redirections(text)` — `S/lib/shell_command.py:732,722,742,765`.
- `command_after_wrappers(words, peel_containers=True) → words`, `wrapper_chain(words)` — `S/lib/shell_command.py:650,660`.
- `shell_code_argument(words) → str | None`, `nested_code_text(words)`, `runs_shell(words)`, `names_code_runner(command)` — `S/lib/shell_command.py:815,834,809,804`.
- `substitution_bounds`, `process_substitution_bounds`, `without_substitutions` — `S/lib/shell_command.py:905,930,969`.
- `git_options(words) → (options, index)`, `git_subcommand(words)`, `git_c_directory(words, directory)`, `git_c_is_absolute(words)`, `is_git_word(word)`, `without_assignments(words)`, `without_flag_values(...)` — `S/lib/shell_command.py:575,616,1008,1029,581,624,631`.
- `step_may_be_skipped(steps, index)`, `runs_only_after_success(steps, earlier, later)`, `step_runs_in_background(steps, index)`, `step_surely_ran(steps, index, succeeded)` — `S/lib/shell_steps.py:81,92,110,120`.
- `placed_commands(command, start_dir, peel_containers=True, skip_unread=False) → iter[PlacedCommand]`, `has_wordless_command(command)` — `S/lib/shell_steps.py:151,145`.
- `command_word_index(raw_words, name)`, `raw_word_names_command`, `word_names_command`, `command_call_arguments`, `script_call_arguments`, `variable_assignments` — `S/lib/shell_command_words.py:45,36,31,67,76,92`.
- `shell_statements.shell_code(command)`, `strip_stored_heredocs`, `code_spans` — used at `S/gates/git_discipline_gate.py:181,187,258` (`S/lib/git_commit_calls.py:258`).
- `git_call_commits(words)`, `runs_commit_call(words)`, `git_call_starts(words)`, `commit_read_steps(command, start_dir)`, `git_commit_dirs(command, start_dir, commit_call) → CommitDirs | None`, `config_value(name, options, directory, git_timeout)` — `S/lib/git_commit_calls.py:163,191,218,254,262,150`.
- `git_words_make_commit(words, directory, depth, shell_text_commits, git_timeout)` — `S/lib/git_alias_commits.py:43`.
- `git_calls(command, cwd, quoted_only=False)`, `git_call(words, directory)`, `git_dir_holder`, `is_linked_worktree` — `S/lib/git_calls.py` (imported at gate `:85`).
- `commit_pathspec.is_bare_commit`, `sweeps_whole_index`; `shared_clones.is_shared_clone`; `merge_in_progress.commit_ends_merge`; `land_lane_calls.runs_land_lane`; `docker_run_names.unnamed_docker_runs`; `directory_emptying_deletes.emptied_directories`; `notes_only_push.pushes_only_notes`; `reviewed_tree.push_review_state` — modules imported by the gate (`S/gates/git_discipline_gate.py:69-84`).
- `check_scope.is_check(command)`, `runs_tests(command)`, `command_check_scope(command, cwd)`, `step_check_scope(step, cwd)`, `and_step_scopes(command, cwd)`, `runs_whole_check`, `names_cargo_test_target`, `names_test_filter`, `runner_family` — `S/lib/check_scope.py:896,657,608,615,628,638,912,853,839`.
- `quality_check_cap.piped_step(steps, index)`, `saves_output(steps, index, segment)`, `cuts_output(steps, index)` — `S/gates/quality_check_cap.py:234,243,250`.
- `hook_input.emit_decision(decision, reason)`, `emit_added_context(event, text)`, `run_gate(main)`, `jq_get`, `jq_str`, `JqError` — `S/lib/hook_input.py` (`:49`, `:367`); `gate_refusal.refusal_reason/decision_line/emit_decision` — `S/lib/gate_refusal.py:24,31,41`; `import_guard.guard(name, module_name)`.
- Test helpers: `GateCaseBase` (`run_raw`, `run_command`, `repo_on`, `write_transcript`, `typed_prompt`, `reason_of`, `assert_denied`, `assert_allowed`) — `tests/scripts/test_git_discipline_gate.py:38-96`; `toolkit_paths` constants — `tests/scripts/toolkit_paths.py`; `receipt_repo.make_repo/plant_receipt` — `tests/scripts/receipt_repo.py:15,25`; `merge_fixtures.git/start_conflicted_merge/write_and_commit`; `isolated_state`; `fake_ledger`; `gate_replay_corpus.json` rows.
