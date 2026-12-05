DUCK     Phase 1: caps the size of a page print, refuses a second page print in one Bash call (POSIX session plus leader start time), reprints a waiting page whole at exit 0, and accepts a quote only from the last 2,000 characters of the body.
DUCK     Phase 2: adds `moments` and `moments.jsonl`, makes `check` require a done row per group, saves mechanical rows from `hillclimb_waste.py`, and moves the waste list into the reader brief.
DUCK     Phase 3: collects the loaded steering files in `check`'s existing pass, prints and saves them at exit 0, and adds `steering` with strict answers.
DUCK     Phase 4: rewrites one queue-template line.
DUCK     Phase 5: close pass (meter scenarios and fresh checks).

GAP      Phase 1, step 9 and Files  The one-page rule breaks `test_run_rendering.py` inside Claude Code; the phase runs that file but does not list it.
         Evidence: `/home/brandon/dotfiles-hillclimb-hotfix/tests/scripts/test_run_rendering.py:108-143`: two tests call `cmd_next` twice in one process under `mock.patch.dict(os.environ, self.env)` with no `clear=True`. `setUp` pops the session id from `self.env` only. A scratch run of the same pattern left `CLAUDE_CODE_SESSION_ID` set. The agent shell has it set. `/home/brandon/dotfiles-hillclimb-hotfix/tests/parallel_tests.py:123-134` drops only passed-through git config. The file is GREEN now (9 tests, 0 failed, run in this session).
         Reading: both calls share one `os.getsid(0)` and one leader, and the second accepted quote goes on to print a page, so step 7 refuses it. The plan isolates only `run_script` of `test_hillclimb_reads.py`. The file passes on CI (no session id) and fails in the coder's run, so the Test-verified criterion goes red there. The coder must edit a file outside the phase's Files, or may weaken the rule.
         Enumerated: `rg -l "hillclimb_reads" tests/scripts` -> 3 files (test_hillclimb_reads.py, test_hillclimb_skill_text.py, test_run_rendering.py); only test_run_rendering.py calls `cmd_next` twice in one process and is unlisted. Sites: 2 tests.

GAP      Phase 1, step 9  The tests whose behavior changes are listed by site, and one is missing.
         Evidence: step 7 says "a printed target that waits with no `--quote` ... prints whole", exit 0. `/home/brandon/dotfiles-hillclimb-hotfix/tests/scripts/test_hillclimb_reads.py:938-940` asserts exit 1 and "NEEDS A QUOTE ... no quote given". Step 9 names only :353, :410-423 and :881-895.
         Reading: this test goes red and is not one of the changes step 9 allows ("the unchanged cases are GREEN before the change"). A coder can read the failure as a regression. The update is probably guessed right. Shared property: a waiting page, `next` with no quote.
         Enumerated: `rg -n "NEEDS A QUOTE" tests/scripts` -> 3 hits. :940 is the one that breaks. test_run_rendering.py:127 and :142 are assertNotIn.

GAP      Phase 1, Success Criteria (AC19)  The `PrintTooLarge` stop has no check, and the one size criterion is true before the phase.
         Evidence: `/home/brandon/dotfiles-hillclimb-hotfix/docs/plans/hillclimb-hotfix-1130/acceptance-criteria.md:33-34`: "stops loudly ... shown by the Agent-run render and a scratch check". The plan's Agent-run only prints the page count and the largest size "below 29,000 bytes". `spec.md:65` says the largest print is already 25,653 bytes.
         Reading: no page of run 11da15ff8f47 reaches the stop, so the render passes with `PrintTooLarge` missing or wrong. The scratch check that AC19 names (refuse, name item/page/size, record nothing) is in no phase's steps or criteria.

GAP      Phase 2, waste-check report (SKILL)  A reader's off-list kind is in the file but in no report line.
         Evidence: `spec.md` line 33: "the script stores any non-empty `kind`". The report step: "one line for each waste kind of the reader brief and each other kind of a `mechanical` row".
         Reading: a reader who writes `re read` or `stops` gets a row and a count on the `kinds` line, but no report line; the count of the real kind is split. `defect` is not a waste kind, so it is correctly out. The text does not say what the report does with any other moment-row kind.

NIT      Phase 2, reader brief  `rework` has two readings. The new waste label is "a rework round, or a review or fix round that changed nothing". The kept defect line at `/home/brandon/dotfiles-hillclimb-hotfix/claude/.claude/skills/hillclimb/SKILL.md:71` is "rework: the same thing done again after it was wrong", with `kind` `defect`. One event fits both, and the counts depend on the reader.

NIT      Phase 3, step 4  "its `fold` adds `rendering.steering_named`". `rendering` is None for a gone item (`/home/brandon/dotfiles-hillclimb-hotfix/claude/.claude/scripts/lib/run_rendering.py:3` and :49-50), so a coder needs a guard that the step does not mention. The gone-item `check` tests would catch it. The plan also does not say whether a stale (not opened) transcript's agent file counts as loaded.

NIT      Phase 2, step 1  It corrects the "never transcript text" claim in `read_run_store.py`. `/home/brandon/dotfiles-hillclimb-hotfix/claude/.claude/scripts/tools/hillclimb_reads.py:14-15` says state "holds no transcript text", and no step changes it; Phase 1 step 7 covers only exit codes and the one-page rule in that docstring. Moments quotes make both false.
         Enumerated: the `read_run_store` docstring wraps, so a line search misses it. `rg -n -i "no transcript text|never transcript" claude/.claude` -> 1 hillclimb hit (`hillclimb_reads.py:15`) plus the docstring step 1 already names: 2 sites. The hit in `review/handback_store.py:46` is another store.

NIT      Phase 3  `steering` exits 1 when "a line is bad", but step 6 does not say that nothing is then saved.

NIT      Phase 1  12 files, no `— atomic:` reason. Phases 2 and 3 have 10 each.

NIT      Phase 2  `save_mechanical` saves a line once, so two identical printed lines in one run count once in `kinds`, while the report's `moments: N` counts both. A label that changes after `list --run` (second transcript of the same name) makes rows save again and breaks the match on `file`.

DOUBT    (not a finding, cannot be settled from this machine)  Phase 1 rests on each Bash call having its own POSIX session. I ran it on Linux: direct and `bash -c ... | cat` in one call give the same `os.getsid(0)`. The plan calls macOS declared-only and puts its check Out of Scope, while `/home/brandon/dotfiles-hillclimb-hotfix/CLAUDE.md` requires all four platforms. If the harness does not detach calls on macOS, every second page is refused, and the fail-open path (`ProcessQueryError`) does not fire.

Claims settled, no finding: HEAD is the plan's base commit; the six new modules are absent and the nine test files exist; `hillclimb_reads.py` is 800 lines and SKILL.md 194; SKILL line 40 matches; plan test line references match; `plan_check.py check` exits 0 with no output; HC16 and HC17 exist; `work_live_census.py:2727-2763` handles the three attachment shapes; `QUOTE_MIN_CHARS` is 30, so the 40 characters in the SKILL text is the SKILL's own figure, as today. Phase 2's `check` exit code does not break `test_run_rendering.py:159-193`: those calls assert text, not an exit code. The six Phase 1/2 test files run 185 tests, 0 failed, before any change (no full suite run).

VERDICT: NEEDS CHANGES (0 blocker, 4 gap)
