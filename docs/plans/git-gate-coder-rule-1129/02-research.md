---
date: 2026-11-29
git_commit: 32ddbe51222890c09731abb60d56ca2bdb00f10f
branch: fix/coder-discard-keeps-work
topic: git discipline gate - coder index rule, git call parsing, discard classification, deny output, tests
tags: [git-discipline-gate, coder, hooks, git_destructive_calls, git_subcommand_options]
status: complete
---

# Research: git discipline gate, coder index rule and discard classification

Paths below are relative to `claude/.claude/scripts/` unless they start with `tests/`, `omp/`, `claude/` or `opencode/`.

## Findings

### 1. Parsing the command into git calls; owners of subcommand option facts

- The gate parses with `git_calls(command, payload_cwd)` at `gates/git_discipline_gate.py:~467` (in `run`, after `calls = git_calls(command, payload_cwd)`). It lives in `lib/git_calls.py:459`. `git_call(words, directory, context, resolved_words)` (`lib/git_calls.py:195`) builds one `GitCall`: drops wrapper words and git's own options (`-C`, `-c`, `--no-pager`, `--git-dir`, `--work-tree`), and returns `GitCall(subcommand_lower, arguments, config, directory, git_dir, work_tree, placed, environment_sets_config)` (`lib/git_calls.py:234-235`). Redirection words are stripped from arguments (`lib/git_calls.py:233`).
- Module docstring (`lib/git_calls.py:1-19`) states calls are read in command position, inside `$(...)` and backticks, and in code-runner text (`bash -c`, eval, xargs, ssh), where every `git` word starts a call.
- Option facts owners:
  - `lib/git_subcommand_options.py`: `PROTECTED_BRANCHES` (:8), `GIT_FALSE_VALUES` (:10), `CONFLICT_SHORTEST` (:13), `RESTORE_VALUE_LETTERS = "sU"` (:15), `SWITCH_VALUE_LETTERS = {"checkout": "bB", "switch": "cC"}` (:17), `is_pathspec_from_file` (:20), `restore_stages` (:25), `restore_restores_worktree` (:32), `discards_on_switch` (:39), `is_orphan_option` (:47), `takes_separate_value` (:53), `refspecs_without_tag_pairs` (:67).
  - `lib/git_destructive_calls.py`: `WHOLE_TREE_PATHSPECS = {".", "./", ":/", "*"}` (:39), `pathspecs_of` (:119), `checkout_words` (:126), `checkout_names_paths` (:140), `creates_or_detaches` (:150), `switch_discards_changes` (:164), `moves_head` (:179), `discards_whole_tree` (:208), `destructive_reason` (:263).
  - Shell-level helpers imported by the gate from `lib/shell_command.py`: `flags_before_value`, `is_long_prefix`, `is_short_cluster`, `options_before_separator`, `without_flag_values` (`gates/git_discipline_gate.py:~100-106`).
  - `scripts/CLAUDE.md` names `lib/git_subcommand_options.py` as owner of option facts and `lib/git_destructive_calls.py` as owner of destructive calls.
- Gate-local checkout/switch/restore/apply predicates in `gates/git_discipline_gate.py`: `apply_writes_index` (:~296), `checkout_makes_branch`, `checkout_patches`, `checkout_writes_index`, `merges_on_switch`, `switch_writes_index`, `writes_index` (:~359-382).

### 2. `CODER_INDEX_DENIED`

- Defined `gates/git_discipline_gate.py:171-174`. Emitted at `:434` (`raise DenyError(CODER_INDEX_DENIED)` in `check_coder_index`). Only these two code locations; also quoted in `docs/plans/commit-gate-pipeline-1129/02-research.md:93`.
- Full wording:
  `[git-discipline-gate] a coder may not write the index: the index is the user's, and files already staged are ones the user chose. Move files with plain `mv` and leave staging, commits, merges, pulls and rebases to the main session. To discard worktree edits, run `git restore <paths>` or `git checkout -- <paths>`.`
