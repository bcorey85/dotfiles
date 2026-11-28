# parallel_tests gives each test process an empty stdin

A Bash call whose command holds a heredoc runs with an open socket as stdin; other calls get `/dev/null`.
`tests/parallel_tests.py` starts each worker with the stdin it inherited, so a test that reads stdin waits for an end
of file that never comes. Reproduced 3 of 3 with `test_comment_bloat_gate.py` in a heredoc call: the worker waits in
`unix_stream_read_generic` on fd 0, in `hook_input.read_stdin_text`. The same run with `</dev/null` ended in 17.8 s.

## Scope

- In: `tests/parallel_tests.py`, `tests/scripts/test_parallel_tests.py`, one change file under `docs/changes/`.
- Out: `tests/run.sh`, `git_discipline_gate.py`, `phase_asks.py`, `review_asks.py`, `review_fix.py`,
  `script_utils.py`.

## Phase Status

- [x] Phase 1: each worker starts with a null stdin (risk: low)

## Phase 1: each worker starts with a null stdin

1. In `run_job_in_slot`, pass `stdin=subprocess.DEVNULL` to the `subprocess.Popen` call that starts a worker.
2. In `tests/scripts/test_parallel_tests.py`, add a test that writes a fixture test file which reads `sys.stdin` to its
   end, starts the runner with a pipe as stdin that stays open and with its output in a pipe, and asserts that the run
   ends with exit code 0 and names the file as OK. The wait is bounded, and the runner and its worker never outlive
   the test: set `TEST_FILE_TIMEOUT_SECONDS` below the wait.
3. Add a change file of kind fix with `python3 ~/agent-evals/bin/build_changes.py new`, with `--by
   claude-code/claude-opus-5-5 --root docs/changes`; it names the test as `file::test`. Then rerun
   `build_changes.py --root docs/changes`.

#### Automated Verification

- [ ] `python3 tests/parallel_tests.py test_parallel_tests.py` passes, and the new test fails with the change to
  `tests/parallel_tests.py` undone.
- [ ] `bash tests/lint.sh tests/parallel_tests.py tests/scripts/test_parallel_tests.py` passes.

## Plan Deviations
