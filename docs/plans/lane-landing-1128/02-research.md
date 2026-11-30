---
date: 2026-11-28
git_commit: f702062271f57183d37b1b9d305ef37122fd49e3
branch: feature/auto-merge-gate
topic: Landing a lane branch on master - land_lane.py, receipts, verify-branch context, change files, rule checks, push gates, protected files, pull_keep_index, conventions, tests, approval rules
tags: [land_lane, suite_receipt, full_check_receipt, verify-branch, change-file, rule-anchors, git-discipline-gate, pull_keep_index, toolkit-conventions, tests]
status: complete
---

# Research: Landing a lane branch on master

## Findings

### 1. What `land_lane.py` does today

File: `claude/.claude/scripts/tools/land_lane.py` (287 lines). Docstring steps 0-7 at lines 1-26.

- Arguments (`read_land_lane_arguments`, 249-255): positional `lane`; `--main` default `~/dotfiles` (`DEFAULT_MAIN`, 45); `--base` default `master`; `--remote` default `origin`. `--help` prints the docstring, exit 0 (259-261). Bad arguments print the docstring to stderr, exit 2 (264-266).
- `main` (258-283) resolves lane and main paths, builds `rerun: python3 <script> <lane> --main ... --base ... --remote ...` via `shlex.join` (270-271), calls `land`, then runs `pull_keep_index.py <main>` and returns its exit code (282-283).
- `land` (237-246) loops `MAX_ATTEMPTS = 3` (43) over `land_once`; a `PushRejectedError` retries; after three, `LandError("<remote>/<base> moved during all 3 attempts (...)")`. Success prints `land_lane: <outcome>; pushed <sha7> to <remote>/<base>` (246).
- `land_once` (220-234), in order:
  1. `stop_on_dirty_lane` (182-187): any entry from `worktree_snapshot.status_entries(strict=True)` stops with "has uncommitted changes".
  2. `stop_unless_main_has_base` (190-196): main's branch must equal base; detached HEAD or another branch stops.
  3. `git fetch <remote>` in lane (225).
  4. `preflight(main, lane HEAD, remote_base)` (88-102): uses `suite_receipt.dirty_merge_paths`; overlap with main's dirty/untracked files stops with "has local changes to files this pull brings in".
  5. `merge_if_behind` (156-161): `script_utils.is_ancestor(lane, remote_base, "HEAD")` else `merge_base_into_lane` (105-118): `git merge --no-edit`; on a conflict lists files, `git merge --abort`, `LandError`; a failure with no conflict is a `LandError` saying nothing was aborted.
  6. `read_lane_state` (199-200) records `LaneState(head, branch)` (60-63).
  7. `test_or_skip` (148-153): `receipt_covers_tree` (121-129) calls `suite_receipt.check(lane, "HEAD", remote_base)`; code `EXIT_SKIP` skips ("suite skipped on receipt"), else `run_suite` (132-145) runs `bash tests/run.sh` (`SUITE_COMMAND`, 44) through `memory_cap_scope.shell_popen_args`, log in a temp file; non-zero exit prints the last 20 lines (`LOG_TAIL_LINES`, 46) and raises `LandError` "the suite failed (exit N); nothing was pushed".
  8. Recheck: `stop_unless_main_has_base`, `preflight(main, vouched.head)`, `stop_if_lane_moved` (203-211: head or branch changed since step 6, then `stop_on_dirty_lane`).
  9. `push_lane` (164-171): `git push <remote> <commit>:<base>`; stderr containing `REJECTED_WORDS` (49: "non-fast-forward", "fetch first", "[rejected]") raises `PushRejectedError`; any other failure is a `LandError` "the push of ... failed".
- Exit codes of `main`: 0 help; 2 bad arguments; 1 on `GitStepError` (prints `land_lane: <msg>; inspect with git -C <lane> status and git -C <main> status` then `rerun: ...`, 274-277) or `LandError` (prints message then `rerun:`, 278-281); otherwise `pull_keep_index.py`'s exit code.
- Exception classes: `LandError` 52, `GitStepError(LandError)` 56, `PushRejectedError(Exception)` 66.
- Receipts it touches: reads the suite receipt only (`suite_receipt.check`, 124); a `ReceiptRowError` becomes a `LandError` "repair or remove that row" (125-126); other `ReceiptError` becomes `GitStepError` (127-128). It writes no receipt of its own; `tests/run.sh` writes them.
- Stop reasons (distinct messages): dirty lane; main not on base (branch or detached); preflight overlap; merge conflict (aborted); merge failure without conflict; corrupt receipt row; git step failure; suite failure; lane moved during suite; push failure; remote moved in all three attempts.
- Imports: `memory_cap_scope`, `script_utils`, `suite_receipt`, `worktree_snapshot` (38-41). Uses `script_utils.run_or_raise` (72), `is_ancestor` (158), `current_branch` (176), `GitCallError` (84), `help_requested` (259).
- Owner line: `claude/.claude/scripts/CLAUDE.md:38`.