- Ways out named: plain `mv` for moves; staging, commits, merges, pulls, rebases go to the main session; discard worktree edits through `git restore <paths>` or `git checkout -- <paths>`.
- Sibling constant `INDEX_WRITING_COMMANDS` (:169-170): add, stage, mv, rm, commit, reset, update-index, read-tree, cherry-pick, revert, am, merge, pull, rebase.

### 3. Coder versus main session

- `check_coder_index` (`gates/git_discipline_gate.py:~425-435`): reads `agent_type` from the payload with `jq_str(jq_get(payload, "agent_type"))`; returns when `not script_utils.CODERS.match(agent_type)`. Docstring: passes when agent_type is absent or not a coder (main session, omp).
- `script_utils.CODERS = re.compile(r"^(backend-|frontend-)?coder(-deep)?$")` at `lib/script_utils.py:45`. Matches `coder`, `coder-deep`, `backend-coder`, `frontend-coder` (+ `-deep`); test `tests/scripts/test_script_utils.py:389-391`.
- `check_land_lane` (:~500-507) uses the same `CODERS.match` (`is_coder`). Rule 6 is in the docstring at `:19-22`.
- `lib/agent_names.py` holds only `FORK_AGENT_TYPE = "code-fork"` (:6) and `REVIEW_LOOP_AGENT_TYPE = "review-loop"` (:8); no coder name there. No other session fact (transcript, session id, cwd) is read by `check_coder_index`.
- omp: bridge comment says omp's event carries no agent_type (`omp/.omp/agent/hooks/pre/claude-security-bridge.ts`, Known gaps).

### 4. Classification of index writes and destructive calls

Coder rule (`writes_index`, `gates/git_discipline_gate.py:~359-382`):
- Subcommand in `INDEX_WRITING_COMMANDS` -> True.
- `switch`: `--orphan` or `switch_writes_index` (merge/conflict/force/discard-changes).
- `restore`: True iff any option before `--` satisfies `restore_stages` (`--staged`/`--st` or cluster with `S`).
- `apply`: `--cached`, `--index`, `--3way`, `--intent-to-add`, `-3`, `-N`.
- `checkout`: `checkout_writes_index(call.arguments)`.

Per form, for a coder (tests `tests/scripts/test_git_discipline_gate.py:502-521` allowed list, `:449-481` denied lists):
- `git restore f`, `git restore --worktree f`: allowed (listed at test :502). Bare `git restore` with no path is not in the tests I read.
- `git restore --staged f`, `-S f`, `--staged --worktree f`, `-SW f`, `--stag f`, `--st f`: denied (test :449-454).
- `git checkout -- f`, `git checkout -- f g`, `git checkout main --`, `git checkout HEAD --`: allowed (test :507, :511).
- `git checkout <tree-ish> <paths>` (e.g. `git checkout main a b`), `git checkout -p HEAD f`: denied (test :459). `checkout_writes_index` returns True with 2+ positionals, or one positional plus a `--` with paths, or one positional with `-p`/`--patch`/`--pathspec-from-file`.
- `git checkout <paths>` with a single non-tree-ish word (e.g. `git checkout f`): `checkout_writes_index` has one positional and no `--`, so it returns False (cannot tell branch from path); `git checkout main` is in the allowed list (test :507).
- `git checkout -f`, `--force`, `-m`, `--merge`, `--conflict` with no paths after `--`: denied (test :467-479). With `-m -- f` it passes (test :519).

