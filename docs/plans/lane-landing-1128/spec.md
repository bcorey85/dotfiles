# A passing merge gate lands dotfiles lane branches on master

> Ticket: ./00-ticket.md (agent-evals queue item a-passing-merge-gate-lands-dotfiles-lane-branches)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-28

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

One command, `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>`, lands a dotfiles lane branch on master with no user step. It runs from the main checkout's committed copy and builds on `land_lane.py`. It pulls the lane, reads /verify-branch credit, merges the remote base, and runs every static check on the exact commit it would push: paths, excluded files, verify-branch, change file, kind fields, rule meter and rule anchors. It prints every failure. When all of them pass it pushes the lane branch, waits for a green script-tests run on that exact commit, then pushes master. A branch that holds a path outside the class or an excluded file exits 3 and goes to the user. git-discipline-gate rule 12 lets through only the bare form of that command, run by a session that is not a coder; every `land_lane.py` run stays denied.

## Phase Status

- [x] Phase 0: Contracts — the path owner and its config, frozen at plan approval (risk: high)
- [x] Phase 1: Walking skeleton — merge_gate.py with every check, the pull before the push and the retry recompute (risk: high)
- [x] Phase 2: Rule 12 allows the gate's own form and denies coders (risk: high)
- [ ] Phase 3: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Gate form — a new `tools/merge_gate.py` imports land_lane's steps; land_lane.py stays the user's manual tool.
2. Gate identity — rule 12 allows only the realpath of `~/.claude/scripts/tools/merge_gate.py`; the gate refuses to run when a trusted file differs from the main checkout's HEAD. Trade-off: a main checkout with uncommitted edits to a trusted file cannot run the gate.
3. Failure report — every static check runs and prints; the test source is asked only when all pass, else `suite: not run (N checks failed)`.
4. ~/agent-evals missing — `kind-fields` fails as "not checked"; no merge.
5. Pull before push — `pull_keep_index.py <lane>` runs before the fetch and merge; the pull of main after the push stays.
6. Rule meter — `rule-meter` fails when the diff holds a rule-prose file, passes otherwise; no Result grammar.
7. Classified diff — `git diff --raw -z --no-abbrev --no-renames <remote_base> <push commit>`, recomputed on every retry.
8. Class config — `.claude/merge-gate-paths`, a notes-paths line list read from `<remote>/<base>`, owned by `lib/merge_gate_paths.py` with a `check` verb.
9. Coder callers — rule 12 denies the gate to `script_utils.CODERS`.
10. Test source — the gate needs a successful script-tests run on GitHub for the exact merged sha; it runs no suite and reads no suite receipt or ci-gate receipt. land_lane.py gets its result from the same function; one switch restores the local suite (decisions 26, 29).
11. Class — `claude/.claude/scripts/`, `tests/scripts/`, `docs/changes/`.
12. Owner lines — a scripts/CLAUDE.md `M` passes only when `owner_lines.owner_lines_only` is True.
13. Trust chain — the `EXCLUDED_FILES` list in Phase 0 is excluded, including every file the gate trusts outside lib/ (decision 24); shared lib/ stays in the class.
14. settings — every `settings.json` and `settings.local.json` basename is excluded.
15. Who runs it — any session except coders.
16. Literal-name push gaps — out of scope; queue item git-discipline-gate-misses-a-master-push-whose.
17. Main checkout — no `--main`; main is the top of the repo holding `realpath(__file__)`.
18. Allow form — bare `python3 <trusted path> args` only.
19. path_list excluded — `lib/path_list.py` joins the excluded list.
20. Exit 3 — `paths` or `excluded` failure exits 3; every other failure exits 1; a failed pull of main after a good push exits 4 (agent-evals-15, 2026-11-28).
21. Credit after an earlier merge — `verify-branch` fails and names /verify-branch.
22. Excluded names — `format_files.PROMPT_MARKDOWN_NAMES` plus settings.json, settings.local.json, orchestration.md.
23. Rule-prose pattern — copied from `.githooks/pre-commit` `drift_pattern`, pinned equal by a test.
24. Trusted tools excluded — `tools/hook-python`, `tools/pull_keep_index.py`, `tools/rule-anchors.sh`, `tools/repo-name` and `review/verify_common.py` join the excluded list (agent-evals-15, 2026-11-28); the pinning test derives the trusted set from what the gate runs, imports and launches, settings.json launchers included.
25. Review fixes — the change file moves to Phase 0; the pull-failure test uses a real conflict; the pulled-commit case asserts a `verify-branch` failure.
26. GitHub run — decision 10 replaced; every state but a green run on the merged sha stops (agent-evals-15, 2026-11-28).
27. No run — script-tests.yml gains `workflow_dispatch`; a lane whose run cannot be started goes to the user (agent-evals-15, 2026-11-28).
28. Plan checks — the Phase 2 and Phase 3 suite items read the GitHub run; one local test file at a time (agent-evals-15, 2026-11-28).
29. land_lane's test source — land_lane.py reads the GitHub run too; `TEST_SOURCE` restores the local suite (agent-evals-15, 2026-11-28).
30. Phase review — `--skip-gate full-check`, recorded as skipped; the GitHub run on the pushed sha is read before the next phase (agent-evals-15, 2026-11-28).

## Approaches Considered and Not Taken

- A `--gate` flag on land_lane.py: rule 12 would read arguments, and a flag is spoofable, so any session could push through land_lane.
- Running the lane's own copy of the gate: the lane can edit it, so a basename allow lets a weakened gate push.
- Reading verify credit after the base merge: a moved base changes the fingerprint, so a reviewed branch never passes.

## Constraints