### 2. Full-check result, receipts, and how a caller learns the suite passed

Two separate receipt systems.

**Suite receipt** (`tools/suite_receipt.py`, 255 lines):
- Store: `suite-receipts.jsonl` in the repo's git common dir (`RECEIPTS_FILE` 44, `suite_receipts_file` 93-96), shared by all worktrees.
- Row keys written by `command_record` (108-127): `tree`, `head`, `ts`, `exit`, `scope`, `tests`, `failed`. `REQUIRED_ROW_KEYS = ("exit","failed","tests")` (46).
- Verbs (`main` 231-251): `tree` prints `work_tree_hash` (73-84, temp index; ignored files left out); `record` (refuses with exit 2 if the tree changed during the run, 109-111, or the summary is unreadable, 99-105); `check`; `dirty`.
- `is_green(row)` (157-159): `exit == 0 and failed == 0 and tests > 0`.
- `check(repo, branch, base)` (162-175) returns `(code, message)`: `EXIT_RERUN` (1) if base is not an ancestor of branch (165), or no row for the branch's tree (169-170), or the latest row for the tree is not green (171-173); otherwise `EXIT_SKIP` (0). `latest_suite_receipt` (137-154) raises `ReceiptRowError` for a non-JSON row or one missing required keys. Exit 2 (`EXIT_FAILED`) for `ReceiptError`, message on stderr (247-249). Exit codes at 47-50: 0, 1, 2, 3 (`EXIT_DIRTY`).
- Writer: `tests/run.sh` calls `suite_receipt.py tree` before the run and `suite_receipt.py record ... --exit "$runStatus" --scope "$scope" --summary "$runTmp/suite-summary.json"` after; a failed receipt write only warns. Scope is `markdown-only` or `full` (from `tests/changed_scope.py`).
- Caller guidance: `/home/brandon/dotfiles-auto-merge-gate/CLAUDE.md:78` ("run `python3 claude/.claude/scripts/tools/suite_receipt.py check . <branch>`: on exit 0 ... merge without a rerun; on exit 1 follow the reason"). `land_lane.py:124` calls `suite_receipt.check` in process.

**Full-check receipt** (`lib/full_check_receipt.py`, 199 lines; writer `review/full_check.py`, 949 lines):
- Store: `RECEIPTS_GIT_PATH = "full-check/receipts.jsonl"` (39), per work tree (git-path), row kinds `STARTED`, `STEP`, `FINISHED` (40); writers `write_started_row` 106, `write_step_row` 115, `write_finished_row` 121.
- Readers: `latest_receipt` 145, `receipt_problem` 187, `valid_receipt` 193. Valid when the latest started run has a finished satisfied row, no test step has scope targeted (an overridden source passes), and the current notes-free tree equals the receipt's tree (`notes_free_tree` 61).
- Result constants in `review/full_check.py:124-139`: `PASSED`, `UNVERIFIED`, `CHECK_ONLY_PASSED`, `FAILED_EXIT_ZERO`, `ENVIRONMENT_GAP_PREFIX`, `NOT_RUN_CI`, `NOT_RUN_TIMEOUT`, `NOT_RUN_CALLER_CI_PREFIX`, `SETUP_FAULT`, `NOT_RUN_NO_CHECK`. Predicates `is_failure` 811, `is_unverified` 815, `is_not_run` 819, `is_environment_gap_result` 834, `is_setup_fault_result` 838. `main` at 912: exit 0, 1 (check failed or setup fault), 2 (usage).
- Production readers of the full-check receipt: `review/capped_review.py:34` (`valid_receipt`), `review/verify_common.py:240` (`latest_receipt`, via `full_check_state` 236), `lib/loop_transcript.py:576` (`receipt_problem`).
- Owner lines: `claude/.claude/scripts/CLAUDE.md:17-18`.
- `land_lane.py` and `suite_receipt.py` do not read the full-check receipt; `full_check_receipt.py` does not read `suite-receipts.jsonl`.

