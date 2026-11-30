# Design Decisions — suite-hook-1129

> Research: ./02-research.md
> Status: 13/13 resolved

## Queue

- [x] D1. Where the rule lives — from backend-architect
- [x] D2. Diff reader — from backend-architect
- [x] D3. How the toolkit checkout is recognized — from backend-architect
- [x] D4. A script edited with no test edit — from backend-architect
- [x] D5. Background and subagent calls — from backend-architect
- [x] D6. Order against the hook's other answers — from backend-architect
- [x] D7. An untracked script or an untracked test of it — from backend-architect (with Q3)
- [x] D8. Which full-suite commands — from backend-architect
- [x] Q1. A multi-script branch whose last fix is one script — from backend-architect
- [x] Q2. Uncommitted files outside the toolkit, such as docs/plans — from backend-architect
- [x] Q3. The reading of "untracked toolkit file" — from backend-architect (with D7)
- [x] D9. Which test file is the script's — from plan review
- [x] Q4. What the message says when the user asked for the full suite — from backend-architect

## Resolved

Q1 to Q4 ruled by agent-evals-74 (session), 2026-11-29. D4, D5, D6 and D8 chosen by this lane session and accepted by
agent-evals-74, 2026-11-29. D1, D2 and D3 chosen by this lane session, 2026-11-29.

### 1. D1 Where the rule lives
- **Choice:** a new `lib/one_script_change.py` holds the checkout test, the script-to-test name, the read of the change and the deny text. `memory_cap_scope` gets the walk that yields each full-suite step with its folder, with a lazy `shell_steps` import. The gate calls both from a helper.
- **Reasoning:** each module keeps what it knows: suite commands in one, the toolkit change rule in the other.
- **Alternatives rejected:** all in `memory_cap_scope`: it is copied into coder-gate tests, and a new import breaks those copies. All in the gate: testable only through a subprocess, and `main()` passes the complexity limit.
- **Trade-off accepted:** one more lib module and an owner line.

### 2. D2 Diff reader
- **Choice:** `worktree_snapshot.status_entries(root, strict=True)`. Only the codes `M`, `A`, `?` and blank qualify; any other letter or a rename origin passes.
- **Reasoning:** one git call that already lists untracked files and renames.
- **Alternatives rejected:** `git_raw_diff` plus `untracked_paths`: two calls and a third reader of the same fact. `hunk_lines`: it renders text, which no script may parse.
- **Trade-off accepted:** an edit staged and then reverted in the work tree still counts as changed. The call has no timeout; the hook's own limit bounds it.

### 3. D3 The toolkit checkout
- **Choice:** a work-tree top level that holds `tests/run.sh`, `tests/parallel_tests.py`, `tests/lint.sh` and `claude/.claude/scripts/`.
- **Reasoning:** it holds for each worktree and clone, and each file the message names then exists.
- **Alternatives rejected:** the git common dir of the hook's own file: a separate clone is missed, and a test must copy the hook into its fixture.
- **Trade-off accepted:** a fork with the same four paths is judged too.

### 4. D4 A script edited with no test edit
- **Choice:** the call passes. The test file must be in the change and exist as a file.
- **Reasoning:** the Done when says one script plus its test file.
- **Alternatives rejected:** deny when the test exists on disk: wider than the Done when, and it blocks an agent on a shape the item did not name.
- **Trade-off accepted:** a script-only change still runs the whole suite.

### 5. D5 Background and subagent calls
- **Choice:** denied too.
- **Reasoning:** the cost is the run itself, and an exemption lets an agent retry past the gate.
- **Alternatives rejected:** main session in the foreground only: the same command passes with run_in_background.
- **Trade-off accepted:** a lane told to run the suite before its commit is denied while its dirty tree is the pair; it passes after the commit.

