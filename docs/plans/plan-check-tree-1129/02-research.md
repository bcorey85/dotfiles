---
date: 2026-11-29
git_commit: fa9e6da0e4091e32503ec9d3926a2034e984c4b4
branch: feature/plan-check-tree-checks
topic: plan text parsing, plan_check verbs and checks, tree search helpers, plan-reviewer instructions and plan_check tests
tags: [plan_check, plan_format, coder_packet, plan_verification, plan-reviewer, tests]
status: complete
---

# Research: plan text parsing, plan_check, tree search helpers, plan-reviewer, tests

Paths are relative to `claude/.claude/scripts/` unless they start with `tests/`, `docs/` or `claude/`.

## Findings

### 1. How plan text is parsed and represented (`lib/plan_format.py`, 1851 lines)

- The module docstring (`lib/plan_format.py:1-25`) names it "the one reader of a plan's phase sections, its Phase Status list and its `#### Manual Verification` sections". It stops on unknown lines and names file and line.
- Phase sections: `phase_spans(lines)` (`lib/plan_format.py:138`) returns `(spans, failures)`. `spans` is a list of `(id, {"start","level","title","end"})` with 0-based indexes and `end` exclusive. Headings are matched by `PHASE_HEADING` (`:47`, levels 2-4, `Phase <id>`). Fenced lines are skipped (`script_utils.fenced_line_indexes`). A Success Criteria, Automated Verification or Manual Verification heading does not end a section (`SUCCESS_GROUP_HEADING`, `:49`; `_section_open_at_heading`, `:129`). A second section of one id yields a `duplicate-id` failure dict (`:116`).
- `phase_section(lines, phase_id)` (`:180`) returns the first span dict for an id or None. `phase_text(plan_lines, number)` (`:734`) and `phase_line_range` (`:742`) wrap it.
- Phase Status: `phase_status_entries(lines, closing_skill)` (`:247`) returns `(entries, failures)`. Entry keys: `line, done, moved, open, movedTo, number, title, risk, closing, gate` (`:302-312`). Failure kinds: `unparsed-line`, `duplicate-id`, `moved-without-target`.
- `parse_plan(lines, closing_skill)` (`:341`) returns `{"entries","sections","failures"}`; adds `missing-section`, `section-without-status`, `moved-without-deviation`. `parse_plan_with_closing_phases` (`:729`) passes `closing_skill` (`:698`). Failures are dicts `{"line" (1-based), "kind", "detail"}`; `plan_failure_rows(plan, plan_name)` (`:997`) renders them as `name:line: kind: detail`.
- Backticked paths: `PATH_IN_BACKTICKS` (`:40`) matches `path/with/dirs.ext` or a root `file.ext`, with optional `:line` or `:start-end` suffix. `named_paths(text, repo_dir)` (`:186`) returns paths in order, once each: every path with a `/`, and a bare `name.ext` only when `(repo_dir / name).is_file()`.
- Changes Required file lists: `file_entry_paths(plan_lines, section)` (`:200`) returns a `set` of paths: every backticked path on a `**File**:`/`**Files**:` line (`FILE_ENTRY`, `:42`), plus the first backticked path of each top-level bullet in a list under a `**Files**:` line that names none (`_collect_entry_paths`, `:220`). Fenced lines are skipped. A repo-root `name.ext` counts there. There is no heading-based "Changes Required" parser; the term appears in docstrings only (`lib/plan_format.py:201,236`).
- `required_structure(plan_lines)` (`:235`) returns `{"files": sorted union of file_entry_paths over all phases, "deviations": non-blank lines of "## Plan Deviations"}`.
- Automated Verification: `AUTOMATED_HEADING = "#### Automated Verification"` (`:495`); `automated_verification_rows(lines, name, first_line, strict)` (`:523`) returns `(index, line)` pairs, reading a non-checkbox top-level list item as `- [ ] <text>`; `verification_list_items` (`:571`) ends the list at the next `#### ` heading, a level 1-3 heading or `---`; with `strict`, a `#### ` heading naming automated verification in other words raises `PlanFormatError` (`:557`). `plain_verification_item_warnings` (`:535`) gives `name:line: warning:` rows for non-checkbox items. Tag helpers: `runs_no_command` (`:616`), `deferred_verification_tag` (`:610`), `automated_item_text` (`:605`), `moving_base_diff` (`:600`, regex `MOVING_BASE_DIFF` `:592`).
- Manual Verification: `manual_verification(text, name)` (`:455`) returns item dicts; raises `PlanFormatError` (`name:line:` prefix, class at `:108`).
- Other plan-wide readers in the same file: `test_strategy_range`/`test_strategy_section` (`:1311,1330`), `cited_phases` (`:703`), `gate_env` (`:622`), `plan_file_of` (`:1723`), `find_plan_in_dir` (`:1710`), `plan_criteria_owner` (`:1764`), `ac_quotes`/`plan_ac_quotes` (`:1047,1075`).

### 2. What `plan_check.py` does today (`code/plan_check.py`, 117 lines)