Main-session / destructive rule 7 (`check_destructive`, `gates/git_discipline_gate.py:328-345`, via `destructive_reason`, `lib/git_destructive_calls.py:263-277`): reasons are forced push, push naming main/master, `reset --hard`, `clean -f`, "a discard of the whole work tree" (`discards_whole_tree`, :208-224), `--no-verify`. Applies to every caller (no agent_type read there) but passes when `is_linked_worktree(call)` (`lib/git_calls.py:259`); an unplaced call reads as a main checkout.
- `discards_whole_tree`: `switch_discards_changes` (checkout/switch with `-f`/`--force`/`--discard-changes`, no `--` paths, no checkout path) -> True; for `checkout` or `restore` whose pathspecs (`pathspecs_of`) intersect `WHOLE_TREE_PATHSPECS` {`.`, `./`, `:/`, `*`}: `checkout` -> True; `restore` -> True when `--worktree` is present or `--staged` is absent.
- So in a main checkout: `git restore .` and `git checkout -- .` denied (tests :568, `git restore -SW .` :944); `git restore f`, `git checkout -- f`, `git checkout -f -- f` pass (test :612); `git restore -S .` passes rule 7 (test :945) but a coder is denied by rule 6 (test :713). A directory path or glob other than `*` (e.g. `src/`, `*.py`) is not in `WHOLE_TREE_PATHSPECS`, so it passes rule 7. In a linked worktree all of rule 7 passes.
- Main session and rule 6: rule 6 never applies (no coder agent_type), so `git restore --staged f`, `git checkout main a b` pass for the main session.

### 5. Existing modules reporting uncommitted change; does the gate read them

- `lib/uncommitted_change.py`: `hunk_lines(repo)` (:36) returns `path:first-last`, `path (changed)`, `path (deleted)`, `path (untracked)` lines, `NO_CHANGE_LINE` (:10), `NOT_READ_LINE` (:11); `parse_raw_changes(raw_text)` (:22) returns `RawChanges(changed, deleted, submodules)` (:15-19).
- `lib/change_added_ranges.py` (`change_added_ranges`, `read_untracked`), `lib/untracked_listing.py`, `lib/diff_ranges.py`, `lib/git_raw_diff.py` (`raw_entries`, `SUBMODULE_MODE`), `script_utils.untracked_paths(directory)` (`lib/script_utils.py:639`, sorted untracked paths or None), `script_utils.git_output(cwd, *args, timeout=None)` (:362, None on failure), `review/uncommitted_hunks.py` (`stop_lines`, `cap_stop_lines`), `lib/worktree_snapshot.py` (`work_tree_tree`), `lib/reviewed_tree.py` (`work_tree_fingerprint`).
- Importers of `uncommitted_change`/`hunk_lines`/`change_added_ranges` (rg): `review/review_loop_docs_kind.py`, `lib/untracked_listing.py`, `review/uncommitted_hunks.py`, `lib/change_added_ranges.py`, `lib/single_caller_census.py`, refactor skill scripts (`simplify_flow.py`, `refactor_flow.py`). `gates/git_discipline_gate.py` imports none of them (import list `:~76-100`).
- The gate itself reads repo state through `script_utils.repo_root`, `script_utils.current_branch`, `reviewed_tree`, `notes_only_push`, `is_linked_worktree` (rev-parse), `shared_clones`, `merge_in_progress`.

### 6. Folder resolution and path words

- `GitCall.directory` = `-C` directory joined (`joined_directory`, `lib/git_calls.py:145`) onto the earlier `cd` target else the payload `cwd` (`git_calls(command, payload_cwd)`); `readable_directory` (:112); `UNREAD_DIRECTORY = "<unread>"` (:67) marks unreadable targets; `cd_directory` (:523), `resolved_directory` (:515).
- `placed` False for: quoted/variable/substituted `-C`/`cd` targets, subshell/conditional/pipeline/background `cd`, `pushd`/`popd`, `env -C`, code-runner text, `-c core.worktree`, `--config-env`, and `GIT_DIR`/`GIT_WORK_TREE`/`GIT_COMMON_DIR`/`CDPATH`/`HOME`/`GIT_CONFIG*` assignments (`lib/git_calls.py:1-19`, `PLACEMENT_ENVIRONMENT_NAMES` :53).
- `git_dir` and `work_tree` are read from `--git-dir`/`--work-tree` via `option_path` (:124).
- Paths named: `GitCall.arguments` (words after the subcommand). `pathspecs_of(call)` (`lib/git_destructive_calls.py:119`) = words after `--`, else all words not starting with `-` (option values are not removed). `options_before_separator(arguments)` in `lib/shell_command.py` gives words before `--`. `WHOLE_TREE_PATHSPECS` (:39) is the only pathspec-form table; no resolution of directories, globs or `:(...)` magic against the file system in the git-call classifiers. `checkout_names_paths` (:140) and `moves_head(call, names_tracked_path)` (:179) take a caller-supplied `names_tracked_path` callable; the gate's caller is at `gates/git_discipline_gate.py:~288` (`git_destructive_calls.moves_head(earlier, names_tracked_path)`).
- `commit_pathspec.py` / `is_pathspec_from_file` handle `--pathspec-from-file` for commit, checkout and restore.
- `lib/git_commit_calls.py` (`git_commit_dirs`, `is_sole_git_command`) is the separate commit-call folder resolver, used for rules 2/11, not by `check_coder_index`.