### 6. D6 Order
- **Choice:** after the inline deny and before the foreground deny.
- **Reasoning:** one denial, and the right one.
- **Alternatives rejected:** after the foreground deny: the agent is told to background the run and is then denied again.
- **Trade-off accepted:** none.

### 7. D7 and Q3 A new script or a new test of it
- **Choice:** still the pair, untracked or added. Another untracked file lifts the deny, except under docs/ (decision 10).
- **Reasoning:** agent-evals-74, 2026-11-29: the untracked file in the ruling is a file other than the pair.
- **Alternatives rejected:** a new script lifts the deny: the common new-script change is missed.
- **Trade-off accepted:** tests that scan the whole tree read a new script first on GitHub.

### 8. D8 Which commands
- **Choice:** each step that `step_is_full_suite` matches, judged in the repo that holds the `run.sh` or `parallel_tests.py` word, else in the step's folder. Several suite steps: deny if any placed one qualifies.
- **Reasoning:** one owner of what a full suite is; `run.sh` and `parallel_tests.py` work from their own root.
- **Alternatives rejected:** `tests/run.sh` only: bare `parallel_tests.py` is a side door.
- **Trade-off accepted:** the existing gaps of `step_is_full_suite` stay.

### 9. Q1 A multi-script branch with one script uncommitted
- **Choice:** denied on the uncommitted diff. A committed tree passes. The change note says so.
- **Reasoning:** the Done when says uncommitted diff.
- **Alternatives rejected:** read the branch as well: it needs a base the item does not name.
- **Trade-off accepted:** an agent on such a branch commits first, or uses the scoped command.

### 10. Q2 Files under docs/
- **Choice:** a file under docs/ neither counts nor lifts the deny. Any other file outside the pair lifts it. This replaces the earlier change-note-only reading.
- **Reasoning:** agent-evals-74, 2026-11-29: otherwise the deny does not fire while a lane has uncommitted plan files.
- **Alternatives rejected:** only change notes, with `docs/plans/` lifting the deny: the gate is silent in nearly each lane.
- **Trade-off accepted:** an edit to `docs/toolkit-script-rules.md` beside the pair does not lift the deny.

### 11. Q4 When the user asked for the full suite
- **Choice:** the message says it by reader: a subagent or lane session reports to its caller; only the main session gives the user a `!` line. No flag.
- **Reasoning:** the global rules let only the main session hand the user a command.
- **Alternatives rejected:** one sentence for every reader: a subagent then writes a command for the user.
- **Trade-off accepted:** one more sentence in the message.

### 12. Doubt passes
- **Choice:** the call passes on no `cwd`, a relative `cwd`, a folder the shell expands, a wrapper that moves the directory (`env -C`, `sudo -D`, `systemd-run --working-directory`), a git error or an unborn HEAD.
- **Reasoning:** agent-evals-74, 2026-11-29: the gate fails open. A wrong deny blocks an agent; a missed deny is today's behavior.
- **Alternatives rejected:** default `cwd` to the hook's own folder: it can judge the wrong repo.
- **Trade-off accepted:** those forms run the whole suite.

### 13. D9 Which test file is the script's, and the plan-review rulings
- **Choice:** the exact `tests/scripts/test_<stem>.py`, `-` read as `_`. A test with another name passes.
- **Reasoning:** the toolkit rules put a script's tests at that name. Ruled by this lane session, 2026-11-29.
- **Alternatives rejected:** a text search for the script's name in tests: it overcounts and gives a wrong deny.
- **Trade-off accepted:** 52 of 144 scripts have no test of that name and are never denied.

Also ruled by this lane session, 2026-11-29, from plan review round 1: a suite step has a place only in a listed form
(decision 12 widened from a list of moving wrappers); `discover -s <dir>` is judged at `<dir>` (decision 8); AC6 reports
a failing `git status`, not each git error, since git_output cannot tell an earlier failure from no repo.

