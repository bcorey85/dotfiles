# Memory-cap deny text keeps the test runner's exit code

Queue item `memory-cap-deny-text-teaches-a-test-command-whose` (criteria owner `session`). The second item of the lane,
`a-foreground-full-suite-run-with-no-memory-cap-is`, already passes on 9045a811f and is out.

## Scope

- In: `DENY_TEXT` and `background_deny_text()` in `claude/.claude/scripts/lib/memory_cap_scope.py`,
  `tests/scripts/test_memory_cap_scope.py`, `tests/scripts/test_quality_check_cap.py`, one change file under `docs/changes`.
- Out: which commands are denied, allowed or rewritten. `inline_interpreter_hint.py`, `git_discipline_gate.py`,
  `phase_asks.py`, `review_asks.py`, `review_fix.py`, `script_utils.py`, `pull_keep_index.py`,
  `tests/parallel_tests.py`.

## Phase Status

- [x] Phase 1: the deny texts teach a form that keeps the exit code (risk: low)

## Phase 1: the deny texts teach a form that keeps the exit code

Bug: `DENY_TEXT` shows `<prefix> python3 -m unittest discover | tail -20`, which exits 0 when the runner fails.

1. `DENY_TEXT`: both examples send the output to `/tmp/check.log` (the file the quality-check-cap text names) with
   `> /tmp/check.log 2>&1`, and hold no pipe and no later step. The first example names one test module
   (`python3 -m unittest test_x`), so it passes in the foreground. The second is `bash tests/run.sh`, and the text says
   it needs run_in_background set to true. The text says to read the log in a later call, since a pipe into tail or a
   later step hides a failing exit.
2. `background_deny_text()`: the same exit-code clause, from one shared constant, on every host. It names no
   `systemd-run` where `cap_available()` is False.
3. The example commands live in one tuple that `DENY_TEXT` is built from, so the test reads the commands from it and
   asserts each one is in the text.

#### Tests

- A new test runs every backticked command of `DENY_TEXT` that starts with the capped prefix and names a program, with stub programs that exit 3 and a stub `systemd-run` first on PATH, the log path pointed at a temp folder, and asserts each exits 3. It fails before the change on the `| tail -20` example. It also asserts that it found one command for each entry of the example tuple.
- A new test feeds each example to the hook: the named-module one in the foreground and the full suite in the background both give no output. It feeds both twice to `quality_check_cap.py` through its own events only if the test file for that gate already has a helper for it; else the plan's hand run of it is enough.
- A new test asserts `background_deny_text()` holds the exit-code clause with `cap_available` True and False, and no `systemd-run` when False.

#### Automated Verification

- [ ] Named tests pass: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_memory_cap_scope.py`
- [ ] Lint passes: `bash tests/lint.sh claude/.claude/scripts/lib/memory_cap_scope.py tests/scripts/test_memory_cap_scope.py`

## Plan Deviations

- Phase 1: ruling 1 (lane session, owner session, 2026-11-28): the fix pass's rewrite of the phase's lines in memory_cap_scope.py is accepted.
- Phase 1: ruling 2 (lane session, owner session, 2026-11-28): quality_check_cap.py imports CHECK_LOG from memory_cap_scope; its text is byte-identical and CHECK_LOG has one owner.
- Phase 1: ruling 3 (lane session, owner session, 2026-11-28): ask f089f67e075d6d9f accepted; EXIT_CODE_CLAUSE says to use a log name of one's own when another session may be running checks.
- Phase 1: ruling 4 (lane session, owner session, 2026-11-28): ask e257d49c4ece11b9 rejected; the path stays /tmp/check.log, and ruling 3 covers the overlap.
- Phase 1: ruling 5 (lane session, owner session, 2026-11-28): the exit-3 test gets a `tail` stub that exits 0, and asserts the old `| tail -20` form exits 0 under the stubs.
- Phase 1: ruling 6 (agent-evals-6b, relaying a user ruling, 2026-11-28): no local full suite; the script-tests GitHub run on the pushed hash is the suite result.
- Phase 1: ruling 7 (lane session, owner session, 2026-11-28): the review ask on the repeat assertion in test_quality_check_cap.py is rejected; the assertion pins the gate as it is, and no allow decision changes here.