- Python 3.10; standard library plus the toolkit's own modules. `exercised` (repo rule; scripts run on 3.10).
- `land_lane.py` (287 lines), `lib/land_lane_calls.py` (101), `gates/git_discipline_gate.py` (653) and `lib/notes_paths.py` (86) are under the 1000-line cap. `exercised` (`wc -l`).
- `tests/scripts/test_land_lane.py` holds 35 tests; their bodies must pass unchanged with `TEST_SOURCE` set to `LOCAL_SUITE` by shared setup only (AC24). `exercised` (`grep -c "def test_"`).
- Rule 12 is `check_land_lane(command)` at `gates/git_discipline_gate.py:435`, called at `:429`; it is fail-closed. `exercised`.
- `.githooks/pre-commit:19` holds `drift_pattern='^claude/\.claude/(agents|skills|rules)/|^claude/\.claude/[^/]+\.md$'`. `exercised`.
- `tools/rule-anchors.sh` reads `${RULE_ANCHORS:-$CLAUDE_DIR/../../docs/rule-anchors.md}`; the gate removes `RULE_ANCHORS` from its environment. `exercised`.
- `.githooks/pre-commit` reads `AGENT_EVALS_DIR` (default `~/agent-evals`); the gate reads the same variable. `exercised`.
- `verify_common.branch_review_covers(repo_dir, timeout=None)` returns `BranchCredit`; no production caller yet. `exercised` (`review/verify_common.py:270,277`).
- This branch edits excluded files (git_discipline_gate.py, land_lane.py, land_lane_calls.py) and adds `.claude/merge-gate-paths`, so it lands through the user. Until master holds the config, every gate run exits 3.
- Known gap: the push inside the gate is seen only by rule 12; rules 7 and 8 and the bash gate never see it.
- No CLAUDE.md, settings.json or orchestration.md is edited in this branch, except the owner lines of `claude/.claude/scripts/CLAUDE.md` (decisions 31, 40 and 42).

## External Contracts

- **PreToolUse hook contract** (git-discipline-gate): hook JSON on stdin, a `permissionDecision` JSON or exit 2 out. Unchanged; the omp bridge (`omp/.omp/agent/hooks/pre/claude-security-bridge.ts`) keeps working. Breaks if violated: every Bash call through the bridge fails closed. `exercised` (existing gate tests).
- **git plumbing**: `git diff --raw -z --no-abbrev --no-renames` emits one entry per path with a rename split into `D` and `A`; `git show <rev>:<path>` exits non-zero when the path is absent at `<rev>`; `git cat-file blob <sha>` prints the blob. `exercised` (`lib/git_raw_diff.py` reads the first; land_lane uses the others).
- **`.githooks/change-file-check`**: reads a `git diff --name-status -z` stream on stdin; exit 0 pass, 1 missing change file (reason on stderr), 2 malformed stream. `declared-only` from research; Phase 1's change-file test runs the real hook.
- **`~/agent-evals/bin/build_changes.py --check --root <dir>`**: exit 0 clean, non-zero on a bad kind field. `declared-only`; Phase 1 tests use a stub, and the Phase 1 Agent-run item runs the real script on this branch's own `docs/changes`.
- **`tools/rule-anchors.sh check`**: exit 1 on STALE, UNANCHORED or MISSING FILE, run from the lane's cwd. `exercised` (research ran it).
- **Wide-blast invariant**: `lib/notes_paths.py`'s public names keep their behavior; `verify_common`, `reviewed_tree`, `full_check_receipt`, `source_paths`, `check_discovery`, `resume_review_gate`, `verify-log` and `verify-prep` import them. Breaks if violated: review credit and full-check receipts misread notes paths.

## Approach

- **Path owner** (`lib/merge_gate_paths.py`): which paths may land with no user step, which never may, and the rule-prose pattern. The class list is config read from the remote base; the excluded lists are code constants, so a config edit cannot shrink them. The line-list grammar moves from `notes_paths` to a generic `lib/path_list.py`; `notes_paths` delegates.
- **Gate** (`tools/merge_gate.py`): a thin driver over `land_lane.land(..., check_pass=fn)`. land_lane gains one hook point between the merge and the suite, one `tests_pass` function that both scripts take the test result from, and a `pull_main` helper. The gate adds the trusted-main check, the lane pull, the credit read and the checks closure.
- **Rule 12**: `land_lane_calls` gains a second script name and a step reader that reports the form; the gate rule denies land_lane as today, then denies a coder or any non-plain or untrusted merge_gate step.
- Command contract and exit codes: Phase 1, step 2.

## Dependencies

- No external package.
- Internal: `land_lane`, `suite_receipt`, `verify_common`, `notes_paths`, `owner_lines`, `format_files`, `git_raw_diff`, `worktree_snapshot`, `script_utils`, `land_lane_calls`, `shell_command`, `shell_statements`, `.githooks/change-file-check`, `tools/rule-anchors.sh`, `tools/pull_keep_index.py`.

## Implementation Plan

## Current State Analysis

land_lane.py merges a moved base, runs the suite or skips it on a green receipt, and pushes, but only the user may run it (rule 12 denies every session call). No list of excluded files exists in code. No production caller reads `branch_review_covers`.

## Desired End State

A lane session runs the gate. A branch inside the class with every check green lands on master. A failing branch prints each failed check and lands nothing. A branch outside the class or touching an excluded file exits 3 and names the `land_lane.py` line for the user.

## What We're NOT Doing