### 3. How `/verify-branch` records that it is done

- Saved context: JSON at `$VERIFY_STATE_DIR` or `~/.claude/state/verify-branch/<repo>-<branch>.json` (`context_path`, `review/verify_common.py:246`; `STATE_ROOT` 16); `save_context` 251, `load_context` 256, `context_fingerprint` 262.
- Keys: `REVIEW_LOGGED_TREE = "reviewLoggedTree"` (23), `REVIEW_ASKS = "reviewAsks"` (24), `REVIEW_ASKS_RULED_TREE = "reviewAsksRuledTree"` (21).
- Writers in `review/verify-log`: `log_review` sets `context[vc.REVIEW_LOGGED_TREE] = fingerprint` (281), sets `REVIEW_ASKS`, pops `REVIEW_ASKS_RULED_TREE` (284), saves context, calls `reviewed_tree.record_reviewed`; `--asks-ruled` sets `REVIEW_ASKS_RULED_TREE = context["fingerprint"]` (460). Readers inside verify-log: 232, 256, 396 (`context.get(vc.REVIEW_LOGGED_TREE)`). `verify-prep` writes the context (`"fullCheck": vc.full_check_state(top)`).
- `branch_review_covers(repo_dir, timeout=None)` (`verify_common.py:277`) returns `BranchCredit(covers, problem)` (NamedTuple at 270): covers when the context's `top` matches the checkout, `reviewLoggedTree` equals the current fingerprint, and `reviewAsks` is empty or `reviewAsksRuledTree` equals the logged tree.
- Owner line: `claude/.claude/scripts/CLAUDE.md:19`.
- Callers of `branch_review_covers`: only `tests/scripts/test_verify_branch_script.py` (639, 683) plus its definition; no production caller (rg over `-t py`).
- `claude/.claude/orchestration.md:33`: hand a push or merge line for main only after the branch reports /verify-branch done.

### 4. Change files

- A change file is `docs/changes/notes/YYYY-MM-DD-<slug>.md` (1307 notes at the time of reading) with frontmatter `type: "Change"`, `change_type`, `title`, `description`, `generated {by, at}`, `seq`, `kind`, `components`, `evidence`, `watches`, `test`, `asked`, `proof`, `unmeasured`, `impact {metric, before, after, unit, finding}`, and body sections `## Change`, `## Evidence`, `## Result`, `## Watch`, `## Back-out` (`SECTIONS` at `~/agent-evals/bin/build_changes.py:221`). Example: `docs/changes/notes/2026-11-27-the-comment-gate-passes-three-comment-lines-with-a.md`.
- Generated pages in `docs/changes/`: `index.md`, `changelog.md`, `what-worked.md`, `ruled-out.md`, `in-progress.md`, `fixes-by-script.md`.
- Kind rules (docstring of `~/agent-evals/bin/build_changes.py`, lines 1-140): before 2026-10-25 kind is `fix` or `behavior`; from `PROOF_REQUIRED_FROM` (2026-10-25) one of `fix` (needs `test` path::name), `user-rule` (needs `asked`), `structured` or `open` (need `proof` stems with a finding whose `task_class` equals the kind and `runs_per_arm` at the floor, 8 structured, 32 open); `behavior` refused. `kind` required for dates 2026-10-24 and later. A behavior change needs `watches` or `unmeasured`.
- Readers/checkers:
  - `.githooks/change-file-check` (bash, reads `git diff --name-status -z` on stdin): toolkit pattern `^claude/\.claude/(agents|skills|commands|hooks|scripts)/|^claude/\.claude/CLAUDE\.md$`; change-file pattern `^docs/changes/notes/20[^/]*\.md$` status A or M; exit 1 refusal (text points to `build_changes.py new "<title>" --by claude-code/<model id>`), exit 2 malformed stream.
  - `.githooks/pre-commit`: runs `change-file-check`, `~/agent-evals/bin/toolkit_drift.py` on the staged export, then `python3 $build_changes --check --root docs/changes`; override env `AGENT_EVALS_DIR`.
  - `~/agent-evals/bin/build_changes.py` (`new`, `--check`, page build).
  - Tests: `tests/scripts/test_phase_change_file.py`, `tests/scripts/test_pre_commit_hook.py` (filenames seen; contents not read).

### 5. Rule-meter counts and the rule-anchor check

