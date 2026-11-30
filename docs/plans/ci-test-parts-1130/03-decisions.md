# Design Decisions — ci-test-parts-1130

> Status: 8/8 resolved

## Resolved

All picks are by the lane session, 2026-11-30, inside the brief's files and criteria.

### 1. Where part mode lives
- **Choice:** a new `tests/suite_parts.py` that imports `parallel_tests`; `parallel_tests.py` never imports it.
- **Reasoning:** `test_gate_commands.py` copies `parallel_tests.py` alone into a scratch repo and runs it.
- **Alternatives rejected:** a `--part` flag in `parallel_tests.py`: mixes the split, the report format and the check into the runner.
- **Trade-off accepted:** one more file.

### 2. How parts are balanced
- **Choice:** part I of N takes every Nth job of the heaviest-first list; `HEAVY_FIRST` is refreshed from the measured run; the last sort key is the file name. Changed after the plan review's ALT, by the lane session, 2026-11-30.
- **Reasoning:** consecutive shards of a file go to different parts; simulated worst part 152 s against 143 s for a greedy split over measured seconds.
- **Alternatives rejected:** a seconds table with a greedy split: a table to keep up for 9 s.
- **Trade-off accepted:** the list ages; a stale entry only shifts balance.

### 3. How the final job learns what ran
- **Choice:** each part prints a compact JSON report into a job output; the final job checks the union against the whole job list.
- **Reasoning:** proves coverage from counts, needs no new action.
- **Alternatives rejected:** upload/download-artifact: two new dependencies. Matrix result alone: a part list that skips a part passes unseen.
- **Trade-off accepted:** the workflow lists one output line per part.

### 4. Lint, duplicate check, review-gate check
- **Choice:** every part runs all of `tests/run.sh`.
- **Reasoning:** about 4 s in the measured run; nothing can be dropped.
- **Alternatives rejected:** a separate job: a second path through run.sh.
- **Trade-off accepted:** a lint failure shows red in every part.

### 5. Part count
- **Choice:** 6 parts; SHARDS adds review_fix 4, git_discipline 3, gate_commands 2, verify_branch 2.
- **Reasoning:** 3270 s over 24 cores is about 140 s; the slow run measured (3840 s) is about 160 s.
- **Alternatives rejected:** 4 parts: the slow run nears five minutes. 10 parts: two pushes fill the 20-job limit of a free account.
- **Trade-off accepted:** the local run starts more processes for those files.

### 6. Names
- **Choice:** the final job keeps the name `script-tests`; the matrix job is `part`.
- **Reasoning:** readers use the run's conclusion; the job name people know stays the verdict.
- **Alternatives rejected:** none
- **Trade-off accepted:** none

### 7. The single-run count on the same hash
- **Choice:** the number of tests unittest loads from every test file at that hash, proved on 95af50315 against the 9360 its single run printed.
- **Reasoning:** the workflow has no unsplit run any more and no full suite runs on this machine.
- **Alternatives rejected:** a dispatch input for an unsplit run: a permanent option for one proof.
- **Trade-off accepted:** a loaded count, not a second run.

### 8. Proof that the final job fails
- **Choice:** one GitHub run of the branch is cancelled and its final job read.
- **Reasoning:** two green runs pass even without `if: always()`.
- **Alternatives rejected:** a commit with a failing test: noise on the branch.
- **Trade-off accepted:** a failed part is not observed on GitHub; a failed job fails its run anyway.

## Direction & Constraints

- The brief asks for a short spec: goal-blind research and the architect stages were not run; the lane read the code and the GitHub docs itself.
- GitHub docs read 2026-11-30: `needs.<job>.result` is success, failure, cancelled or skipped; matrix outputs combine across legs and need unique names; fail-fast defaults to true; `always()` runs even when cancelled; 20 concurrent jobs on a free account.
- Criteria list, ruled by the lane session, 2026-11-30: a failed part needs no suite rerun by us (GitHub's re-run of failed jobs keeps the other parts' outputs); five minutes is measured for the ticket, not enforced by the run. AC4, AC7, AC9, AC12 and AC13 are manual: the test bar allows no test for them.
- Test bar check of `test_suite_parts.py`, asked by session agent-evals-6b, made by the lane session, 2026-11-30: kept the every-test-once test, the absent-part test (exit code only) and the failing-part test; the ran-fewer test is cut (a hand-edited report, and `count_problems` is already tested), so AC5 is manual. In `test_run_sh.py` the scope assertion is cut: a GitHub run's scope is always full.
- AC11 moved to Manual only, ruled by the orchestrating /code session, 2026-11-30 (criteria owner is `session`): a job list that differs between runners fails the final check loudly, and a unit test of directory order depends on the filesystem. No other criterion changed.
- Note restore, ruled by session agent-evals-6b, 2026-11-30: restored lines 5 and 26 of the sharding-runner change note to their text before this lane; the note leaves the diff.
- Close-pass test additions, checked against the bar by the lane session, 2026-11-30: the failing-part test of `run.sh` stays (a swallowed exit ships a red test as green), with its wording assertion cut; the split-file fixture assertion is cut.
- `suite_receipt.py` docstring line 7, ruled by session agent-evals-6b, 2026-11-30: edited on this branch, that one line only; nothing queued.
- `suite_parts.py` line 14 keeps its nested call, ruled by the lane session, 2026-11-30: a named folder before `sys.path.insert` fails ruff E402.

## GitHub evidence

- Run 46483723914 on 063943605: success, 9364 tests in 285 files over 6 parts, slowest part 188 s.
- Run 46485258139 on b270580ff: success, 9365 tests in 285 files over 6 parts, slowest part 232 s.
- Run 46486149394 on c9c742344, cancelled by the lane while the six parts ran: run conclusion cancelled, `script-tests` job failure ("the part jobs ended as: cancelled"). `pull_keep_index.py` printed "concluded cancelled"; `ci_run.py` and `github_run.py` accept only conclusion success.
- Tests unittest loads: 9364 on 063943605, 9365 on b270580ff, 9365 on c9c742344 (9360 on 95af50315, equal to its single run). Each equals the run's total on that hash.
