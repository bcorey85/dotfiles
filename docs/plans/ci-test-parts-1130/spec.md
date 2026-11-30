# Split the script-tests GitHub run into parallel parts

> Ticket: ./00-ticket.md
> Decisions: ./03-decisions.md
> Date: 2026-11-30

## Summary

The script-tests workflow runs the suite as six parts, one runner each. A final job named `script-tests` fails unless every part succeeded and the parts together ran every test once. The slowest part ends in under five minutes.

## Phase Status

- [ ] Phase 1: Parts on GitHub (risk: high)
- [ ] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Part mode lives in a new `tests/suite_parts.py`; `parallel_tests.py` never imports it.
2. Part I takes every Nth job of the heaviest-first list; `HEAVY_FIRST` is refreshed. Trade-off: the list ages.
3. Each part's report is a job output; the final job checks the union.
4. Every part runs all of `tests/run.sh`.
5. Six parts; more files in `SHARDS`.
6. The final job is named `script-tests`, the matrix job `part`.

## Approaches Considered and Not Taken

Three.

- A table of measured seconds with a greedy split: 9 s faster in a simulation, for a table to keep up.
- Artifact actions for the reports: new dependencies.
- One runner with more cores: not free, and one process of 494 s still bounds it.

## Constraints

- No full suite, no `tests/run.sh` and no `full_check.py` on this machine (brief).
- Change no other test file's content than `test_run_sh.py` and the new `test_suite_parts.py`.
- `test_gate_commands.py` copies `parallel_tests.py` alone into a repo and runs it (exercised): it imports no sibling module at load.
- With no part named, `bash tests/run.sh` and `python3 tests/parallel_tests.py [files]` keep their output, exit codes, summary file and receipt.
- `test_parallel_tests.py` expects `test_review_loop_script.py` in 4 processes.
- GitHub checks out with depth 1; a part never reads the markdown-only scope: it always splits the full job list.
- Workflow actions stay pinned; no new action.

## External Contracts

- GitHub Actions (declared-only, exercised by the two GitHub runs of this branch): matrix legs' outputs combine when names are unique; a job with `if: always()` runs when a needed job failed, was cancelled or was skipped; `fail-fast: false` lets the other legs end.
- `lib/github_run.py`, `lib/ci_run.py`, `lib/branch_ci.py` and `pull_keep_index.py` read the run's status and conclusion only, never a job name: no change.

## Approach

`parallel_tests.py` splits `main` into running a job list and reporting it, so `suite_parts.py` runs a subset of `build_jobs()` through the same code. `suite_parts.py` holds the split, the report and the check.

## Dependencies

None to install.

### Reuse Map

| Unit | Location | Use |
|---|---|---|
| `build_jobs`, `run_job`, `count_problems`, `read_shard_report`, `slot_count` | `tests/parallel_tests.py` | job list, run, counts |
| `make_repo` | `tests/scripts/test_parallel_tests.py` | model for the scratch repo of the new test |
| `run_with_receipt_stub` | `tests/scripts/test_run_sh.py` | receipt test; extend it to pass arguments and record the parts call |

## Implementation Plan

## Phase 1: Parts on GitHub

### Overview

A push of a script change starts six `part` jobs and one `script-tests` job; the run's conclusion is green only when the whole suite ran.

### Changes Required:

#### 1. Runner

**File**: `tests/parallel_tests.py`
**Changes**:
- `SHARDS` becomes review_loop_script 4, review_fix_script 4, git_discipline_gate 3, gate_commands 2, verify_branch_script 2.
- `HEAVY_FIRST` becomes, in this order: test_review_loop_script, test_review_fix_script, test_review_fix_ask_ruler, test_git_discipline_gate, test_gate_commands, test_verify_branch_script, test_review_launch, test_herdr_lane_resume, test_herdr_worktree_prune, test_quality_check_cap, test_refactor_flow. Its order is measured seconds per process (run 46475912647).
- The job order's last key is the file name, so every runner computes the same list.
- `main` is split: one function runs a given job list and returns per-file results with each process's shard index, test count and shard report; one function reports them. With no part the output, the summary file and the count check stay as they are.

#### 2. Parts