### 7. Deny output shape; omp and settings.json

- `DenyError` raised in the gate; `main()` (`gates/git_discipline_gate.py:~362-376`) catches it and calls `hook_input.emit_decision("deny", str(denied))`, returning 0 (exit code 0). `hook_input.emit_decision` is re-exported from `lib/gate_refusal.py:41`; `decision_line` (:31) prints one JSON line `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":...}}`. `refusal_reason` (gate_refusal) prefixes the tag.
- `hook_input.run_gate(main)` (`lib/hook_input.py:367`): an exception escaping main prints a crash line to stderr and exits 2.
- Added-context (non-blocking) output: `hook_input.emit_added_context` (`lib/hook_input.py:~48`), used for push notes.
- `claude/.claude/settings.json:355` runs `sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/git_discipline_gate.py` as a PreToolUse Bash command hook (no `if` filter).
- omp bridge `omp/.omp/agent/hooks/pre/claude-security-bridge.ts`: lists the gate under `bash` in `PRE_TOOL_GATES` (:53); header (:22-23) says the Python gates deny through the JSON permissionDecision line and use exit 2 with stderr only on crash; `GATE_TIMEOUT_MS = 10_000`; header says omp's event carries no agent_type.

### 8. Other quotes of the text / `git restore` / `git checkout --` advice

- `CODER_INDEX_DENIED` text outside the gate: `tests/scripts/test_git_discipline_gate.py:484-488` (asserts prefix, "index is the user's", "plain `mv`", and "To discard worktree edits, run `git restore <paths>` or `git checkout -- <paths>`."), also `:492`, `:498`, `:713` (prefix only); `docs/plans/commit-gate-pipeline-1129/02-research.md:93`.
- Other `git restore`/`git checkout --` mentions: `tests/scripts/test_handback.py:937` ("restore with `git checkout --` or keep"), `tests/scripts/test_review_fixes.py:223` (`git restore <file>`), `docs/changes/changelog.md:580` (shell-write-gate deny names git restore). `claude/.claude/agents/mutation-tester.md:82` says "Never `git checkout`".
- No hits for `git restore`, `git checkout --` or the deny wording in `claude/.claude/agents/`, `claude/.claude/skills/` (`rg -i 'git restore|git checkout|write the index'`), `claude/.claude/rules/`, or `opencode/.config/opencode/agents` (the opencode hits are `skills/merge` and `skills/rebase`, `git checkout <base-branch>`, unrelated).
- The packet text in `review/` that says "Changed by the full check, not by the coder (restore with `git checkout --` or keep)" is quoted in test_handback.py:937 (source file not traced).

### 9. Tests