- Verbs (`code/plan_check.py:2-14`, `:90-111`): `check [--final] <plan>` and `owner <plan>`. `-h`/help prints `USAGE` and returns (`:91-92`). A plan may be a file or a folder; `plan_format.plan_file_of` (`:102`) resolves a folder to its plan file.
- `check` flow (`check_plan`, `:58-76`), in order, each printing to stdout:
  1. `plan_format.plan_failure_rows(plan, plan_path)` rows (Phase Status and section failures from `parse_plan_with_closing_phases`).
  2. `plan_format.manual_format_failure` (Manual Verification grammar).
  3. `plan_verification.verification_format_failure(plan_lines, plan_path, repo_dir, plan["entries"])` (`code/plan_verification.py:148`).
  4. `expected_red_failure` (`code/plan_check.py:32`), via `full_check.configured_check_command(repo_dir)` and `expected_red.failure_rows`.
  5. `plan_format.plain_verification_item_warnings` rows (printed, not counted as failures).
  6. `spec_ac_rows` (`:48`): `plan_format.spec_ac_failures` with `standing_rulings.reword_ruling`; a bad standing line is one row.
  7. With `--final`: `plan_format.missing_criteria_failure`.
- `repo_dir` is `script_utils.repo_root(os.getcwd()) or pathlib.Path.cwd()` (`:64`): the checks run against the cwd's repo, not the plan file's repo.
- Failure reporting forms: parse failures `"{plan}:{line}: {kind}: {detail}"` (`plan_format.py:997-998`); verification problems `"{plan_name}:{line}: Phase {n}: {item[:100]} - {problem}"` under a header and with the `VERIFICATION_ITEM_SHAPE` text (`code/plan_verification.py:~155-182`); a misworded heading raises `PlanFormatError("<name>:<line>: heading ... is not a verification heading; rename it to ...")` (`plan_format.py:557-569`); Manual Verification errors via `manual_format_message` (`:1001`).
- Exit codes: `check` exits 1 when any of `plan["failures"]`, manual, verification, expected-red, spec-AC or `--final` criteria failure is set, else 0 (`code/plan_check.py:75-76,111`). Warnings never set it. `owner`: prints JSON, exits 1 on `PlanFormatError` after printing it (`:82-86`). Wrong arguments: `sys.exit(USAGE)` (string to stderr, exit 1) (`:81,100,116`). Folder without a plan file: prints the error, exit 1 (`:103-105`).
- Callers of `plan_check.py`: `skills/eng-spec/phases/6-finalize.md:45`, `skills/eng-spec/phases/7-handoff.md:7` (`check --final`), `agents/spec-criteria.md:56`, `skills/code/SKILL.md:37` (`owner`), `CLAUDE.md:26` (`owner`), `lib/plan_format.py:891` (`PLAN_CHECK_OWNER_COMMAND`).
- `plan_verification.verification_format_failure` checks only open phases (`entry["open"]`, `code/plan_verification.py:~147`); a closing phase reports only moving-base diffs; items are judged by `verification_item_problem` (N/A, deferred tags, `SHELL_CODE_PROBLEM`, "no backticked command", "no backticked span starts with a program on PATH"). It never runs a command.

### 3. `coder_packet.split_named_paths` (`code/coder_packet.py:54-60`)

```python
def split_named_paths(phase_text, repo_root):
    existing, new = [], []
    for relative_path in plan_format.named_paths(phase_text, repo_root):
        path = repo_root / relative_path
        bucket = existing if path.exists() else new
        bucket.append(path)
    return existing, new
```

