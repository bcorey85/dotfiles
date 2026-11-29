# Suites on GitHub: one user-level setting moves the full suite to CI and lets a lane push before review

A machine where the user wants no local full suite has no setting for it: each review needs `--skip-gate full-check`,
the base run and a whole-suite test command still start, and push rule 8 refuses the push that a CI run needs. Source:
agent-evals `queue/a-suites-on-github-setting-that-full-check-the.md`.

## Scope

- In: new `claude/.claude/scripts/lib/suites_on_github.py`; `review/full_check.py` (`run`, `main`, one constant);
  `review/full_check_gate.py`; `review/review_loop_scoped_tests.py`; `lib/full_check_receipt.py`;
  `gates/git_discipline_gate.py` rule 8; one new lib module for the lane push test; owner lines in
  `claude/.claude/scripts/CLAUDE.md`; tests; one change file under `docs/changes`.
- Out, other lanes hold them: phase_asks.py, review_asks.py, review_fix.py, review_fix_asks.py, review_fix_state.py,
  review_loop_intake.py, review_loop_main.py, review_loop_packet.py, review_loop_post_cap.py, review_loop_script.py,
  script_utils.py, plan_format.py, handback.py, quality_check_cap.py, memory_cap_scope.py (import only where needed).
  Also out: any settings.json, every other CLAUDE.md, bash-safety-gate.
- Nothing here creates `/etc/claude-toolkit/suites-on-github`. Only the user does. Tests pass a fake path as an
  argument. No environment variable turns the setting on; one can only force it off (Phase 1 item 8).
- No full suite and no full_check.py run on this machine, by any agent: GitHub runs them. Run touched test files only,
  as `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3
  tests/parallel_tests.py <test file name>`.
- Size estimate: 230 lines of code, 450 lines of tests. Stop and report at more than twice that.

## Phase Status

- [x] Phase 1: the setting, the loop and the push gate (risk: high)
- [ ] Phase 2: lane-brief.md says which CI result counts (risk: low)

## Phase 1: the setting, the loop and the push gate

Commit: suites-on-github: a user-level setting skips local full suites and lets a lane push its own branch

1. `lib/suites_on_github.py` owns the setting. `read_setting(source=DEFAULT_SOURCE)` gives `on` and the never-exempt
   branches. First line `on`, each later line one branch name; any other content is off. Fail closed: the file and
   every parent folder up to the source's top must be no symlink, owned by uid 0 and not writable by group or world;
   any error is off. Nothing here writes it. `DEFAULT_SOURCE` is `/etc/claude-toolkit/suites-on-github`, uid 0, top `/`.
2. The setting is resolved by the outer callers (`full_check.main`, the loop host, the gate's `run`), each with the
   source as an argument or attribute; `full_check.run` takes the resolved answer and is off by default.
3. `full_check.run`: ci_run first, then the caller's skip, then the setting. The result is
   `not run (skipped by the suites-on-GitHub setting)`. The row keeps `skipped: true` and gains `skipped_by: setting`;
   its problem text is its own. No command starts.
4. A repo with `Full suite: CI` keeps its local check, unless that command itself runs a full suite.
5. The scoped and named test runs leave out each test command that is not targeted, and name it in the result. Base
   runs start only for commands that ran, so none starts for a skipped one.
6. Push rule 8, after PUSH_CHANGED and the notes check, lets one push through: the setting is on; the push is the sole
   git command, plain placement, plain flags; `origin`, to the checked-out branch's own name; from a linked worktree
   whose lane entry names that branch; the branch is not main or master, not origin's default (unknown refuses) and
   not a never-exempt branch. It records nothing as reviewed. Every error refuses. With the setting off the refusal
   is byte for byte the same. `gh pr create`, merges and pushes of any other branch keep rule 8, and the rule 8 ask
   check stays in force.
7. `/review resume` with a run on an older tree stays unverified through `lib/ci_run.py`; nothing changes there.
8. `SUITES_ON_GITHUB_OFF` (a constant of `lib/suites_on_github.py`), set to any non-empty value, forces the setting
   off before the file is read. No value of it turns the setting on, unset and empty included: a test shows each with
   no file and with an off file. `tests/scripts/toolkit_paths.py` sets it at import, beside `guard_real_ledger()`, so
   each test's subprocess is forced off; a helper that builds a fresh environment (`run_raw` in
   `test_git_discipline_gate.py`, `self.env` in `test_review_loop_script.py`) takes it from that one place. A test that
   turns the setting on runs in process with a fake source and drops the variable through `mock.patch.dict`.
   The gate reads its own environment: with the gate forced off, `SUITES_ON_GITHUB_OFF= git push origin lane` stays
   refused, and a prefix on the command opens nothing.