- `tests/scripts/test_git_discipline_gate.py` (also references in `test_merge_gate_paths.py`, `test_merge_gate.py`, `test_hook_input.py`, `test_hook_if_filters.py`, `test_import_guard.py`, `test_toolkit_self_location.py`, `test_review_fixes.py`, `gate_replay.py`, `test_gate_replay.py`).
- Invocation: `SCRIPT = HOOK_SCRIPTS_DIR env or toolkit_paths.GATES_DIR / "git_discipline_gate.py"` (:36-37); `GateCaseBase.run_raw(stdin, cwd, env_extra)` runs `[sys.executable, SCRIPT]` as a subprocess with stdin JSON, env `PATH`, `HOME`, `TMPDIR` set to a temp dir plus `toolkit_paths.SETTING_OFF_ENV` (:55-63). `run_command(command, cwd, branch, transcript_path, agent_type)` builds payload `{"tool_input": {"command": ...}}` plus optional `transcript_path` and `agent_type` (:65-72).
- Fixtures: `repo_on(branch, claude_md)` does `git init` + `symbolic-ref HEAD` in a temp dir (:46-52); `write_transcript(*records)` (:74); helpers `assert_denied(command, expected_start, **options)` (:93, startswith on reason), `assert_allowed(command, **options)` (:98, expects rc 0, empty stdout and stderr); `reason_of` (:85) parses JSON `hookSpecificOutput`. Imports fixtures `fake_ledger`, `isolated_state`, `receipt_repo`, `suites_setting_file`, `toolkit_paths`, `merge_fixtures` (`git`, `start_conflicted_merge`, `write_and_commit`), `test_phase_asks`.
- Coder tests: `test_coder_index_writes_denied` (:445), `test_coder_index_rule_runs_before_the_stash_rule` (:491), `test_coder_variants_index_writes_denied` (:495), `test_coder_reads_and_worktree_restore_pass` (:501), `:528` (loop over `git mv a b`, `git add -A`, `git restore --staged f`), `:713`. Destructive-rule tables around :560-612, `:944-945`.
- None of the coder tests create dirty files; they use an empty `git init` repo (no commits) as cwd, or `self.main` for rule 7 cases (:713, :944).
- Run via `python3 tests/parallel_tests.py test_git_discipline_gate.py` (docs/toolkit-script-rules.md).

### 10. Failure to read repo state

- `main()`: any non-DenyError exception in `run` -> deny "internal error (exit 1) - failing closed" (`gates/git_discipline_gate.py:~370-374`); header says "Fails closed on internal error." Payload not parsing -> deny "hook input did not parse - failing closed" (`run`).
- `is_linked_git_folder` (`lib/git_calls.py:238`): docstring "Fails closed: a call git cannot answer (no repo, no git, a timeout) reads as a main checkout", spawn failure written to stderr (:~250-252); `is_linked_worktree` docstring repeats it.
- `check_destructive` docstring: "A repo the gate cannot find reads as a main checkout."; unplaced call adds a note.
- `user_approved_amend` comment: "Fails closed: a missing or unreadable transcript ... means no approval".
- `check_masked_commit` docstring: "Fails open on text its readers cannot split" (except unclosed-quote commit).
- `check_coder_index` docstring: "an internal error fails closed in main()".
- `uncommitted_change.hunk_lines`: returns `NOT_READ_LINE` when a git call fails (no raise).
- `scripts/CLAUDE.md`: "A gate picks fail-open or fail-closed on purpose, and says which in a comment" and "Never swallow an exception in a hook."

## Dormant scaffolding

- `lib/git_subcommand_options.restore_restores_worktree` has one production caller: `lib/git_destructive_calls.py` (`discards_whole_tree`); the gate does not import it.
- `INDEX_WRITING_COMMANDS` includes `rm` and `mv`; no code path gives a coder a non-index `mv` check (text says use plain `mv`).
- `gates/git_discipline_gate.py` imports `git_destructive_calls` and also `from git_destructive_calls import ...` names; both forms are used.
- `GitCall.git_dir`/`work_tree` fields are read only by `is_linked_worktree` and `is_linked_git_folder` among the paths I read.

## Code References