- Input is the whole phase section text (`phase_section_text`, `code/coder_packet.py:196`), not only the `**File**` lines. Paths come from `plan_format.named_paths` (every backticked path in the section; a bare name only when a file at the repo root).
- Existing versus new is decided only by `path.exists()` on the working tree at `repo_root` (git toplevel of the plan's folder, `:189-192`). No plan marking is read.
- Only caller: module-level code at `code/coder_packet.py:199` (`existing_paths, new_paths = split_named_paths(...)`). The module runs at import (no `main`); its `split_named_paths` is not imported elsewhere (searched `claude tests`; only the definition and that call).
- New paths feed `sibling_of` (`:63`) and `imports_outside_directory` (`:138`), and print under "New files the phase names (you create them)" (`:264-265`).
- Tests: `tests/scripts/test_coder_packet.py` (237 lines; script path from `CODER_PACKET_SCRIPT`, `:10`) uses fixture text `Create \`src/orders/new.service.ts\`.` (`:128,148`).
- Other `named_paths` caller: `code/gate_commands.py:509` (`derive_gate_commands`).

### 4. How plans mark new versus existing

- Template: `skills/_shared/plan-format.md:127-135` shows `### Changes Required:` / `#### 1. [Component/File]` / `**File**: \`path/to/file.ts\`` / `**Changes**: ...`, with no new/existing marker. The rule at `plan-format.md:55` says to name every file a phase changes in `**File**:` or `**Files**:`.
- Shapes in real plans under `docs/plans/` (rg over `spec.md`/`plan.md`):
  - Trailing parenthetical on the path: `**File**: \`claude/.claude/scripts/code/fork_children.py\` (new)` (`docs/plans/code-skill-1122/spec.md:116`); `**Files**: \`tests/scripts/test_fork_children.py\` (new; script path from ...)` (`:126`); `**Files**: \`claude/.claude/skills/code/phase-end-block.md\` (new), \`claude/.claude/skills/code/SKILL.md\`` (`:248`); `**File**: \`~/agent-evals/bin/rule_meter_guide.py\` (new)` (`docs/plans/toolkit-scripts-1122/spec.md:502`); `(new)` with a trailing note `— sources the lib in bash:` (`docs/plans/lane-tools-1123/spec.md:155`); `(new, through \`build_changes.py new\`)` (`code-skill-1122/spec.md:131,209,268`).
  - `(create if absent)` (`code-skill-1122/spec.md:126`); `(Phase 3 creates the file)` in a module-docstring remark (`toolkit-scripts-1122/spec.md:148`).
  - Prose in numbered steps and `In:` lists: "New executable `.githooks/change-file-check`", "New `claude/.claude/scripts/code/phase_change_file.py`" (`docs/plans/code-step-scripts-nov25/plan.md:67,76`); "In: a new `review/push_asks.py`" (`docs/plans/push-unruled-asks/plan.md:11`); "New `review/push_asks.py`" (`:24`); "new `skills/refactor/scripts/shape_clones.py`" (`docs/plans/near-clones/plan.md:10`).
  - `**File**:` entries with no marker for existing files (`docs/plans/toolkit-scripts-1122/spec.md:169,195,213`) and for placeholder paths (`docs/changes/notes/<date>-<slug>.md`, `docs/plans/toolkit-rules-nov22/spec.md:269`).
  - A path with no `/` under `**File**:` is a repo-root file (`ruff.toml`, `toolkit-scripts-1122/spec.md:255`).
  - Files outside the repo in `**Files**:` (`~/agent-evals/bin/...`, `toolkit-scripts-1122/spec.md:219`; a scratchpad path, `code-skill-1122/spec.md:131`).
- No code under `claude/.claude/scripts` reads a `(new)` marker or any new/existing word from plan text (searched `plan_format.py`, `expected_red.py`, `gate_commands.py`, `plan_review_shards.py`; the only regex on a `**File**` line is `FILE_ENTRY`, `lib/plan_format.py:42`, which stops at the label).
- Test fixtures: `tests/scripts/test_plan_format.py:56-60` (`- **File**: ...` and `- **Files**: ...` bullet forms, `$id.tsx` and `+page.svelte` paths); `tests/scripts/test_gate_commands.py:440` (`**File**: \`src/routes/+page.svelte\``); `tests/scripts/test_coder_packet.py:128,148` (`Create \`...new.service.ts\``). `tests/scripts/test_plan_format.py:1146-1180` has the real-plan sweep (see 9).

### 5. Automated Verification items in existing plans; negated `! rg`; code that runs them

- Authoring rules: `skills/_shared/plan-format.md:34-56` (three item shapes; `rg`/`grep`/`git grep` item is a ban unless its text says presence; ban wording "no match", "absent", `! rg` wins; wrapped search `test -n "$(git grep ...)"` is judged by exit code).
- Real shapes (rg over `docs/plans`):
  - Negated ban with `!`: `- [ ] **Ban**: \`! rg -q "unchanged_dirty_files" claude/.claude/scripts tests/scripts\` (RED now)` (`docs/plans/code-skill-1122/spec.md:223`); `- [x] **Test-verified**: RF01B is removed from the scenarios — \`! rg -q '"RF01B"' /home/brandon/agent-evals/bin/rule_meter_scenarios.json\`` (`docs/plans/toolkit-prose-1122/spec.md:427`). These are the only two `! rg` lines under `docs/plans` outside the 1129 folder.
  - Un-negated ban worded in the label: `**Ban-verified**: ... (no match holds) — \`rg -q '^\s*\x60{3}json' ...\`` (`toolkit-scripts-1122/spec.md:315,437,464`); `**Presence-verified**: ... \`rg -q ...\`` (`:465,520,595`); `**Line-present**: \`rg -n -U '...' file\` finds the line (presence)` (`toolkit-rules-nov22/spec.md:284`); `- [x] \`rg -n --hidden "put_back_without_index" claude opencode scripts docs/changes/*.md\` (ban: no match)` (`docs/plans/herdr-tools-1122/spec.md:539`); `**Agent-run** ...: \`rg -n 'auto-mode notice' ...\` finds no match.` (`toolkit-rules-nov22/spec.md:466`).
  - Checkbox lines with no command: `- [ ] **Agent-run**: ...` and N/A forms (matched by `DEFERRED_VERIFICATION` / `NO_AUTOMATED_CHECK`, `lib/plan_format.py:511-520`).
- Code that interprets them:
  - Command extraction: `plan_verification.verification_command(line, repo_dir)` (`code/plan_verification.py:106`) and `first_command_span` (`:76`) strip a leading `!` through `criteria_verdict.without_negation` (`lib/criteria_verdict.py:63`, regex `NEGATED_SEARCH` `:50`: `^((?:cd \S+ && )?)!\s+(?=(?:rg|grep|egrep|git grep)\s)`). Returned command has no `!`. Test: `tests/scripts/test_plan_verification.py:96-109`.
  - Verdict rule: `criteria_verdict.is_search_ban(command, line)` (`:76`), `ban_verdict(command, code, output)` (`:96`; exit 1 holds, exit 0 fails with hit rows, pipe form judged by output), `item_verdict` (`:~130`), `ItemVerdict` NamedTuple (`:46`). `BAN_WORDING`/`PRESENCE_WORDING` regexes at `:21-27`.
  - Runner: `tools/criteria_dry_run.py` `dry_run` (`:180`) runs each item's command in `repo_dir` through `script_utils.run_command` with `memory_cap_scope.shell_popen_args`, then calls `item_verdict`; `criteria_in_plan` (`:~170`) builds `Criterion(label, line, command, code_lines, closing_skill)`. It runs against the working tree at `repo_dir`; there is no base-tree option in it.
  - `/code` gate: `code/gate_commands.py:140-155` `listed_commands` takes each phase's commands as the gate's test commands.
  - `plan_check.py check` itself runs no command (see 2).

### 6. How scripts search a repo or base tree; owning modules

- `rg` is invoked by no toolkit script (searched `scripts`, `skills` for `"rg"` calls: only `tools/criteria_dry_run.py:39` `SEARCH_PROGRAMS = {"rg","grep","egrep"}`, which classifies plan commands). Tree searches use git.
- `git grep`: `code/stale_prose.py:329-341` `grep_lines(root, names)` runs `git grep -n -w -I -F --null --no-color -e <name>... -- *<suffix>... :(exclude)docs/plans/`, batches of `NAMES_PER_GREP = 100`, via `git_stdout` (`:98`) with `ok_codes=(0,1)`; `parse_grep_rows` (`:344`).
- Listing and reading trees (`lib/script_utils.py`, 1885 lines): `git_output(cwd, *args, timeout)` (`:357`, None on failure), `repo_root(cwd)` (`:780`), `git_path` (`:691`), `run_command` (`:738`), `run_or_raise` (`:744`), `GitCallError` (`:283`), `untracked_paths` (`:~634`), `repo_file_paths`/`repo_file_paths_or_raise` (`:~643-657`; tracked plus untracked, .gitignore honored, deleted tracked files still listed), `changed_files(directory, base, with_deleted)` (`:~679`), `tracks_path` (`:~627`), `committed_text` (`:~375`), `read_text_lines` (`:~660`), `nearest_file_upward` (`:1832`), `is_executable_file_inside` (`:1864`), `fenced_line_indexes` (`:110`), `backticked_spans` (`:1150`).
- Base-tree reads: `review/full_check.py:389` `existed_at_base(repo, base, path)` (`git ls-tree -r --name-only <base>`, suffix match of path segments); `lib/reviewed_tree.py:159` (`git cat-file blob`); `lib/notes_paths.py:95` (`ls-tree --full-tree --name-only <commit> -- <file>`); `skills/refactor/scripts/refactor_flow.py:570` (`ls-tree -r --name-only -z HEAD -- target`) and `:~190` (`git show <head>:<plan_path>`); `skills/refactor/scripts/flow_common.py:152-158` (`git ls-files -z <flags> --exclude-standard`).
- Base resolution (`lib/merge_free_base.py`, 135 lines): `resolve_base(repo, base, name=None)` (`:55`) returns `BaseResolution(given, commit, used)`; `used` is `base` when an ancestor of HEAD, else `git merge-base HEAD base`; raises `NoMergeBaseError`, `MergeBaseGitError`. `merge_free_base(repo, base)` (`:128`) returns `base` or a commit-tree object folding merged-in parents (raises `MergeConflictError`). `scripts/CLAUDE.md` names these as the owners.
- Added lines and untracked files (`lib/change_added_ranges.py`, 62 lines): `change_added_ranges(repo, base="", detect_renames=False, literal_pathspecs=False, text_only=False, relative=False, no_renames=False)` (`:20`) returns `{path: [(first, last)]}`; untracked files count whole (`WHOLE_FILE`, `:14`). `read_untracked(repo, name)` (`:52`) returns `UntrackedRead(kind, lines)`. `lib/untracked_listing.py` (30 lines): `untracked_files(root, error_type)` (`:18`), `classify_untracked(root, name)` (`:27`).
- Work-tree identity: `lib/reviewed_tree.py` `tree_fingerprint`, `work_tree_fingerprint`; `lib/worktree_snapshot.py` `work_tree_tree(repo)` (`:116`), `status_entries` (`:24`), `take`/`changes_since` (`:134,146`).
- Command parsing/classification: `lib/shell_command.py` (1059 lines): `segment_words(segment)` (`:742`), `shell_code_argument(words)` (`:815`), `split_command_steps(command)` (`:868`), `and_steps(command)` (`:891`). `lib/check_scope.py` (928 lines): `command_check_scope(command, cwd)` (`:608`), `runs_tests` (`:657`), `names_test_runner` (`:811`), `runner_family` (`:839`), `names_test_filter` (`:853`), `is_check` (`:896`). The rg/grep search-command classification is `criteria_verdict.SEARCH_COMMAND` (`lib/criteria_verdict.py:~31`), not in `check_scope`. `plan_verification.hands_a_shell_its_code` (`:99`) uses `shell_command.shell_code_argument`.
- Path classification: `lib/source_paths.py` (140 lines) `is_test_path` (`:50`), `is_runnable_test_file` (`:74`), `SCRIPT_SUFFIXES` (`:11`).

### 7. Importers, references and deleted/renamed symbols

- `code/stale_prose.py` (extract symbols from a diff, find prose naming them): `changed_symbols(diff_files, root, base)` (`:268`) classifies hunks as `removed`, `changed`, `body changed` via `declared_names(line, suffix)` (`:111`), per-language declaration regexes (JS/Java/Kotlin/Rust/Python, `:60-85`), `classify_hunk` (`:243`), `only_moved` (`:177`); `prose_hits` (`:376`) greps names with `git grep` (see 6). It takes a diff from `git diff -U0 REV` parsed by `source_text.parse_unified_diff` (`lib/source_text.py:244`, `FileDiff`/`Hunk` at `:141,148`). It searches comment/prose/yaml/json lines, excludes `docs/plans/`; it does not search code usages.
- `lib/single_caller_census.py` (505 lines): builds an AST index of Python files from `git ls-files` (`_build_index`, `:174`; `Index`, `Reference`, `Definition`, `Call` at `:59-76`; `_Collector` `:107`). References are counted by name across all Python files (module docstring `:1-12`). `census(repo, base="HEAD")` (`:441`), `census_report_lines` (`:474`). Added-lines filter via `_added_ranges` (`:222`). TypeScript files get a note only (`_typescript_notes`, `:233`).
- Importers in the opposite direction: `code/coder_packet.py` `imports_outside_directory(source_file, repo_root)` (`:138`), `resolve_script_import` (`:115`), `resolve_python_import` (`:129`), `alias_targets` (`:87`, package.json `imports` and tsconfig `paths` ending in `*`). It resolves what a file imports; no reverse lookup (who imports a file) exists in that module.
- Removed lines: `lib/change_removal.py` (142 lines) `added_lines`, `lost_lines_by_file`, `removal_blocker` (counts lost added lines, not symbols). `review/review_loop_pass_checks.py` and `review/review_loop_comment_removal.py` read removed lines (file names only checked here).
- Clone/shape: `skills/refactor/scripts/shape_clones.py`, `clone_pairs.py`; `lib/tree_sitter_xml.py` (per `scripts/CLAUDE.md`).
- `expected_red.later_phase_paths(plan_lines, phase_id)` (`lib/expected_red.py:128`) and `plan_phase_paths` (`:150`) are plan-side "which files do later phases name" owners (backticked paths via `section_paths` `:169`, and `file_entry_paths`).
- No module extracts "the symbols a plan Changes Required entry deletes, renames or changes" from plan text (searched `plan_format.py`, `expected_red.py`, `stale_prose.py`).

### 8. plan-reviewer instructions

- Agent file `claude/.claude/agents/plan-reviewer.md` (tools `Bash, Read, Glob, Grep, LSP`, model opus, `:1-7`). Relevant text:
  - Inputs: "Read the dispatched paths (plan, ticket, acceptance criteria when present) from disk. You may read the codebase to check assumed-exists claims." (`:15`)
  - "**Claims about the tree (required).** For every factual assertion the plan makes about the repository as it stands, run the command that settles it and report what it returned... Resolve every `file:line`, rule or phase number, section heading, and cross-document path against the tree as it is now... List the claims first, then settle every independent check in the same turn." (`:19`)
  - Dangling dependencies: "A phase uses a module, function, table, endpoint, flag, or fixture that no earlier phase creates and that does not already exist in the tree." (`:21`)
  - Class findings: "run the command that enumerates every site with it, and report the sites the plan omits on an `Enumerated:` line" (`:30`); "Count classes, never sample them" (`:44`).
  - The agent text names no ban-grep run, no importer sweep and no `rg` command; it names no toolkit script to call.
- Consumers: `skills/eng-spec/phases/6b-review.md:3-` (step 19 dispatch with paths only; 19b shard above 400 lines via `tools/plan_review_shards.py cut`; step 20 rounds and verdict routing; 20b `log-escape`); `claude/.claude/README.md:91`; `scripts/tools/plan_review_shards.py:6` (and `:40-80`: `cut_shards` uses `plan_format.phase_spans` and `file_entry_paths` to name other-extract phases' files); `docs/rule-anchors.md:41-47` (row per agent section); port at `opencode/.config/opencode/agents/plan-reviewer.md`.
- Also in `docs/changes/notes/2026-09-12-the-plan-reviewer-now-batches-its-tree-checks-it.md`, `...2026-10-12-plan-reviewer-a-new-finding-class-a-class-scoped.md` (change notes about the agent text, not read in full here).

### 9. Test patterns for `plan_check.py`

- Files: `tests/scripts/test_plan_check.py` (454 lines), `tests/scripts/test_plan_format.py` (1776), `tests/scripts/test_plan_verification.py` (111), `tests/scripts/test_expected_red.py`, `tests/scripts/test_coder_packet.py` (237), `tests/scripts/test_plan_finalization_checks.py`, `tests/scripts/test_spec_ac_check.py` (AC rows of `check`; `test_plan_check.py:2`). Others mentioning plan_check: `test_verify_prep_shared_rules.py`, `test_verify_prep_queue_ticket.py`, `test_toml_file.py`, `test_queue_ticket.py`, `test_guidance_rules.py`, `test_lint_script.py`.
- Script path: `tests/scripts/toolkit_paths.py` (128 lines) gives `CODE_DIR`, `LIB_DIR`; `test_plan_check.py:15` sets `PLAN_CHECK = toolkit_paths.CODE_DIR / "plan_check.py"`. Other tests read the path from an env var defaulting to the tree copy (`test_plan_format.py:12-14` `PLAN_FORMAT_SCRIPT`; `test_coder_packet.py:10` `CODER_PACKET_SCRIPT`). `toolkit_paths.script_in(scripts_root, name)` (`toolkit_paths.py:~80`) finds a script in any folder.
- Fixtures in `test_plan_check.py`:
  - `PLAN` constant (`:17-18`): Phase Status with two entries and one section.
  - `PlanCheckCliTest.setUp` (`:21-26`): temp folder with `spec.md`; `run_plan_check(*args, env=None)` (`:28`) runs `sys.executable PLAN_CHECK ...` with `cwd=self.folder`, `capture_output=True`.
  - `queue_home(author)`: temp `$HOME` with `agent-evals/queue/item.md` for owner tests.
  - `phase_plan(first_mark, second_mark, first_items, second_items, extra)` (`:~326`): builds a two-phase plan text.
  - `PlanCheckVerdictTest.setUp` (`:366-372`): `git init -q` temp repo with `backend/` and a `CLAUDE.md` holding ``Quality check: `npm run lint && npx vitest run` ``; `check(text, cwd=None)` writes `spec.md` and runs the script.
  - Spec AC tests import `plan_check` directly (`:~230`, `sys.path.insert(0, CODE_DIR)`), calling `plan_check.spec_ac_rows`.
- Assertions: return code, exact stdout (`(0, "")` for a clean plan), `assertIn` on `f"{self.plan}:<line>: <kind>: ..."` rows (`:~189-200`, `:~320-328`).
- `REAL_PLANS` sweep: `toolkit_paths.REAL_PLANS_ENABLED = os.environ.get("REAL_PLANS") == "1"` (`toolkit_paths.py:74`), skip text at `:75`. `tests/scripts/test_plan_format.py:1146-1200` `RealPlansTest` (`skipUnless`) globs `~/dev/*/docs/{plans,eng-specs}/**/*.md` and `~/dev/*/docs/plans/*/spec.md`, runs `manual_verification`, `plan_ac_quotes`, and `parse_plan` moved-phase checks, printing `parsed N of M real plan files ...` to stderr. `RealPlansOptInTest` (`:~1200-1230`) runs that class in a subprocess with a temp `HOME` holding a broken plan and checks default skip versus `REAL_PLANS=1` failure. `tests/test_verify_branch_script.py:2182` has another sweep. `tests/run.sh:6` documents the flag. No sweep calls `plan_check.py check`.
- Runner rule (`docs/toolkit-script-rules.md`): run changed test files through `python3 tests/parallel_tests.py <file>`; lint via `bash tests/lint.sh <files>` (`ruff.toml` `max-complexity = 10`, `tests/lint.sh` C901 gate).

### 10. Error handling, sizes and structure

- Error handling in `plan_check.py`: `PlanFormatError` from `plan_file_of` and from `plan_criteria_owner` is printed to stdout and exits 1 (`:101-105`, `:82-86`); `spec_ac_rows` catches it for a standing ruling line (`:51-54`). `check_plan` has no try block around `manual_format_failure`/`verification_format_failure` (those catch `PlanFormatError` internally: `plan_format.py:1007-1013`, `plan_verification.py:~149-154`). `plan_file.read_text()` (`:108`) is not wrapped; an unreadable file raises a traceback. Header/usage errors go to stderr (`sys.exit(USAGE)`); check rows go to stdout.
- Sizes: `code/plan_check.py` 117; `code/plan_verification.py` 182; `code/coder_packet.py` 276; `code/gate_commands.py` (not counted here); `lib/plan_format.py` 1851; `lib/expected_red.py` 176; `lib/criteria_verdict.py` (not counted; rows up to line ~230); `lib/check_scope.py` 928; `lib/shell_command.py` 1059; `lib/merge_free_base.py` 135; `lib/change_added_ranges.py` 62; `lib/untracked_listing.py` 30; `lib/script_utils.py` 1885; `lib/source_text.py` 644; `lib/source_paths.py` 140; `lib/single_caller_census.py` 505; `code/stale_prose.py` ~510; `tools/plan_review_shards.py` (size not counted).
- Structure: `plan_check.py` holds the verb dispatch and the `check_plan` orchestration, importing `expected_red`, `full_check` (from `review/`), `plan_format`, `script_utils`, `standing_rulings`, `plan_verification` (`:23-27`). Sibling `sys.path` lines: `("code","lib","review")` (`:21`). `plan_format.py` is split by concern inside one file (phase spans, status, manual verification, automated verification, gate env, plan impact, AC cross-refs, criteria files, ticket/queue owner, plan file lookup).
- `docs/toolkit-script-rules.md` (Size): "Do not add a verb, a route or a state field to a script over 1000 lines. First split it by concern, or cut it." `plan_format.py` (1851) and `script_utils.py` (1885) and `shell_command.py` (1059) are over that line count.

## Dormant scaffolding

- `plan_format.MID_EDIT_KINDS` (`lib/plan_format.py:54`): defined; used in this pass-through only by name search — not traced further.
- `plan_format.SAME_AS_PHASE` (`:46`) and `cited_phases` (`:703`) are read by `coder_packet.py:232` only (via `cited_phases`).
- `plan_format.required_structure` (`:235`) has one production caller: `skills/refactor/scripts/refactor_flow.py:193`.
- `plan_format.file_entry_paths` (`:200`) production callers: `required_structure` (`:241`), `expected_red.py:140`, `tools/plan_review_shards.py:63`. `coder_packet.split_named_paths` does not use it.
- `coder_packet.split_named_paths` is called once at module level (`code/coder_packet.py:199`); the module has no `main()`, so a test imports nothing from it and runs it as a subprocess (`tests/scripts/test_coder_packet.py:10`).
- `criteria_verdict.without_negation` is used by `plan_verification` and `criteria_verdict` only (`lib/criteria_verdict.py:63,81`; `code/plan_verification.py:13,78,84`).

## Code References

- `code/plan_check.py:58-76` — `check_plan`, the ordered checks and the exit decision.
- `code/plan_check.py:90-111` — `main`, verb dispatch, exit codes.
- `code/plan_verification.py:76-110` — `first_command_span`, `hands_a_shell_its_code`, `verification_command`.
- `code/plan_verification.py:115-182` — `verification_item_problem`, `phase_verification_rows`, `verification_format_failure`.
- `code/coder_packet.py:54-60` — `split_named_paths`; `:199` its only call.
- `lib/plan_format.py:40-47` — `PATH_IN_BACKTICKS`, `FILE_ENTRY`, `PHASE_HEADING`.
- `lib/plan_format.py:138,180,186,200,235,247,341,729` — spans, section, named paths, file entries, structure, status, parse.
- `lib/plan_format.py:495-616` — Automated Verification readers and tag predicates.
- `lib/criteria_verdict.py:50,63,76,100` — `NEGATED_SEARCH`, `without_negation`, `is_search_ban`, `ban_verdict`.
- `tools/criteria_dry_run.py:170-215` — `criteria_in_plan` and `dry_run` (runs items in the working tree).
- `code/stale_prose.py:268,329` — `changed_symbols`, `grep_lines`.
- `lib/single_caller_census.py:174,441` — name-reference index, `census`.
- `lib/merge_free_base.py:55,128` — `resolve_base`, `merge_free_base`.
- `lib/change_added_ranges.py:20,52` — `change_added_ranges`, `read_untracked`.
- `claude/.claude/agents/plan-reviewer.md:15-44` — reviewer inputs and finding classes.
- `claude/.claude/skills/eng-spec/phases/6b-review.md:3` — dispatch with paths only.
- `claude/.claude/skills/_shared/plan-format.md:34-56,127-135` — authoring rules for verification items and `**File**` entries.
- `tests/scripts/test_plan_check.py:15-33,366-372` — script path and fixtures.
- `tests/scripts/toolkit_paths.py:72-75` — `REAL_PLANS_ENABLED`.
- `tests/scripts/test_plan_format.py:1146-1230` — real-plan sweep.

## Patterns Found

- Failure rows are `name:line: <kind>: <detail>` strings, built from failure dicts `{"line","kind","detail"}`; `PlanFormatError` messages start `name:line:`.
- Format readers return `(items, failures)` or a dict with `failures`; callers print and aggregate into one boolean exit.
- Write-time checks take `plan_lines` (list of strings) plus the plan's name; the repo comes from `script_utils.repo_root(os.getcwd())`.
- Backticked-path discovery is regex-based (`PATH_IN_BACKTICKS`), with fenced-block skipping through `script_utils.fenced_line_indexes`.
- Git reads go through `script_utils.git_output` (None on failure); some modules wrap raising variants (`repo_file_paths_or_raise`, `run_or_raise`).
- Plans mark new files by a trailing `(new)` or `(new; ...)` on the `**File**`/`**Files**` line, or by prose ("New", "a new"); existing files carry no marker.
- Tests call scripts as subprocesses through a path env var or `toolkit_paths`, build temp folders, and assert stdout rows and exit codes; real-plan sweeps are opt-in by `REAL_PLANS=1`.
- Ban/presence of an `rg` item is read by one function (`is_search_ban`) from backticked text plus the item's own wording.

## Reuse Inventory

- `plan_format.phase_spans(lines) → (spans, failures)` — `lib/plan_format.py:138` — every phase section.
- `plan_format.phase_section(lines, phase_id) → dict|None` — `:180`.
- `plan_format.phase_text(plan_lines, number) → str|None` — `:734`.
- `plan_format.phase_line_range(plan_lines, number) → (first, last)|None` — `:742`.
- `plan_format.named_paths(text, repo_dir) → [str]` — `:186` — backticked paths, bare names only when at repo root.
- `plan_format.file_entry_paths(plan_lines, section) → set[str]` — `:200` — `**File(s)**` paths.
- `plan_format.required_structure(plan_lines) → {"files","deviations"}` — `:235`.
- `plan_format.parse_plan(lines, closing_skill) → dict` and `parse_plan_with_closing_phases(plan_lines)` — `:341`, `:729`.
- `plan_format.phase_status_entries(lines, closing_skill) → (entries, failures)` — `:247`.
- `plan_format.automated_verification_rows(lines, name, first_line, strict) → [(index, line)]` — `:523`.
- `plan_format.verification_list_items(...)` — `:571`; `plain_verification_item_warnings` — `:535`.
- `plan_format.runs_no_command(line)`, `deferred_verification_tag(line)`, `automated_item_text(line)`, `moving_base_diff(line)` — `:616,610,605,600`.
- `plan_format.plan_failure_rows(plan, plan_name) → [str]` — `:997`.
- `plan_format.manual_verification(text, name)`, `manual_format_failure(plan_lines, plan_name)` — `:455`, `:1007`.
- `plan_format.plan_file_of(plan_path) → Path` / `find_plan_in_dir` — `:1723`, `:1710`.
- `plan_format.PlanFormatError`, `PATH_IN_BACKTICKS`, `FILE_ENTRY`, `PHASE_HEADING`, `AUTOMATED_HEADING` — `:108,40,42,47,495`.
- `plan_verification.verification_command(line, repo_dir=None) → str|None` — `code/plan_verification.py:106`.
- `plan_verification.verification_item_problem(line, repo_dir) → str|None` — `:115`.
- `plan_verification.verification_format_failure(plan_lines, plan_name, repo_dir, entries) → str|None`.
- `criteria_verdict.without_negation(span)`, `without_leading_cd_and_env(command)`, `is_search_ban(command, line)`, `ban_verdict(command, code, output)`, `item_verdict(command, line, code, output) → ItemVerdict` — `lib/criteria_verdict.py:63,68,76,100,~130`.
- `expected_red.failure_rows(plan_lines, quality_check, plan_name)`, `later_phase_paths`, `plan_phase_paths`, `section_paths` — `lib/expected_red.py:82,128,150,169`.
- `coder_packet.split_named_paths(phase_text, repo_root) → (existing, new)` — `code/coder_packet.py:54` (module runs on import).
- `script_utils.git_output(cwd, *args, timeout=None) → str|None`, `repo_root(cwd)`, `git_path(cwd, name)`, `run_command(command, cwd, stdin, timeout, env)`, `run_or_raise(...)`, `GitCallError` — `lib/script_utils.py:357,780,691,738,744,283`.
- `script_utils.repo_file_paths(directory)`, `repo_file_paths_or_raise`, `untracked_paths`, `changed_files(directory, base, with_deleted)`, `tracks_path(folder, word)`, `committed_text(file_path)`, `read_text_lines(path)` — `lib/script_utils.py:~627-690`.
- `script_utils.fenced_line_indexes(lines)`, `backticked_spans(line)`, `heading_section_indexes(lines, heading_text)`, `top_level_sections(lines)`, `nearest_file_upward`, `is_executable_file_inside`, `help_requested` — `lib/script_utils.py:110,1150,229,255,1832,1864,201`.
- `full_check.existed_at_base(repo, base, path) → bool` — `review/full_check.py:389`.
- `merge_free_base.resolve_base(repo, base, name=None)`, `merge_free_base(repo, base)` — `lib/merge_free_base.py:55,128`.
- `change_added_ranges.change_added_ranges(repo, base="", ...)`, `read_untracked(repo, name)` — `lib/change_added_ranges.py:20,52`; `untracked_listing.untracked_files(root, error_type)`, `classify_untracked(root, name)` — `lib/untracked_listing.py:18,27`.
- `reviewed_tree.tree_fingerprint`, `work_tree_fingerprint`; `worktree_snapshot.work_tree_tree(repo)` — `lib/worktree_snapshot.py:116`.
- `shell_command.segment_words(segment)`, `shell_code_argument(words)`, `split_command_steps(command)`, `and_steps(command)` — `lib/shell_command.py:742,815,868,891`.
- `check_scope.command_check_scope(command, cwd)`, `runs_tests`, `names_test_runner`, `runner_family`, `names_test_filter`, `is_check` — `lib/check_scope.py:608,657,811,839,853,896`.
- `source_paths.is_test_path(path)`, `is_runnable_test_file(path, ...)`, `SCRIPT_SUFFIXES` — `lib/source_paths.py:50,74,11`.
- `source_text.parse_unified_diff(text) → [FileDiff]`, `FileDiff`, `Hunk` — `lib/source_text.py:244,148,141`.
- `stale_prose.changed_symbols(diff_files, root, base)`, `declared_names(line, suffix)`, `grep_lines(root, names)` — `code/stale_prose.py:268,111,329`.
- `single_caller_census.census(repo, base)`, `census_report_lines(repo, base, paths)` — `lib/single_caller_census.py:441,474`.
- `coder_packet.imports_outside_directory(source_file, repo_root)`, `resolve_script_import`, `resolve_python_import`, `alias_targets` — `code/coder_packet.py:138,115,129,87`.
- `criteria_dry_run.criteria_in_plan(lines, repo_dir)`, `dry_run(plan_path, repo_dir, skipped, timeout)` — `tools/criteria_dry_run.py:160,180`.
- Tests: `toolkit_paths.CODE_DIR`, `LIB_DIR`, `script_in(...)`, `REAL_PLANS_ENABLED`, `REAL_PLANS_SKIP_REASON` — `tests/scripts/toolkit_paths.py`; `phase_plan(...)`, `PlanCheckCliTest.run_plan_check`, `PlanCheckVerdictTest.check` — `tests/scripts/test_plan_check.py`.