- Rule-meter counts in a Result section: stated as a requirement in `claude/.claude/skills/_shared/lane-brief.md:35-36` ("needs rule-meter runs before it is committed: `~/agent-evals/bin/rule_meter.py run-all --rule <id>`. Put the per-arm counts in the change file's Result."). No dotfiles script parses counts out of a Result section; `build_changes.py` treats each section as text (a dash if empty).
- `~/agent-evals/bin/rule_meter.py` (3201 lines): subcommands `run`, `run-all`, `summary`; outcomes COMPLIED, VIOLATED, NO_TEST, NO_CHANGE, ERROR; `main` at 3145; errors by `sys.exit("rule_meter: ...")`; results under `~/dev/evals/rulemeter1/`; rule texts in `rule_meter_scenarios.json`.
- `~/agent-evals/bin/toolkit_drift.py` (155 lines): checks live rule-meter scenario rule text appears exactly once in its source file, and skill folders match `bin/toolkit_skills.txt`; exit 0 no new drift, 1 otherwise, one line per problem on stderr prefixed `toolkit_drift: `.
- Rule-anchor check: `claude/.claude/scripts/tools/rule-anchors.sh` (61 lines): verbs `list <file>...` (prints hash, file, heading) and `check`; sidecar `docs/rule-anchors.md` (or `$RULE_ANCHORS`), table `| hash | file | section | evidence | reason |`; hash = first 8 chars of sha256 of the whitespace-collapsed heading block; `check` exits 1 if sidecar missing and on MISSING FILE, UNANCHORED, STALE lines; other verbs print usage, exit 2. Evidence kinds listed in the sidecar include `rule meter`.
- Callers: `claude/.claude/scripts/tools/claude-doctor.sh:216-224` ("4e. rule anchors"); `tests/scripts/test_rule_anchors.py` (env `RULE_ANCHORS_SCRIPT`, runs `bash rule-anchors.sh check` and expects exit 0 and empty output; skips when awk lacks regex intervals); `lane-brief.md:37` (`rule-anchors.sh list <file>` then `check`).

### 6. How the gates decide on a push to master or merge into master

- `gates/git_discipline_gate.py` (653 lines; docstring rules 1-12 at 1-45; fail-closed, `main` at 636; `CLAUDE_SKIP_HOOKS` skips):
  - Rule 6 `check_coder_index` (367): reads `agent_type` from the hook payload and matches `script_utils.CODERS`; coders are denied `merge`, `commit`, `reset` etc.
  - Rule 7 `check_destructive` (602) via `git_destructive_calls.destructive_reason`: a forced push, or a push naming main or master, is denied in a main checkout; a linked worktree passes (`is_linked_worktree`). `PROTECTED_BRANCHES = {"main","master"}` at `lib/git_subcommand_options.py:8`; `is_force_push` 49, `refspec_names_protected_branch` 65, `names_protected_branch` 77 in `lib/git_destructive_calls.py`.
  - Rules 4-5 `check_branch` (620): a commit on a protected branch is denied unless the repo's CLAUDE.md contains "direct-edit repo" (`is_direct_edit_repo` 356).
  - Rule 8 `check_push_reviewed` (587): uses `reviewed_tree.push_review_state`.
  - Rule 12 `check_land_lane` (435): denies any command where `land_lane_calls.runs_land_lane(command)` (`lib/land_lane_calls.py:97`) is true; message begins `[git-discipline-gate] land_lane.py pushes to master`, saying only the user runs it as a `!` line. Tests: `tests/scripts/test_git_discipline_gate.py:1231-1281` (`LandLaneGateTest`).
  - No rule in the gate targets `git merge` into master for a non-coder.
- `bash-safety-gate.sh` (565 lines): `[git_force_push]` block at 346-348; `[git_push_main]` at 352-355 ("Pushing directly to main/master is not allowed"); `[git_no_verify]` after; the tag prefixes are handled at line 74. `settings.json:147-152` `permissions.deny` includes `Bash(gh pr create:*)` and `Bash(gh pr merge:*)`.
- `write-edit-safety-gate.sh` (195 lines): path-based only; does not inspect git operations.
- Caller identity: the only identity read is `agent_type` from the hook payload (rule 6, coders). Rule 7's test is main checkout versus linked worktree, not who calls.

### 7. Protected files

