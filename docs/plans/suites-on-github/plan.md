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
- [x] Phase 2: lane-brief.md says which CI result counts (risk: low)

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
4. A repo with `Full suite: CI` keeps its local check only when `suites_on_github.may_run_locally` holds for it.
5. The scoped and named test runs leave out each command `may_run_locally` does not hold for, and name it in the result.
   A command left out never reads as passed. Base runs start only for commands that ran, so none starts for a skipped one.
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
- `suites_on_github.may_run_locally`, one helper of at most 55 lines for items 4 and 5: a command runs only when each
  step is a lint step or a named test step. Anything else, unrecognized lint included, is left out. A lint step starts
  with `ruff check`, `eslint`, `mypy`, `pyright`, `tsc`, `shellcheck`, `cargo clippy` or `go vet`, bare or through `npx`
  or `pnpm exec`. A named test step starts with a listed runner or the repo's `parallel_tests.py`, then, after only
  `-q`, `-v` or `-x`, a test file (present, except for `parallel_tests.py`, which takes names). It has no assignment or
  `env`, no folder word, no `@` word and no ignore, exclude or deselect flag. A package-manager or make script is left
  out, lint and test. Programs are read by `memory_cap_scope.program_words`; no command parser is added.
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
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): keep the plan and its 460/900 line limits. The fix
  pass's changes to check_scope.py, makefile_text.py and memory_cap_scope.py are reverted. The rule is inverted: a command
  runs only on named conditions. This overturns the earlier reject of the rspec and phpunit finding; the rejects on
  review_loop_script.py and the check_scope.py comment stand.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): per-step judging, a test step names a present test
  file, no folder word and no ignore, exclude or deselect flag. `-k`, dotted unittest, package and folder runs go to CI.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): helper limit 55 lines. No assignment or `env`, only
  `-q`, `-v` and `-x` before the file, no `@` word. Package-manager and make scripts are left out; this drops the lint
  and typecheck script names ruled in on the same day, since AC1 outranks them. AC1 is judged on commands that a repo
  config, plan, skill or coder on this machine really uses (dotfiles, agent-evals, agent-ledger-dev). A contrived command
  that still runs a suite is a known limit in the change note, and a reviewer finding that only adds one is rejected.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): the review of cec1c6738 runs with the full check
  skipped, in place of the brief's CI-first order. Its cap stop is ruled by that session: the `is_named_test_step`
  docstring finding is accepted, the fix edits stay, and any later finding about wording alone is rejected.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): the helper's 57 lines are accepted for this tree.
  The overrun of the 55 line limit is docstrings and named paths. The helper gets no further logic lines.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): the /refactor finding that `stray_gate_passes` reads
  the setting a second time is skipped and queued. Only the user switching the file off during one gate run reaches it,
  and no session hit it. The left-out-is-None fix stays, its test is not edited, and the case is a known limit in the
  change note.
- Ruling (session agent-evals-6b, 2026-11-29, no criterion changed): the docs-only rule is accepted as narrowed in
  `phase-2-draft.md` (the branch's newest run is green and the diff to it lists no workflow path), stricter than Phase 2
  item 1. The section's opening paragraph (LB05, no local full suite with the setting on) ships metered as a third rule.
  The change file's kind is `structured`. Detectors and scenarios wait for the agent-evals worktree that session names.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): Phase 2 goes ahead. LB03 to LB07 are taken, so the
  scenarios are LB08, LB09 and LB10, in the agent-evals branch bench/suites-on-github-scenarios. The rule text starts
  from v3's lane-brief.md (fd5717c75), which was read and covers no draft line.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): a push the gate refuses after the v3 merge is
  reviewed first, from the base the gate names, with the full check skipped and no CI run named. The branch is pushed on
  its pass, and the branch-end review names the CI run. The scope of the merge's review is its conflict resolutions and
  their callers. The same order holds for a later push refused that way. full_check.py gets no added line.
- Ruling (this lane session, 2026-11-29, no criterion changed): the review loop stopped on base 68723bc38, because v3
  does not merge cleanly into it. The review runs from 20fdf65e9, the v3 tip that was merged. That diff is wider: it
  holds the branch's whole change over v3, conflict resolutions included, and none of v3's own code.
- Ruling (this lane session, 2026-11-29, no criterion changed): that review converged with two test fixes, 10 added
  lines in test_git_discipline_gate.py. They make the refused-push test ask the lane rule itself. The branch's tests are
  910 added lines against the limit of 900, and the overrun is accepted.

- Ruling (this lane session, 2026-11-29, no criterion changed): the meter tasks are worded for a first line
  `suite: <run id>`, and the local-suite task for one code block. LB08 and LB10 had no off-arm violation and were rewritten
  once, as LB11 and LB12; LB12 had none either and is dropped as NO-EFFECT.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): the opening paragraph does not ship. The condition is
  in the section heading, and the bullets were run again with that exact text, as LB13 and LB14, and as LB15 and LB16 in a
  TypeScript lane (this lane session's ruling). Both bullets moved: 32 of 32 with, 0 of 32 and 6 of 32 without. The first ruling that the paragraph ships as a third rule is replaced.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): both bullets have to clear the bar for AC3. They do.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): the `lane-brief.md` commit waits until the bench branch
  with its finding is on bench-base. LB15 and LB16, a lane session ruling, stand.
- Ruling (session agent-evals-c3, 2026-11-29, no criterion changed): the bench branch landed as bench-base 3949862b, so the
  commit goes ahead. The detector and test cleanups left out of 5062dfa2 get no follow-up. The UQ01 finding keeps its text.
- Ruling (this lane session, 2026-11-29, no criterion changed): the branch-end review's two asks are rejected in this branch.
  The `## Final report` text of `lane-brief.md` says to push once the suite passes, in a chained command the lane push
  exemption does not cover; a reword needs its own rule-meter runs, so it is reported to agent-evals-c3. AC3 gets no wording
  test, since its text is measured by the rule meter.
- Ruling (this lane session, 2026-11-29, no criterion changed): the branch-end /refactor finding is fixed: the superseded
  `phase-2-draft.md` is deleted. Its text is in commit a9e092438.
- Ruling (this lane session, 2026-11-29, no criterion changed): the branch-wide review's two asks are rejected in this
  branch and reported to agent-evals-c3. With the setting on, a check that resolves to no command reads as skipped by the
  setting; item 3's order and a test hold that on purpose, and it fails closed. The comment at `review_loop_script.py:845`
  is in a file this lane does not touch. The README line length is format only, rejected.

- 2026-11-29: Keep plan as written. Ruled by the session, not the user at 2026-11-29 01:21.

  The ruling: agent-evals-6b 2026-11-29: plan and 460/900 kept; fix-pass parser reverted; may_run_locally runs a step only on named conditions

  The disagreement:
  PLAN-IMPACT: [plan-drift] the plan says "Size estimate: 230 lines of code, 450 lines of tests. Stop and report at more than twice that." `git diff ee1a5a263 --numstat` gives 628 added code lines (limit 460), 240 of them in check_scope.py, and 942 added test lines (limit 900). check_scope.py went from 928 to 1150 lines. The fixes above add more, so the orchestrating session must rule on the size before another pass.