Notes for the coder:

- The source is a tuple of path, owner uid and top folder, so a test passes a temp folder with its own uid and top.
- On only when the file is a regular file, no symlink, owned by the uid and not group or world writable; the same for
  each parent folder up to and including the top; first line exactly `on`; each later line one plain branch name with
  no space.
- `full_check.py` holds 986 lines: keep it at 1000 or under. Its constant is `NOT_RUN_SETTING_SKIPPED`.
- The host resolves the setting in `init_full_check_state` (`self.suites_setting = DEFAULT_SOURCE`, then read in
  `run_check`); `full_check_command` is empty when the setting skips the check, as for a caller's skip.
- Whole-suite test for a command: `check_scope.runs_tests` and scope not targeted, or
  `memory_cap_scope.foreground_full_suite` (it catches `bash tests/run.sh`). One helper, used by items 4 and 5.
- Item 5 belongs in `scoped_run_within`. When each command is left out, the run is a `coder_gate.ScopedRun` with
  `gave_no_result` False and `ran_nothing` True.
- Readers of the receipt row to test: `verify_common.full_check_state`, `capped_review.effective_status`,
  `full_check_receipt.valid_receipt` and `receipt_problem`, `loop_transcript.missing_receipt_reason` (the one that
  accepts), and `tools/suite_receipt.py` (a skip row gives no green). The push gate reads only `reviewed_tree`.
- The push test goes in a new lib module. It shares the sole-step test that `push_is_notes_only` makes today, taken
  out into one function. Use `notes_only_push.has_plain_placement` and `pushed_branch`, `git_calls.is_linked_worktree`,
  `lane_entries.entry_containing`, `git_subcommand_options.PROTECTED_BRANCHES`,
  `script_utils.remote_default_branch` and `current_branch` (import only). Compare the own
  branch exactly and the refused names in lower case. An error
  refuses the push and prints one stderr line that names the gate.
- `run`, `main` and `check_push_reviewed` take the source as an argument with the default. Gate tests that turn the
  setting on call in process.
- Write the tests first. Run each new test before its code, and report the failing test names with the first error
  line of each.

#### Automated Verification

- [x] `python3 tests/parallel_tests.py test_suites_on_github.py`: on, off, each bad shape, owner, mode and symlink.
- [x] `python3 tests/parallel_tests.py test_full_check.py test_full_check_gate.py test_full_check_receipt.py`: no command
  starts, the base run included; each reader of the row refuses it, and the hand-back gate is the only one that accepts.
- [x] `python3 tests/parallel_tests.py test_git_discipline_gate.py`: the lane push with the setting on and off, and each
  refused push.

## Phase 2: lane-brief.md says which CI result counts

Commit: lane-brief: which CI run counts, and a docs-only push

Blocked by: the rule-meter-outside-claude-md lane, which holds the scenario file.

1. Two metered rules in `_shared/lane-brief.md`: the run on the pushed hash that ended green counts; a docs-only push
   that starts no run is covered by the last green run of the commit before it.

## Plan Deviations

- Ruling (session agent-evals-6b, 2026-11-28, no criterion changed): go on the design, with the file format, fail-closed
  read, own words for the skipped row, no record on an exempt push, and failing tests shown first. Phase 2 waits for the
  rule-meter-outside-claude-md lane.
- Ruling (session agent-evals-6b, 2026-11-28, no criterion changed): one environment variable may force the setting
  off, set in one shared place for tests. It never turns the setting on. The `Full suite: CI` handling in item 4 stays.