- `write-edit-safety-gate.sh`: fail-closed trap, `CLAUDE_SKIP_HOOKS` skip; blocks shell profiles, `~/.ssh`, `~/.gitconfig`, cloud credential dirs, `~/.gnupg`; `~/.claude/settings.json` at 146-151 (`[claude_global_settings]`); `~/.claude/scripts/*` and `~/.claude/hooks/*` at 153-156; project `.claude/settings(.local).json` at 188-189; regex at 177 covers `.env`, `.mcp.json`, `settings.json`, `.git/hooks/`. CLAUDE.md and orchestration.md are not named in it.
- `bash-safety-gate.sh:484-495`: `sed -i`, `tee` and scripted writes to protected paths.
- Rules: `lane-brief.md:38` ("Never edit `settings.json`, any CLAUDE.md or `orchestration.md`. Send the proposed line to `<orchestrator>`."); `claude/.claude/CLAUDE.md` Messages section ("A go-ahead never covers master, `settings.json`, a CLAUDE.md file, or a step a hook denied"; owner-line exception for `claude/.claude/scripts/CLAUDE.md`).
- Lists and helpers: `lib/notes_paths.py` with `.claude/notes-paths` (Markdown paths a commit ships without /review, read from HEAD); `lib/owner_lines.py` (`SCRIPTS_CLAUDE_MD`, `OWNER_LINE`, `owner_line_indexes`, `owner_lines_only`); `lib/protected_lines.py`; `lib/signoff_lines.py`; `lib/standing_rulings.py`; `review/review_loop_signoffs.py`.
- `gates/claudemd_linecount.py`: PostToolUse warning when a CLAUDE.md exceeds 150 lines; always exit 0.
- `docs/glossary.md:143-145`: "approval-only file".

### 8. `pull_keep_index.py` and the push step

- `tools/pull_keep_index.py` (858 lines): `pull_keep_index.py <repo>`, `--put-back <saved> <repo>`, `--help`. Runs `git pull --rebase=merges` with local changes saved as a stash commit under `refs/pull-keep-index/<UTC stamp>-<8 chars>`, restores them with staged files staged; routes for shared clones, no upstream, rewritten branch, built-page driver; a lock (`LOCK_SECONDS_VARIABLE`); exit 0 on success, else 1 via `sys.exit` with a message and recovery.
- Callers outside tests: `land_lane.py:22,47,282`; `claude/.claude/CLAUDE.md:9`; `claude/.claude/skills/_shared/lane-brief.md:52`; `gates/git_discipline_gate.py:385` (message); `lib/dirty_writers.py` (docstring).
- The push step in `land_lane.py`: `push_lane` (164) then `pull_keep_index.py` (282) in `main`.
- `scripts/.local/bin/herdr-lane-resume` `--close <name|path>`: closes the lane workspace, removes the lane entry, runs `herdr-worktree-prune --apply` in the main checkout, exits with that exit code; refuses a working claude agent, the main checkout, several linked worktrees of a name, and any tree `herdr-worktree-prune --check` would keep. It does not call `suite_receipt.py`, `land_lane.py` or `pull_keep_index.py`.
- `orchestration.md:33,37,44`: push/merge line only after /verify-branch done; close a lane with `herdr-lane-resume --close` after its branch merges; never run `gh stack` commands.
- `review/handback.py`: no push or merge flow.
- `suite_receipt.py check` caller: `CLAUDE.md:78` and `land_lane.py:124`.

### 9. Conventions and shared modules

- Rules: `docs/toolkit-script-rules.md` and `claude/.claude/scripts/CLAUDE.md`: one owner per fact; one grammar and loud failures (stop on unparsed input with file, line, expected form, non-zero exit); a `check` command per format run where the text is written; ledger optional (read via `script_utils.read_ledger`, rows via `telemetry/ledger-write`); atomic writes via `write_text_atomically`, once per run; gates declare fail-open or fail-closed in a comment; never swallow an exception in a hook; steps pass JSON, no regex over another script's output; new statuses are named constants in their owner; do not add a verb, route or state field to a script over 1000 lines; search `lib/` before writing a helper; tests in `tests/scripts/test_<script>.py`, run via `python3 tests/parallel_tests.py <file>`, lint via `bash tests/lint.sh <files>`.
- Exit-code patterns seen: `land_lane.py` 0/1/2; `suite_receipt.py` 0 skip, 1 rerun, 2 failed, 3 dirty; `rule-anchors.sh` 0/1/2; `toolkit_drift.py` 0/1; `change-file-check` 1/2; `full_check.py` 0/1/2. Error messages printed prefixed by the script name (`suite_receipt: `, `land_lane: `, `toolkit_drift: `).
- `lib/script_utils.py`: `help_requested` 203, `git_output` 359, `diff_paths` 396, `is_ancestor` 563, `untracked_paths` 623, `git_path` 680, `run_or_raise` 733, `repo_root` 769, `current_branch` 787, `repo_name` 814, `GitCallError` 285; ledger: `LEDGER_BUSY_EXIT = 75`, `LedgerUnreadError` 874, `LedgerNotInstalledError` 878, `LedgerBusyError` 882, `ledger_failure_reason` 887, `ledger_bin` 893, `read_ledger` 923; state: `write_text_atomically` 1700, `state_file_path` 1753, `read_jsonl` 1797.
- Other `lib/` modules on these surfaces: `worktree_snapshot.py`, `reviewed_tree.py`, `memory_cap_scope.py`, `shell_command.py`, `shell_statements.py`, `hook_input.py`, `import_guard.py`, `file_lock.py`, `land_lane_calls.py`, `git_destructive_calls.py`, `git_subcommand_options.py`.