- `claude/.claude/scripts/gates/git_discipline_gate.py:169-174` - `INDEX_WRITING_COMMANDS`, `CODER_INDEX_DENIED`
- `claude/.claude/scripts/gates/git_discipline_gate.py:~296-382` - apply/checkout/switch/restore index predicates and `writes_index`
- `claude/.claude/scripts/gates/git_discipline_gate.py:~425-435` - `check_coder_index`
- `claude/.claude/scripts/gates/git_discipline_gate.py:328-345` - `check_destructive`
- `claude/.claude/scripts/gates/git_discipline_gate.py:~362-376` - `main`, deny/internal error output
- `claude/.claude/scripts/lib/script_utils.py:45` - `CODERS`
- `claude/.claude/scripts/lib/git_calls.py:195,238,259,459` - `git_call`, `is_linked_git_folder`, `is_linked_worktree`, `git_calls`
- `claude/.claude/scripts/lib/git_destructive_calls.py:39,119,208,263` - whole-tree pathspecs, `pathspecs_of`, `discards_whole_tree`, `destructive_reason`
- `claude/.claude/scripts/lib/git_subcommand_options.py:25,32` - `restore_stages`, `restore_restores_worktree`
- `claude/.claude/scripts/lib/uncommitted_change.py:22,36` - `parse_raw_changes`, `hunk_lines`
- `claude/.claude/scripts/lib/gate_refusal.py:31,41` - `decision_line`, `emit_decision`
- `claude/.claude/scripts/lib/hook_input.py:367` - `run_gate`
- `claude/.claude/settings.json:355` - hook wiring
- `omp/.omp/agent/hooks/pre/claude-security-bridge.ts:53` - bridge gate list
- `tests/scripts/test_git_discipline_gate.py:36,46-100,445-530,713,944` - harness and coder/destructive tests

## Patterns Found

- Deny text constants as module-level strings in the gate; tests assert prefix via `assert_denied` and substrings in selected cases.
- Option parsing through `is_long_prefix` / `is_short_cluster` / `flags_before_value` with value-letter tables per subcommand.
- Gates fail closed through `DenyError` plus catch-all in `main`; rule docstrings state fail-open exceptions.
- Gate tests run the script as a subprocess with a JSON payload on stdin and a real `git init` repo as cwd.

## Reuse Inventory

- `git_calls(command, directory=".", context=NO_CONTEXT, quoted_only=False) -> list[GitCall]` - `lib/git_calls.py:459` - git calls with directory and placement.
- `git_call(words, directory, context, resolved_words) -> GitCall|None` - `lib/git_calls.py:195`.
- `is_linked_worktree(call) -> bool` - `lib/git_calls.py:259`; `is_linked_git_folder(directory, git_dir=None)` - :238.
- `pathspecs_of(call) -> list` - `lib/git_destructive_calls.py:119`.
- `discards_whole_tree(call)`, `switch_discards_changes(call)`, `moves_head(call, names_tracked_path)`, `checkout_names_paths(options, value_letters)`, `checkout_words(options, value_letters)`, `creates_or_detaches(options, value_letters)`, `destructive_reason(call)` - `lib/git_destructive_calls.py:208,164,179,140,126,150,263`.
- `restore_stages(argument)`, `restore_restores_worktree(argument)`, `discards_on_switch(argument, value_letters)`, `is_orphan_option`, `takes_separate_value`, `is_pathspec_from_file` - `lib/git_subcommand_options.py:25,32,39,47,53,20`.
- `options_before_separator`, `without_flag_values`, `flags_before_value`, `is_long_prefix`, `is_short_cluster` - `lib/shell_command.py`.
- `hunk_lines(repo) -> list[str]`, `parse_raw_changes(raw_text) -> RawChanges` - `lib/uncommitted_change.py:36,22`.
- `untracked_paths(directory) -> list|None` - `lib/script_utils.py:639`; `git_output(cwd, *args, timeout=None) -> str|None` - :362; `repo_root(cwd, timeout=None)` - :785; `current_branch(directory)`.
- `change_added_ranges`, `read_untracked` - `lib/change_added_ranges.py`; `raw_entries` - `lib/git_raw_diff.py`.
- `emit_decision(decision, reason)`, `decision_line(decision, reason)` - `lib/gate_refusal.py:41,31`; `emit_added_context(event_name, text)` - `lib/hook_input.py`.
- `CODERS` regex - `lib/script_utils.py:45`.
- Test helpers: `GateCaseBase.run_command/run_raw/repo_on/assert_denied/assert_allowed/reason_of` - `tests/scripts/test_git_discipline_gate.py:46-100`; `merge_fixtures.git/write_and_commit/start_conflicted_merge`.