- Wording in `orchestration.md`, `claude/.claude/skills/_shared/lane-brief.md` and any CLAUDE.md except the owner lines of `claude/.claude/scripts/CLAUDE.md` (decisions 31, 40 and 42); these go to agent-evals-15.
- A meter-evidence grammar for Result sections (decision 6).
- Literal-name push gaps in rule 7 and the bash gate (decision 16).
- Hardening receipts and verify contexts against forgery (decision 10 trade-off).
- Lane close and worktree prune after landing.
- omp bridge and opencode ports: the hook contract is unchanged and no agent or skill file changes.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

A test covers a criterion by its behavior, never by a marker: it asserts at the public boundary a user or caller reaches, never an internal function. **No mocks inside such a test.**

## Implementation Approach

Phase 0 fixes the class and exclusion owner, its config and its grammar. Phase 1 is the whole gate end to end on a temp repo. Phase 2 opens rule 12 for the gate's own form only.

## Phase 0: Contracts — the path owner and its config

### Overview

The one owner of "may this diff land with no user step", its config file and the shared line-list grammar.

### Changes Required:

#### 1. Shared line-list grammar

**File**: `claude/.claude/scripts/lib/path_list.py` (new)
**Changes**: move the generic grammar out of `notes_paths.py`: `list_entries(text)`, `entry_error(entry)`, `list_errors(text, name)`, `matches_entry(path, entry)`, `EXPANDING_CHARS`, `ENTRY_FORM`. Standard library only.

#### 2. notes_paths delegates

**File**: `claude/.claude/scripts/lib/notes_paths.py`
**Changes**: keep every public name (`notes_entries`, `notes_entry_error`, `notes_list_errors`, `matches_notes_entry`, `NOTES_ENTRY_FORM`, `EXPANDING_CHARS`) as an alias of, or delegate to, `path_list`. No caller changes.

#### 3. The path owner

**File**: `claude/.claude/scripts/lib/merge_gate_paths.py` (new)
**Changes**:
- `GATE_PATHS_FILE = ".claude/merge-gate-paths"`.
- `EXCLUDED_NAMES`: `settings.json`, `settings.local.json`, `orchestration.md`, and every name in `format_files.PROMPT_MARKDOWN_NAMES`. Matched on basename anywhere.
- `EXCLUDED_FILES` (exact repo-relative paths): `claude/.claude/scripts/tools/merge_gate.py`, `claude/.claude/scripts/tools/land_lane.py`, `claude/.claude/scripts/lib/land_lane_calls.py`, `claude/.claude/scripts/lib/merge_gate_paths.py`, `claude/.claude/scripts/lib/path_list.py`, `claude/.claude/scripts/tools/suite_receipt.py`, `tests/run.sh`, `.claude/merge-gate-paths`, `claude/.claude/scripts/bash-safety-gate.sh`, `claude/.claude/scripts/write-edit-safety-gate.sh`, `claude/.claude/scripts/gates/git_discipline_gate.py`, `claude/.claude/scripts/tools/hook-python`, `claude/.claude/scripts/tools/pull_keep_index.py`, `claude/.claude/scripts/tools/rule-anchors.sh`, `claude/.claude/scripts/tools/repo-name`, `claude/.claude/scripts/review/verify_common.py`.
- `RULE_PROSE_PATTERN = r"^claude/\.claude/(agents|skills|rules)/|^claude/\.claude/[^/]+\.md$"`.
- `MergeGatePathsError(Exception)`.
- `committed_gate_paths(repo, revision)`: `git show <revision>:.claude/merge-gate-paths` through `script_utils.git_output`; returns the entries. Raises `MergeGatePathsError` naming `<revision>:<file>` when the file is absent, and one `<revision>:<file>:<line>: <message>` per bad entry from `path_list.list_errors`.
- `outside_gate_paths(paths, entries)`: the sorted paths no entry matches.
- `excluded_entries(raw_entries, blob_text)`: `blob_text(sha)` returns the text, or None for the null sha. Returns a sorted list of `(path, reason)` for each entry whose old or new path hits `EXCLUDED_FILES` or `EXCLUDED_NAMES`, except an `M` of `owner_lines.SCRIPTS_CLAUDE_MD` where `owner_lines_only(old, new)` is True. Reasons: `excluded file`, `excluded name <basename>`, `scripts CLAUDE.md edit beyond owner lines`.
- `rule_prose_paths(paths)`: the sorted matches of `RULE_PROSE_PATTERN`.
- `main(argv)`: `check [<file>]` (default `<repo top of cwd>/.claude/merge-gate-paths`). Exit 0 good; exit 1 with one `<file>:<line>: <message>` per bad entry, or a missing-file line; exit 2 on usage.

#### 4. Config

**File**: `.claude/merge-gate-paths` (new)
**Changes**:
```
# Paths a lane branch lands on master through merge_gate.py with no user step. Widening this list goes to the user.
claude/.claude/scripts/
tests/scripts/
docs/changes/
```

#### 5. Change file for this branch