### 10. Test patterns

- `tests/scripts/toolkit_paths.py`: `TREE_CLAUDE_DIR`, `CLAUDE_DIR` (override `TOOLKIT_CLAUDE_DIR`), `REPO_ROOT`, `SCRIPTS_DIR`, `CODE_DIR`, `REVIEW_DIR`, `TELEMETRY_DIR`, `LIB_DIR`, `TOOLS_DIR`, `GATES_DIR`; `LAND_LANE_SCRIPT = pathlib.Path(os.environ.get("LAND_LANE_SCRIPT") or TOOLS_DIR / "land_lane.py")` (line 25); `first_python_that_starts(names)` (50); also `FIX_DIFF_SCRIPT`, `WORK_HOOKS`, `CODER_GATE_LIB_MODULES`.
- `tests/scripts/test_land_lane.py`: `LandLaneTest(unittest.TestCase)`; `setUp` builds a bare remote `origin.git`, a `main` clone, a `lane` worktree (`git worktree add -b lane`) and a stub `tests/run.sh` that touches a marker; sets `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_SESSION_ID`; helpers `git`, `clone`, `write`, `lane_commit`, `push_from_elsewhere`, `write_suite`, `land`, `origin_master`, `record_green_receipt` (drives `suite_receipt.py tree` and `record`); about 40 tests (origin ahead, conflict abort, failing suite, dirty lane, untracked file, rejected push retries, corrupt receipt rows, main on another branch or detached, rerun line, green-receipt skip, pull exit code, help and bad-argument exits).
- `tests/scripts/test_git_discipline_gate.py`: `GateCaseBase` (29), `GitDisciplineGateTest` (86), `DestructiveGitCallsTest` (607), `NamesProtectedBranchTest` (939), `PushReviewedTreeTest` (966), `DirectoryEmptyingGateTest` (1147), `UnnamedDockerRunGateTest` (1206), `LandLaneGateTest` (1231), `SharedCloneCommitTest` (1283); `SCRIPT` from env `HOOK_SCRIPTS_DIR` (21).
- Repo fixtures: `tests/scripts/receipt_repo.py` (`make_repo(test, files=None)` 15, `plant_receipt(repo, result, satisfied, finish, steps)` 25, full-check receipts); `tests/scripts/merge_fixtures.py` (`git`, `write_and_commit`, `start_conflicted_merge`, `start_clean_resolved_merge`, `start_octopus_merge`); `tests/scripts/owner_line_fixtures.py`.
- Other relevant tests: `test_suite_receipt.py` (env `SUITE_RECEIPT_SCRIPT`, line 14), `test_verify_branch_script.py`, `test_rule_anchors.py` (`RULE_ANCHORS_SCRIPT`), `test_pull_keep_index.py`, `test_phase_change_file.py`, `test_pre_commit_hook.py`, `test_herdr_lane_resume.py`, `test_handback.py`, `test_full_check_receipt.py`, `test_full_check_gate.py`, `test_run_sh.py`, `test_changed_scope.py`. No separate `test_land_lane_calls` file exists; `land_lane` appears under tests only in `toolkit_paths.py`, `test_land_lane.py`, `test_git_discipline_gate.py`.

### 11. User-approval step and the CLAUDE.md rules