**File**: `tests/suite_parts.py` (new)
**Changes**: a module docstring with the two commands.
- `suite_parts.py run I/N REPORT`: runs every Nth job of `build_jobs()` from the Ith, prints the same per-file lines and total line, writes REPORT as one line of compact JSON: the part, N, and one entry per job with file, shard index, shard count, tests run and the shard report's total and chosen. Exit 1 when a test process failed or the part ran no test. I/N that is not `1 <= I <= N` exits 2 with the expected form.
- `suite_parts.py check`: reads on stdin a JSON object whose values are reports as JSON text (the GitHub outputs object). Exit 1, with one line per problem, when there is no report, a report is unreadable, reports name different N, a part of 1..N is absent or repeated, a part ran no test, the union of jobs differs from `build_jobs()` (a job missing, repeated or unknown), or `count_problems` finds a problem in a file's union. Else prints `<tests> tests in <files> files over <N> parts` and exits 0.
- The final stop on any unparsed input names the output and the expected form.

#### 3. Suite script

**File**: `tests/run.sh`
**Changes**: `bash tests/run.sh --part I/N --report FILE` runs the same steps with `suite_parts.py run` in place of `parallel_tests.py`, never asks `changed_scope.py`, and writes no suite receipt. No arguments: as now. Any other arguments: a usage line and exit 2 before any step. Header updated.

#### 4. Workflow

**File**: `.github/workflows/script-tests.yml`
**Changes**:
- Job `part`: `strategy.fail-fast: false`, `matrix.part: [1, 2, 3, 4, 5, 6]`, the present setup steps, then `bash tests/run.sh --part ${{ matrix.part }}/${{ strategy.job-total }} --report <file in RUNNER_TEMP>`, then the report line into `$GITHUB_OUTPUT` under `part-<matrix.part>`; one `outputs` line per part.
- Job `script-tests`: `needs: part`, `if: always()`, fails first when `needs.part.result` is not `success`, then checks out, sets up Python as the parts do, and pipes `toJSON(needs.part.outputs)` (through an env variable) to `python3 tests/suite_parts.py check`.
- Triggers, paths and permissions stay.

#### 5. Docs

**File**: `docs/script-tests-run.md` (new)
**Changes**: a page of at most 40 lines: how the run is split, what the final job proves, how to change the part count (the matrix list and the outputs list), how to refresh `HEAVY_FIRST` and `SHARDS`.

#### 6. Tests

**Files**: `tests/scripts/test_suite_parts.py` (new), `tests/scripts/test_run_sh.py`
**Changes**: only these, each a defect that ships unseen or a wrong record:
- The parts of a scratch repo (one sharded file, named `test_gate_commands.py`, some plain ones) run every test once, and `check` over their reports exits 0 with the single-run total.
- `check` exits 1 when one part's report is absent.
- `check` exits 1 when a process ran fewer tests than it took.
- A part whose tests do not pass exits 1.
- `run.sh --part` records no suite receipt and calls `suite_parts.py run` with the part.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the new tests pass — `python3 tests/parallel_tests.py test_suite_parts.py`
- [ ] **Test-verified**: run.sh tests pass, old and new — `python3 tests/parallel_tests.py test_run_sh.py`
- [ ] **Test-verified**: the runner's tests pass unmodified — `python3 tests/parallel_tests.py test_parallel_tests.py`
- [ ] **Test-verified**: the workflow test passes — `python3 tests/parallel_tests.py test_script_tests_workflow.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh tests/parallel_tests.py tests/suite_parts.py tests/scripts/test_suite_parts.py tests/scripts/test_run_sh.py`
- [ ] **CI-verified**: two GitHub runs in a row are green, the slowest part under five minutes in each, and the final job's total equals the single-run count on the same hash. The single-run count is the number of tests unittest loads from every file at that hash; the same count on 95af50315 is 9360, the total its single run printed.
- [ ] **CI-verified**: a cancelled GitHub run of the branch ends with the `script-tests` job failed, and no verdict reader calls that run green.
- [ ] **Agent-run**: `lib/branch_ci.py`'s and `lib/ci_run.py`'s readers each give one verdict, success, for a green run in parts.

#### Manual Verification:

- [ ] N/A: the GitHub runs show the result.

**Size estimate**: about 170 source lines added and 40 removed; about 130 test lines.

---

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_suite_parts.py test_run_sh.py test_parallel_tests.py test_script_tests_workflow.py`
- [ ] **Lint-verified**: lint passes on the changed scripts — `bash tests/lint.sh tests/parallel_tests.py tests/suite_parts.py tests/scripts/test_suite_parts.py tests/scripts/test_run_sh.py`
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Out of Scope

Any change under `claude/.claude/`; the path triggers; the content of other test files; landing the branch.

## Testing Strategy

The new tests run the two `suite_parts.py` commands by subprocess in a scratch repo. No mocks; `run.sh` runs with the stubs `test_run_sh.py` already holds.