**Files**: `docs/changes/notes/2026-11-28-a-passing-merge-gate-lands-dotfiles-lane.md` (new; the coder takes the exact name `build_changes.py new` prints), `docs/changes/` generated pages
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "A passing merge gate lands dotfiles lane branches on master" --by claude-code/claude-opus-5-5 --root docs/changes`, with `kind: "user-rule"` and `asked` citing the user ruling of 2026-11-28 in the ticket; then rebuild the pages with the same `--root`. It lands in the Phase 0 commit, since `.githooks/pre-commit` refuses a toolkit commit with no change file; later phases amend its Result in their own commits.

#### 6. Tests

**Files**: `tests/scripts/test_merge_gate_paths.py` (new), `tests/scripts/toolkit_paths.py`
**Changes**: `toolkit_paths` adds `MERGE_GATE_PATHS_SCRIPT` (env override, default `LIB_DIR / "merge_gate_paths.py"`) and `MERGE_GATE_SCRIPT` (env override, default `TOOLS_DIR / "merge_gate.py"`). Cases:
- The committed file passes `check`; each bad form (glob, `..`, leading `/`, `./`) gives `file:line` and exit 1; a missing file gives exit 1.
- `committed_gate_paths` reads the revision, not the work tree: a work-tree edit grants nothing.
- Folder versus exact-file matching.
- Every `EXCLUDED_FILES` path and every `EXCLUDED_NAMES` basename, nested, is excluded.
- A rename away from an excluded path is excluded.
- An owner-lines-only scripts CLAUDE.md `M` passes; a prose-line edit, an add or a delete is excluded.
- `RULE_PROSE_PATTERN` equals the `drift_pattern=` value read from `.githooks/pre-commit`.
- `path_list` functions directly.

### Success Criteria

The config parses; the owner sorts every excluded and outside path; notes paths behave as before.

#### Automated Verification:

- [ ] **Test-verified**: the path owner's cases pass — `python3 tests/parallel_tests.py test_merge_gate_paths.py`
- [ ] **Test-verified**: notes-paths consumers pass unchanged — `python3 tests/parallel_tests.py test_tree_fingerprint.py test_full_check_receipt.py test_verify_branch_script.py test_check_discovery.py test_reviewed_tree.py test_reviewed_tree_shared_record.py test_source_paths.py test_verify_prep_queue_ticket.py test_verify_prep_shared_rules.py`
- [ ] **Agent-run**: the real kind-fields check passes on this branch's note — `python3 ~/agent-evals/bin/build_changes.py --check --root docs/changes`
- [ ] **Test-verified**: the committed config passes its check — `python3 claude/.claude/scripts/lib/merge_gate_paths.py check .claude/merge-gate-paths`
- [ ] **Lint-verified**: no lint error — `bash tests/lint.sh claude/.claude/scripts/lib/path_list.py claude/.claude/scripts/lib/notes_paths.py claude/.claude/scripts/lib/merge_gate_paths.py tests/scripts/test_merge_gate_paths.py tests/scripts/toolkit_paths.py`

#### Manual Verification:

- [x] agent-verified: add a line `tests/*` to a copy of the config and run `python3 claude/.claude/scripts/lib/merge_gate_paths.py check <copy>`; it exits 1 with `<copy>:<n>: entry 'tests/*' is not a normalized repo-root-relative literal...`.

---

## Phase 1: Walking skeleton — merge_gate.py

### Overview

The gate end to end: trusted main, lane pull, credit read, land_lane's merge, every static check per pass, the suite, the push and the pull of main.

### Changes Required:

#### 1. land_lane hook point

**File**: `claude/.claude/scripts/tools/land_lane.py`
**Changes**:
- `land_once(lane, main, remote, base, check_pass=None)`: right after `vouched = read_lane_state(lane)`, call `check_pass(lane, remote_base, vouched)` when given. It stops the run by raising a `LandError` subclass.
- `land(..., check_pass=None)` passes it on and returns the `LandedPass`; `land_lane.main` prints the same `land_lane: ...` line as today.
- New `tests_pass(lane, remote, remote_base, vouched)`, called where `test_or_skip` is called today, for land_lane and the gate alike: the one function that gives the test result. It returns the summary phrase or raises a `LandError`. The module constant `TEST_SOURCE` picks the source: `GITHUB_RUN` (the value for now) calls `github_run.require_green_run` and reads no receipt; `LOCAL_SUITE` calls `test_or_skip` as today. Changing that one line restores the local run. No environment variable or argument sets it.
- Docstring step 4 and the stop text name the GitHub run.
- New `pull_main(main_checkout) -> int`: the `subprocess.run` of `PULL_SCRIPT`, used by both mains.
- Docstring: one line saying a caller may add checks between the merge and the suite.

#### 2. The gate

**File**: `claude/.claude/scripts/tools/merge_gate.py` (new)
**Changes**:
- Usage: `merge_gate.py <lane worktree> [--base master] [--remote origin]` and `--help`.
- Exit constants: `EXIT_LANDED = 0` (pushed and main pulled; also nothing to land), `EXIT_FAILED = 1`, `EXIT_USAGE = 2` (docstring to stderr), `EXIT_USER = 3` (`paths` or `excluded` failed), `EXIT_PULL_FAILED = 4` (pushed, then the pull of main failed: never 1 or 3, so a caller does not rerun and push again).
- Check name constants, in this order: `paths`, `excluded`, `verify-branch`, `change-file`, `kind-fields`, `rule-meter`, `rule-anchors`.
- Output, every line prefixed `merge_gate: `: one `check <name>: pass` or `check <name>: FAIL` per check, each FAIL followed by indented detail lines; on any failure `suite: not run (N checks failed)`; on exit 3 for `paths` or `excluded` `user: <lane> needs the user's approval; the land_lane.py line lands it: python3 ~/.claude/scripts/tools/land_lane.py <lane>`, and for a refused workflow dispatch its own line `user: <lane> has no script-tests run and the gate cannot start one; start it by hand on the lane branch, then rerun` (never the land_lane line); every non-zero stop ends with `rerun: python3 <resolved gate path> <lane> --base B --remote R`; success `<merge phrase>, <suite phrase>; pushed <sha7> to <remote>/<base>`; nothing to land `nothing to land; <lane> holds nothing <remote>/<base> lacks; nothing pushed`.
- `sys.path` gets `lib/`, `review/` and `tools/` from `Path(__file__).resolve()`.
- `main` steps:
  1. Parse arguments.
  2. `trusted_main()`: main is the repo top of the script. Stop when the script's repo is a linked worktree (`--git-dir` differs from `--git-common-dir`), naming "linked worktree". Trusted files: this file, every `sys.modules` file under main's `claude/.claude/scripts/`, `tools/pull_keep_index.py` and the modules it imports (they are `sys.modules` files), `tools/repo-name`, `tools/rule-anchors.sh`, `.githooks/change-file-check`. Stop when any is untracked at HEAD or appears in `worktree_snapshot.status_entries(main, strict=True)`, naming each.
  3. Resolve the lane; stop when its top equals main's top.
  4. `land_lane.stop_on_dirty_lane(lane)`.
  5. `pull_keep_index.py <lane>`; non-zero stops with "the pull of <lane> failed (exit N); its output above names the recovery".
  6. `credit = verify_common.branch_review_covers(lane)`, once, before any merge.
  7. `land_lane.land(lane, main, remote, base, check_pass=static_checks(credit, main))`.
  8. On success print the summary and run `land_lane.pull_main(main)`. Exit 0 when it returns 0. On a non-zero return print `master pushed <sha7>; main checkout pull failed: python3 <PULL_SCRIPT> <main>` and exit `EXIT_PULL_FAILED`; no `rerun:` line.
- `static_checks(credit, main)` returns a closure `(lane, remote_base, vouched)`:
  - When `vouched.head` equals `rev-parse <remote_base>`, raise `NothingToLand`.
  - Raw diff: `git diff --raw -z --no-abbrev --no-renames <remote_base> <vouched.head>` through `git_raw_diff.raw_entries`.
  - **paths**: `outside_gate_paths` over `committed_gate_paths(lane, remote_base)`; a `MergeGatePathsError` fails the check with its text.
  - **excluded**: `excluded_entries`, `blob_text` = `git cat-file blob <sha>` in the lane.
  - **verify-branch**: fails unless `credit.covers`; detail `credit.problem` or "no /verify-branch review is logged for this tree with no open ask; run /verify-branch".
  - **change-file**: main's `.githooks/change-file-check` with the `git diff --name-status -z --no-renames <remote_base> <head>` stream; exit 1 gives its stderr lines, exit 2 gives `malformed diff stream: <stderr>`.
  - **kind-fields**: `(AGENT_EVALS_DIR or ~/agent-evals)/bin/build_changes.py`; missing file fails with `not checked: <path> is missing`; else `--check --root <lane>/docs/changes` in the lane, non-zero gives the last 20 output lines.
  - **rule-meter**: fails with `rule_prose_paths(...)` and "a rule edit needs meter evidence the gate does not read yet".
  - **rule-anchors**: main's `rule-anchors.sh check`, cwd the lane, `RULE_ANCHORS` removed from the environment; non-zero gives its output lines.
  - Print every result. On any failure print `suite: not run (N checks failed)` and raise `GateFailed(LandError)` with `to_user` set when `paths` or `excluded` failed.
- land_lane's retry loop calls the closure on every pass, so the path list and the diff are read again after a rejected push. The credit is not re-read.
- Exception mapping in `main`: `NothingToLand` prints its line, exit 0. `GateFailed` prints `user:` when `to_user`, then `rerun:`, exit 3 or 1. Any other `LandError` prints as land_lane does, then `rerun:`, exit 1.
- Module docstring: usage, steps and exit codes, in land_lane's style.
- The gate gets its test result from `land_lane.tests_pass`, through `land`. A test stop prints `suite: <reason>`, then `rerun:`. It exits `EXIT_USER` with the `user:` line when the run cannot be started, else `EXIT_FAILED`.

#### 2a. The GitHub run

**Files**: `claude/.claude/scripts/lib/github_run.py` (new), `claude/.claude/scripts/lib/merge_gate_paths.py`, `.github/workflows/script-tests.yml`
**Changes**:
- `require_green_run(lane, remote, branch, sha)` is the one reader of GitHub; the gate reaches GitHub through nothing else. It reads no suite receipt, full-check receipt or ci-gate record.
- Stop on a detached lane or when `branch` is the base. Push `<sha>:refs/heads/<branch>` to the remote, never forced; a rejected lane push is a stop, not a retry.
- Read the pushed remote's repo with `git remote get-url <remote>` and pass it as `--repo <url>` to both `gh` calls. Read `gh run list --repo <url> --workflow script-tests.yml --commit <sha> --json databaseId,headSha,event,status,conclusion,url` with cwd the lane. Keep only runs whose `headSha` equals `sha` and whose `event` is `push` or `workflow_dispatch` (a `pull_request` run tests a merge ref). The newest kept run decides; never the newest run on the branch.
- Green is `status` `completed` with `conclusion` `success`, nothing else. A completed run with any other conclusion stops and names the conclusion and the url.
- A run not completed polls every 30 seconds (`POLL_SECONDS = 30`) until `RUN_TIMEOUT_SECONDS = 2700`, then stops as pending. The last 25 runs took up to 15 minutes.
- No kept run after `APPEAR_TIMEOUT_SECONDS = 120`: `gh workflow run script-tests.yml --repo <url> --ref <branch>`. When that is refused (the workflow on master has no `workflow_dispatch` yet), stop as "goes to the user". When it starts, wait again; still no run stops as missing. No run never counts as green.
- `gh` missing, a `gh` failure or output that is not the expected JSON stops.
- `MERGE_GATE_RUN_TIMEOUT` (seconds) can only lower both timeouts, so a test needs no real wait and no value turns a stop into a pass.
- `merge_gate_paths.EXCLUDED_FILES` gains `claude/.claude/scripts/lib/github_run.py`. `.github/` is outside the class already.
- `script-tests.yml` gains `workflow_dispatch:` under `on:`; its path filters stay.
- When master moves during the wait, the master push is rejected and land_lane's loop starts over from the merge; the new merge commit needs its own run. At most 3 attempts (AC26).

Edge cases this phase handles:
- A previous gate run's merge commit on the lane makes `verify-branch` fail with the rerun-/verify-branch detail.
- The pull of the lane bringing in commits is read before the credit, so an unreviewed commit fails `verify-branch`.
- No upstream: pull_keep_index exits 0 and the run goes on.
- `.claude/merge-gate-paths` absent at `<remote>/<base>`: `paths` fails, exit 3.
- Merge conflict, dirty lane, main on another branch, main with local changes to incoming files: land_lane's existing stops and exit codes.
- A rejected push three times: land_lane's "moved during all 3 attempts" stop, exit 1.

#### 3. Tests

**Files**: `tests/scripts/test_merge_gate.py` (new), `tests/scripts/test_land_lane.py`
**Changes**:
- Fixture: `setUpClass` copies the scripts folder of the script under test (`Path(MERGE_GATE_SCRIPT).resolve().parents[1]`, no `__pycache__`) and `.githooks/change-file-check` into a seed repo, plus `.claude/merge-gate-paths`, a `docs/rule-anchors.md` sidecar holding only the table header, `docs/changes/notes/`, and a `tests/run.sh` that touches a marker. A stub `gh` first on `PATH` answers from a JSON file the test writes and logs its calls; `MERGE_GATE_RUN_TIMEOUT=0`. `setUp` bare-clones the seed as origin, clones main, adds the lane worktree, and sets `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_SESSION_ID`, `VERIFY_STATE_DIR`, `AGENT_EVALS_DIR` (a stub `bin/build_changes.py` exiting with a code the test writes) and the git env, as `test_land_lane.py` does. The gate runs as `<main>/claude/.claude/scripts/tools/merge_gate.py`.
- Helpers: `credit_lane()` writes a verify context through `verify_common.context_path`, `context_fingerprint` and `repo_name`; `lane_change(path, text, change_file=True)` commits the path plus a `docs/changes/notes/2026-11-28-x.md`.
- Cases: pass (exit 0, `pushed`, origin/master equals the lane HEAD, main holds the file); moved base merged and pushed; rejected push whose mover drops `tests/scripts/` from the config fails `paths` on pass 2, exit 3; `paths` with a lane `README.md`, exit 3; `excluded` one subTest per rule (nested `settings.json`, `git_discipline_gate.py`, `merge_gate.py`, `.claude/merge-gate-paths`, scripts CLAUDE.md prose edit), exit 3, and an owner-lines-only scripts CLAUDE.md edit lands; `verify-branch` with no context and with an open ask; `change-file` with no note; `kind-fields` stub exit 1, and the stub missing gives "not checked"; `rule-meter` on `claude/.claude/skills/x/SKILL.md` fails `rule-meter` and `paths`; `rule-anchors` on an anchored file the lane edits; two failures print both and `suite: not run (2 checks failed)` with no suite marker, no lane push and no `gh` call; the GitHub run stops, one subTest each: failed, cancelled, pending past the timeout, missing after a started dispatch, a green run on another sha, a green `pull_request` run only, a green run followed by a newer failed run on the same sha, `gh` failing, and unreadable `gh` output, each exit 1; a refused dispatch, exit 3 with the `user:` line; a green suite receipt for the tree with no GitHub run still stops; a green run lands with no suite marker, and the lane branch on origin was at the merged sha before master moved; master moved during the wait merges again and needs a run on the new sha (the old sha's green run does not land it); a failing pull of main after the push (a local commit in main that conflicts with the landed file, as `test_exit_code_comes_from_the_pull_into_main` in `test_land_lane.py` sets it up; no stub, no env override of `PULL_SCRIPT`) gives exit 4, the `master pushed` line, no `rerun:` line, and origin/master at the lane HEAD; three rejected pushes stop with exit 1; dirty trusted file in main, exit 1 naming it; the lane's own copy stops with "linked worktree"; an unreviewed lane commit pushed to `origin/<lane>` from another clone is pulled into the lane (the lane HEAD holds it) and `verify-branch` fails, exit 1; a merge commit left on the lane by an earlier failed run fails `verify-branch` with the rerun-/verify-branch detail, exit 1; every file the gate runs, imports or launches outside `lib/` (its `sys.modules` files under `claude/.claude/scripts/`, the scripts it calls through subprocess, and the settings.json launchers of its hook) is in `merge_gate_paths.EXCLUDED_FILES`, so a new dependency fails the test until it is listed; nothing to land, exit 0, origin unchanged; lane equal to main stops; `--help` exit 0; bad arguments exit 2. Every failure case asserts origin/master unchanged (the mover case: unchanged since the mover's push).
- `test_land_lane.py`: one new test that `land(..., check_pass=fn)` calls `fn` once per pass with `(lane, "origin/master", LaneState)`, and a `LandError` from it stops before the suite marker; GitHub source: a green run lands with no suite marker, a red run stops, and neither a green suite receipt nor a ci-gate or skipped full-check record lands it; local source: the suite runs, and a green receipt skips it, as today. The 35 existing tests run from a copied scripts folder whose `TEST_SOURCE` is `LOCAL_SUITE`; only shared setup sets it, their bodies are unchanged, and none is dropped or skipped. With the GitHub source, the dirty lane, main branch, preflight, merge conflict, lane-moved and rejected-push stops behave as before.
- `test_github_run.py` (new): the poll loop with an injected sleep — 30-second waits, the timeout, the dispatch after the appear timeout, and that `MERGE_GATE_RUN_TIMEOUT` never raises a timeout.

### Success Criteria

A lane inside the class with every check green lands; each failed check is printed and nothing lands; a branch outside the class or on an excluded file exits 3 with the land_lane line; the checks run again after a rejected push.

#### Automated Verification:

- [ ] **Test-verified**: every gate case passes — `python3 tests/parallel_tests.py test_merge_gate.py`
- [ ] **Test-verified**: land_lane's 35 tests and the hook-point test pass — `python3 tests/parallel_tests.py test_land_lane.py`
- [ ] **Test-verified**: the GitHub run cases pass — `python3 tests/parallel_tests.py test_github_run.py`
- [ ] **Test-verified**: the path owner's cases still pass — `python3 tests/parallel_tests.py test_merge_gate_paths.py`
- [ ] **Test-verified**: the hook-point test is present — `rg -q check_pass tests/scripts/test_land_lane.py`
- [ ] **Lint-verified**: no lint error — `bash tests/lint.sh claude/.claude/scripts/tools/merge_gate.py claude/.claude/scripts/tools/land_lane.py claude/.claude/scripts/lib/github_run.py claude/.claude/scripts/lib/merge_gate_paths.py tests/scripts/test_merge_gate.py tests/scripts/test_land_lane.py tests/scripts/test_github_run.py`

#### Manual Verification:

- [x] agent-verified: run `python3 claude/.claude/scripts/tools/merge_gate.py --help` in this worktree; it prints the usage, steps and exit codes, exit 0. — `python3 claude/.claude/scripts/tools/merge_gate.py --help` → printed `Usage: merge_gate.py <lane worktree> [--base master] [--remote origin]`, steps 1-7 and `Exit codes: 0 landed ... 4 pushed but the pull of the main checkout failed`; exit 0.

---

## Phase 2: Rule 12 allows the gate's own form

### Overview

git-discipline-gate lets the bare, trusted merge_gate command through for a non-coder and denies every other form; land_lane stays denied.

### Changes Required:

#### 1. Step reader

**File**: `claude/.claude/scripts/lib/land_lane_calls.py`
**Changes**:
- `GATE_SCRIPT_NAME = "merge_gate.py"`, `GATE_MODULE_NAME = "merge_gate"`.
- `names_script` and `program_runs_script` take the script name; land_lane's forms stay exactly as they are.
- `gate_steps(command)`: for each step whose program runs merge_gate.py in any form, a NamedTuple `(words, plain)`. `plain` is True only when `program_words(words) == words`, `words[0]` is a python-family word with no `/`, `words[1]` names the script, and the step is not under a launcher, a nested `-c` or an eval, and not `-m`.
- `is_trusted_gate_path(word, home)`: True when the word is absolute or starts with `~/`, its expanded realpath equals `realpath(home/.claude/scripts/tools/merge_gate.py)`, and that file exists.
- Module docstring updated.

#### 2. Rule 12

**File**: `claude/.claude/scripts/gates/git_discipline_gate.py`
**Changes**:
- `check_land_lane(command)` becomes `check_land_lane(payload, command)`; update the call at `:429`.
- Order: `runs_land_lane` denies as today, its message keeping "only the user runs it, as a `!` line" and adding "To land a lane branch, run `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>`." Then for each gate step: a coder `agent_type` gets `[git-discipline-gate] merge_gate.py pushes to master; a coder never runs it.`; a step that is not plain or whose script word is not trusted gets `[git-discipline-gate] merge_gate.py runs only as `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree> [--base B] [--remote R]`: the main checkout's copy, with no wrapper, variable, interpreter option or launcher.` Otherwise return.
- Fail-closed stays; its comment is unchanged. The docstring's rule 12 gains one line for the allow form and the coder deny.
- A command with both a land_lane step and a merge_gate step is denied (land_lane is checked first). A step that cannot be parsed is cut on its operators as today, is not plain, and is denied.

#### 3. Tests

**File**: `tests/scripts/test_git_discipline_gate.py`
**Changes**: new `MergeGateRuleTest(GateCaseBase)` with `HOME=self.tmp` and `self.tmp/.claude` a symlink to a temp `dotfiles/claude/.claude` holding `scripts/tools/merge_gate.py`.
- Allowed: `python3 ~/.claude/scripts/tools/merge_gate.py /lane`; the same with `--base master --remote origin`; the resolved absolute path; `cd /x && python3 ~/.claude/scripts/tools/merge_gate.py /lane`.
- Denied: a lane-copy absolute path; a relative path; `$HOME/...`; `env A=1 python3 ...`; `A=1 python3 ...`; `timeout 600 python3 ...`; `systemd-run --user --scope python3 ...`; `bash -c "python3 ~/..."`; `eval`; `xargs python3 ~/...`; `find -exec`; `python3 -m merge_gate`; `python3 -X dev ~/...`; `/tmp/x/python3 ~/...`; a coder `agent_type` on the allowed form; the allowed form when the target file is missing.
- Mentions pass: `rg merge_gate.py`, `cat .../merge_gate.py`, `python3 tests/parallel_tests.py test_merge_gate.py`.
- `LandLaneGateTest` keeps passing and gains one assert that the deny names merge_gate.
- A pin that `git push origin HEAD:master` in a main checkout is still denied by rule 7.

### Success Criteria

Rule 12 allows exactly the four allowed forms for a non-coder and denies every listed form; every land_lane form stays denied with a message naming merge_gate; a direct master push stays denied.

#### Automated Verification:

- [ ] **Test-verified**: rule 12 cases pass — `python3 tests/parallel_tests.py test_git_discipline_gate.py`
- [ ] **Test-verified**: the rule 12 merge_gate test class is present — `rg -q "class MergeGateRuleTest" tests/scripts/test_git_discipline_gate.py`
- [ ] **Test-verified**: gate cases still pass — `python3 tests/parallel_tests.py test_merge_gate.py`
- [ ] **Test-verified**: land_lane cases still pass — `python3 tests/parallel_tests.py test_land_lane.py`
- [ ] **Lint-verified**: no lint error — `bash tests/lint.sh claude/.claude/scripts/lib/land_lane_calls.py claude/.claude/scripts/gates/git_discipline_gate.py tests/scripts/test_git_discipline_gate.py`
- [ ] **Agent-run**: the script-tests run on GitHub is green on the pushed Phase 2 sha (shared lib module changed) — `gh run list --repo <url> --workflow script-tests.yml --commit <sha> --json headSha,event,status,conclusion,url`

#### Manual Verification:

- [x] agent-verified: pipe a land_lane.py command into git_discipline_gate.py; the deny names merge_gate.py. — output `permissionDecision":"deny" ... land_lane.py pushes to master, so only the user runs it ... To land a lane branch, run `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>`.`

---

## Phase 3: Close pass

### Overview

`/close-branch` parallel review, one fix, fix-diff gate, recap (`~/.claude/skills/_shared/closing-phases.md`). Also the real diff size against the ~1300-line estimate.

### Changes Required:

**Files**: `docs/changes/notes/2026-11-28-a-passing-merge-gate-lands-dotfiles-lane.md`, `docs/changes/` generated pages
**Changes**: the change file's final Result and rebuilt pages; any fix the close pass makes.

### Success Criteria

Quality checks green; every reviewer finding fixed, shown wrong, or put to agent-evals-15; the fix-diff gate passed; every acceptance criterion mapped to a test or retired; concentration counts stated; recap and smoke-test checklist delivered.

#### Automated Verification:

- [ ] **Agent-run**: the script-tests run on GitHub is green on the pushed branch sha — `gh run list --repo <url> --workflow script-tests.yml --commit <sha> --json headSha,event,status,conclusion,url`
- [ ] **Agent-run**: the kind-fields check passes — `python3 ~/agent-evals/bin/build_changes.py --check --root docs/changes`

#### Manual Verification:

- [ ] **Manual-verified**: the recap sheet lists each check of the gate and its test.

## Testing Strategy

The case table for the path rules lives in `test_merge_gate_paths.py` only. `test_merge_gate.py` runs the real gate on temp repos and holds one wiring case per check, not the path table again. Rule 12's form table lives in `test_git_discipline_gate.py`.

## Plan Deviations

- `.githooks/change-file-check` stays out of `EXCLUDED_FILES`: `.githooks/` is not in merge-gate-paths, so a lane editing it already goes to the user (agent-evals-15, 2026-11-28).
- `require_green_run` takes the extra arguments `base` and `clock` (agent-evals-15, 2026-11-28).
- Two exceptions are renamed to end in `Error` (N818) (agent-evals-15, 2026-11-28).
- The dispatch stops with the `user:` line until master holds `workflow_dispatch`; known, per decisions 27 and 29 (agent-evals-15, 2026-11-28).
- Phase 1 also changes `claude/.claude/scripts/lib/script_utils.py` (`agent_evals_dir`), `claude/.claude/scripts/gates/settled_lessons_hook.py` and `tests/scripts/test_script_utils.py` (agent-evals-15, 2026-11-28).
- `github_run.py` reads `git remote get-url <remote>` and passes `--repo <url>` to `gh run list` and `gh workflow run`, so the run is read from the repo that was pushed to (agent-evals-15, 2026-11-28).
- Phase 1 also changes `tests/changed_scope.py` (one `SIGNAL_BUT_NO_PROMPT_READ` entry) and `tests/scripts/test_toolkit_self_location.py` (one `ALLOWED_HITS` entry): run 46271338419 on 68df00d96 was red on both lists (agent-evals-b9, 2026-11-29).
- Phase 3 also changes `tests/changed_scope.py` (a second `SIGNAL_BUT_NO_PROMPT_READ` entry, for `test_merge_gate_paths.py`): run 46333004630 on 3b5bb57f3 was red on that list (agent-evals-b9, 2026-11-29).
- Phase 2 also changes `tests/scripts/test_toolkit_self_location.py` (two `ALLOWED_HITS` lines for the deny texts), and no shell module (the user, 2026-11-29).
- `plain` in `gate_steps` is True only for the last step of a command that holds no quote, variable, redirection or pipe and has only `cd` to one literal word before it; `words[0]` is `python3` (agent-evals-b9 and the user, 2026-11-29).
- `shell_command_words.word_names_command` replaces `names_script`, and `runs_script(command, SCRIPT_NAME)` replaces `runs_land_lane` (agent-evals-b9, 2026-11-29).
- `MODULE_NAMES` holds both module names in place of `GATE_MODULE_NAME`.
- Rule 12's limit (the user, 2026-11-29): the reader is land_lane.py's: a run it does not see (such as through a variable, a substitution, env -S, a joined -m, a path built by an expansion, or a program it does not model) is not denied; the committed script still runs AC18's checks, an altered copy or environment need not.

## References

- ./00-ticket.md, ./02-research.md, ./03-decisions.md
- `claude/.claude/scripts/tools/land_lane.py`, `lib/land_lane_calls.py`, `gates/git_discipline_gate.py`, `lib/notes_paths.py`, `lib/owner_lines.py`, `lib/format_files.py`, `lib/git_raw_diff.py`, `review/verify_common.py`, `.githooks/change-file-check`, `.githooks/pre-commit`