- `~/agent-evals/CLAUDE.md:6-7`: commit and push own work yourself in that repo; "The user approves commits in dotfiles only." Lines 124-127: asks about `~/dotfiles/claude/.claude/scripts/CLAUDE.md` are the orchestrating session's to rule; above every commit, merge or push line handed to the user, state the problem it ends and what works differently. Lines 13 and 18: toolkit edits read METHOD.md and `docs/toolkit-script-rules.md`.
- `claude/.claude/CLAUDE.md` (global, symlinked from `~/.claude/CLAUDE.md`): Safety Rails (the `!` line and `pull_keep_index.py` before push; only the main session hands the user a command; a subagent or lane session never shows one), Ticket Acceptance Criteria (sign-off only by the user), Messages to Other Sessions (a go-ahead never covers master, `settings.json`, a CLAUDE.md file, a hook-denied step).
- `/home/brandon/dotfiles-auto-merge-gate/CLAUDE.md`: "Direct-edit repo" in Working with This Repo; line 78 suite_receipt rule; "Domain language" (lines 88-91: use `docs/glossary.md` names, never coin a term without user approval).
- `docs/glossary.md`: "accepted" 129-135, "approval-only file" 143-145, "decision log" 159-161, "sign-off" 191-193, "full check"/"full-check receipt" around 245-255, "reviewed tree" around 257-259, and an ambiguity note on "Receipt" near line 336 (full-check receipt vs closure receipt vs verify and test-audit receipts).
- `claude/.claude/orchestration.md:38`: ruling questions go to the user in this pane. `claude/.claude/README.md:110`: "Stop for sign-off". `claude/.claude/skills/eng-spec/phases/5-decisions.md:49-96`: approvals logged as decision blocks. `pi/.pi/APPEND_SYSTEM.md:3`: never commit or push without explicit user approval. `gates/git_discipline_gate.py` rule 12 message: only the user runs land_lane.py as a `!` line.

## Dormant scaffolding

- `review/verify_common.py:277` `branch_review_covers`: zero production callers; called only by `tests/scripts/test_verify_branch_script.py:639,683`.
- `suite_receipt.py` `dirty` verb and `dirty_check` (194): `land_lane.py` calls `dirty_merge_paths` directly (95), not `dirty_check`; other production callers of the `dirty` verb were not found.
- `verify_common.full_check_state` (236): single production caller found in `review/verify-prep`.
- `docs/changes/notes/2026-11-21-replace-review-commit-gate-with-a-push-time.md:24` says the named items "still need them ruled".

## Code References

- `claude/.claude/scripts/tools/land_lane.py:220` - `land_once`, one pass of steps 0-6.
- `claude/.claude/scripts/tools/land_lane.py:121` - `receipt_covers_tree`, suite-receipt skip decision.
- `claude/.claude/scripts/tools/suite_receipt.py:162` - `check`.
- `claude/.claude/scripts/tools/suite_receipt.py:157` - `is_green`.
- `claude/.claude/scripts/lib/full_check_receipt.py:193` - `valid_receipt`.
- `claude/.claude/scripts/review/verify_common.py:277` - `branch_review_covers`.
- `claude/.claude/scripts/review/verify-log:281` - writes `reviewLoggedTree`.
- `claude/.claude/scripts/gates/git_discipline_gate.py:435` - `check_land_lane`.
- `claude/.claude/scripts/gates/git_discipline_gate.py:602` - `check_destructive`.
- `claude/.claude/scripts/bash-safety-gate.sh:352` - `[git_push_main]`.
- `claude/.claude/scripts/lib/land_lane_calls.py:97` - `runs_land_lane`.
- `claude/.claude/scripts/tools/rule-anchors.sh` - `list` and `check`.
- `.githooks/change-file-check`, `.githooks/pre-commit` - change-file enforcement.
- `claude/.claude/scripts/tools/pull_keep_index.py` - pull and restore.
- `tests/scripts/toolkit_paths.py:25` - `LAND_LANE_SCRIPT`.
- `tests/scripts/test_land_lane.py` - land_lane tests.

## Patterns Found