Ruled by agent-evals-74 (session), 2026-11-29, on the AC8 change: `unittest_start_folder` gives no place for any `-k` and
for any `-p`/`--pattern` value other than `test*.py` or `test_*.py`, joined spellings included. AC8's text stays.

## Direction & Constraints

Ruled by agent-evals-74, 2026-11-29, as readings of the Done when:

- A script under scripts/lib/ is a shared module, where the Quality check line allows the full suite: no deny there.
- Anything else in the diff (a second script, a test of another script, an untracked toolkit file) means no deny; files
  under docs/ are the exception (decision 10).
- Every error, and a repo that is not the toolkit checkout, means no deny: the gate fails open.
- A full suite the user types with `!` reaches no hook, so it needs no opt-out. No opt-out flag or variable.
- This lane session may rule on the criteria list itself; every Done when sentence stays covered.

Also from the brief: no edit to review/full_check*.py, lib/suites_on_github.py, lib/git_commit_calls.py or
gates/git_discipline_gate.py; no second command parser (program_words); no settings.json or CLAUDE.md edit except owner
lines in claude/.claude/scripts/CLAUDE.md. No full suite on this machine (user ruling of 2026-11-28).

Facts from the exploration: full_check.py and land_lane.py run the suite as a subprocess, so no hook sees it. Existing
hook tests send no `cwd`, so "no cwd, no deny" leaves them green. `bash -c '...'`, `bash -x tests/run.sh` and
`cd tests && bash run.sh` are existing gaps of step_is_full_suite and stay as they are.

Criteria list ruled by this lane session, 2026-11-29, under the delegation above: AC1 to AC9 accepted; AC5 says "not
exactly the pair" in place of "more than the pair". No criterion is cut. Coverage: 9 mapped, 1 fixed (AC9 got a test
line) of 9.

Phase 1 size (scripts +283, tests +467 against an estimate of 145 and 230) accepted by agent-evals-74 (session ruling),
2026-11-29: cut no test; later review fixes have no line limit; the final counts go to agent-evals-74.

Fails-before run, 2026-11-29: test_one_script_change.py with the hook of a worktree at 8186e3ea9: 24 failures. Every
deny test fails there: the one that names the scoped run, each way to start the suite (12 of 12), no scope host, the
background call (its subagent and forced-cap assertions come later in the same method and were not reached), the
foreground text, the four shapes, the commands run back (2 of 2), the reader text and the failing `git status`.

Comment reword on `SCOPE_FLAG_OPTIONS` at memory_cap_scope.py:336 ruled by agent-evals-74 (the orchestrating session),
2026-11-29, on the cap-reached stop; no further review rounds for it.

Fails-before rerun on the closed Phase 1 tree, 2026-11-29, with the hook of a worktree at 8186e3ea9: 36 failures, all in
test_one_script_change.py. Every deny case fails there, the background, subagent and forced-cap cases each on its own;
each way to start the suite (13 of 13), the seven shapes, the merge and `cd <dir> &` rows and the first-place cases too.
This replaces the 24-failure run above.

Fails-before run on the Phase 2 tree, 2026-11-29, same old hook: 37 failures, each deny case failing. It replaces the 36 above.

C1 and C2 of the Phase 2 close pass ruled by agent-evals-74 (the orchestrating session), session ruling, 2026-11-29:
C1 fold the assertion of test_the_scoped_deny_replaces_the_foreground_text into the test that keeps it
(test_each_command_in_the_reason_passes_the_hook) and delete that test; C2 delete row pattern_test_underscore_star from
test_a_unittest_pattern_of_the_whole_folder_keeps_its_place (unittest_discover covers its pattern); both were added by
this branch, the no-deletion note stays for every test on 8186e3ea9.

Rename of `deny_text` in lib/one_script_change.py to `one_script_deny_text` (the duplicate-check found the gate's own `deny_text`) and the reworded owner line at claude/.claude/scripts/CLAUDE.md:27 (owner-line form): chosen by this lane session, 2026-11-29.