- Each fact has one owner module listed in `claude/.claude/scripts/CLAUDE.md`; scripts add `lib/` to `sys.path` from `Path(__file__).resolve()` and import bare names.
- Verbs return `(exit code, message)` tuples (`suite_receipt.check`); the CLI prints the message and returns the code.
- Stops raise a script-local `Exception` subclass; `main` prints the message plus a `rerun:` line and returns 1.
- Receipts are append-only JSONL under git dirs (`suite-receipts.jsonl` in the common dir; `full-check/receipts.jsonl` per work tree), keyed by a work-tree tree hash, with `ReceiptRowError` on a corrupt row.
- Test scripts resolve the script under test from an env var that defaults to the tree's own path, via `toolkit_paths.py`.
- Gate tests drive the hook script with JSON payloads and assert deny messages prefixed `[git-discipline-gate]`.
- Temp git repos in tests: bare remote plus clone plus `git worktree add`, with `GIT_ENV` set.

## Reuse Inventory

- `land_git(repo, *arguments, check=True) → CompletedProcess` - `tools/land_lane.py:70` - git call that raises `GitStepError`.
- `land_git_text(repo, *arguments) → str` - `tools/land_lane.py:75` - stripped stdout.
- `dirty_files(repo) → (codes, origins)` - `tools/land_lane.py:80` - strict status entries.
- `preflight(main, *incoming) → None` - `tools/land_lane.py:88` - main-checkout overlap stop.
- `merge_base_into_lane(lane, remote_base) → None` - `tools/land_lane.py:105`.
- `run_suite(lane) → None` - `tools/land_lane.py:132`.
- `push_lane(lane, remote, base, commit) → None` - `tools/land_lane.py:164`.
- `checked_out_branch(repo) → str` - `tools/land_lane.py:174`.
- `read_lane_state(lane) → LaneState` - `tools/land_lane.py:199`.
- `work_tree_hash(repo) → str` - `tools/suite_receipt.py:73`.
- `suite_receipts_file(repo) → Path` - `tools/suite_receipt.py:93`.
- `latest_suite_receipt(repo, tree) → row|None` - `tools/suite_receipt.py:137`.
- `is_green(row) → bool` - `tools/suite_receipt.py:157`.
- `check(repo, branch, base) → (code, message)` - `tools/suite_receipt.py:162`.
- `dirty_merge_paths(repo, branch) → list` - `tools/suite_receipt.py:178`.
- `receipts_path`, `current_tree`, `notes_free_tree`, `latest_run`, `latest_receipt`, `tree_change_problem`, `receipt_problem`, `valid_receipt` - `lib/full_check_receipt.py:47-193`.
- `context_path(repo, branch)`, `save_context`, `load_context`, `context_fingerprint`, `branch_review_covers(repo_dir, timeout=None) → BranchCredit`, `review_state`, `full_check_state` - `review/verify_common.py:212-307`.
- `runs_land_lane(command) → bool` - `lib/land_lane_calls.py:97`; also `names_script` 29, `program_words` 22, `program_runs_script` 33, `launched_command_starts` 50, `starts_before` 67, `launched_runs_land_lane` 72, `step_runs_land_lane` 83.
- `destructive_reason`, `is_force_push`, `names_protected_branch`, `refspec_names_protected_branch` - `lib/git_destructive_calls.py`; `PROTECTED_BRANCHES` - `lib/git_subcommand_options.py:8`.
- `script_utils.help_requested`, `git_output`, `diff_paths`, `is_ancestor`, `untracked_paths`, `git_path`, `run_or_raise`, `repo_root`, `current_branch`, `repo_name`, `read_ledger`, `write_text_atomically`, `state_file_path`, `read_jsonl` - `lib/script_utils.py` (lines in Finding 9).
- `worktree_snapshot.status_entries(path, strict=True)`, `work_tree_tree` - `lib/worktree_snapshot.py`.
- `memory_cap_scope.shell_popen_args(command) → (command, use_shell)` - `lib/memory_cap_scope.py`.
- `reviewed_tree.record_reviewed`, `is_reviewed`, `reviewed_fingerprint`, `tree_fingerprint`, `work_tree_fingerprint`, `push_review_state`, `newest_reviewable_base` - `lib/reviewed_tree.py`.
- `rule-anchors.sh list|check` - `tools/rule-anchors.sh`.
- Test fixtures: `make_repo`, `plant_receipt` - `tests/scripts/receipt_repo.py:15,25`; `git`, `write_and_commit`, `start_conflicted_merge`, `start_clean_resolved_merge`, `start_octopus_merge` - `tests/scripts/merge_fixtures.py:6-43`; `first_python_that_starts(names)` - `tests/scripts/toolkit_paths.py:50`; `GateCaseBase` - `tests/scripts/test_git_discipline_gate.py:29`; `LandLaneTest` helpers - `tests/scripts/test_land_lane.py`.
