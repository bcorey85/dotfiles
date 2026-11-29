# The push path prints the branch's CI state

> Ticket: ./00-ticket.md (queue item nothing-reads-dotfiles-master-ci-after-a-push-so)
> Decisions: ./03-decisions.md

## Summary

`pull_keep_index.py`, which every push line runs right before the push, prints the latest CI conclusion of the pushed
branch and of the default branch. Advice only: the exit code, the pull and the pull's own output stay as they are.

## Phase Status

- [x] Phase 1: Print the CI state after the pull (risk: low)

## Constraints

- Touch only `tools/pull_keep_index.py`, the new `lib/branch_ci.py`, `lib/ci_run.py`, their tests, `tests/scripts/fake_gh.py` when needed, and the owner line in `claude/.claude/scripts/CLAUDE.md`. No settings.json, no other CLAUDE.md, no skill or agent text.
- No new verb, state or flag in `pull_keep_index.py`.
- No full suite, `tests/run.sh`, `full_check.py` or `unittest discover` on this machine: GitHub runs them. Touched test files only, with the prefix `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0` and output to a log file.
- No test calls GitHub. Python 3.10. No new dependency.
- Read only: `gh run list` and local git reads. No credential file, no token, no extra data.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: Print the CI state after the pull

### Changes Required:

#### 1. Shared gh read

**File**: `claude/.claude/scripts/lib/ci_run.py`
**Changes**: move the run-gh-and-parse-JSON part of `read_run` into one helper that takes the repo, the gh arguments and
the timeout and returns (parsed value, "") or (None, why). `read_run` keeps its texts and its shape check. A missing gh
must be told apart from a gh that failed, without matching text.

#### 2. The reader

**File**: `claude/.claude/scripts/lib/branch_ci.py` (new)
**Changes**: `ci_state_lines(repo)` returns the lines to print, per D2 to D7. One `gh run list --branch <branch> --limit 20
--json databaseId,workflowName,status,conclusion,headSha` per branch, with `GH_PROMPT_DISABLED=1` and
`GH_NO_UPDATE_NOTIFIER=1` and an empty stdin, through `script_utils.run_process`, so a timeout kills the process group.
Read the origin URL with `script_utils.configured_value` (the raw config, so insteadOf does not change it) and the
default branch with `script_utils.remote_default_branch` first. Lines, after the `pull_keep_index: ` prefix:

- `CI is red on master: script-tests run 46166654924 on 675b9534d concluded failure.`
- `CI on master: script-tests run 46222295288 on 77e6eb30d concluded success.`
- `CI on master: script-tests run 5 on abc123def is in_progress; the last run with a verdict, 4 on 123abc456, concluded failure, so master is red.`
- `CI on master: script-tests run 5 on abc123def is queued; no run of this workflow among the last 20 runs of the branch has a verdict.`
- `CI state not read: <one-line reason>.`

Every conclusion other than success, skipped, cancelled, neutral and stale is red. A cancelled, neutral or stale newest
run has no verdict and reads like one in progress (`concluded cancelled` in place of `is in_progress`), and the line
names the last run with a verdict, when one is listed. An empty workflow name prints as `unnamed workflow`. No runs on a branch: no line for it.

#### 3. The call

**File**: `claude/.claude/scripts/tools/pull_keep_index.py`
**Changes**: `main` prints the lines after the lock is released when the run was a pull and it did not exit. Flush, so
the lines come after the pull's own output. An exception in the reader prints one `CI state not read` line and never
changes the exit code; say in a comment that it fails open on purpose. The module docstring says what prints and when.

#### 4. Owner line

**File**: `claude/.claude/scripts/CLAUDE.md`
**Changes**: one line: the CI state of a branch by name: `lib/branch_ci.py` `ci_state_lines`; the gh call that reads JSON:
`lib/ci_run.py` and the helper's name.

#### 5. Tests

**Files**: `tests/scripts/test_branch_ci.py` (new), `tests/scripts/test_pull_keep_index.py`, `tests/scripts/test_ci_run.py`
**Changes**: a fake gh on PATH. In `test_pull_keep_index.py` set `remote.origin.url` to a github.com URL with a
`url.<local bare repo>.insteadOf` entry, so git still talks to the local remote.

- A failed run on the pushed branch is named with branch, short hash, run id, workflow and conclusion; exit 0 (fails before).
- A failed run on master is named when another branch is pushed; a success on the pushed branch prints its own line.
- In progress over a failed run; queued with no verdict behind it; cancelled over a failed run; a newest skipped run ignored.
- Two workflows on one branch: each gets a line, a comment workflow does not hide script-tests.
- No runs: no line. gh missing: no line. gh exits non-zero, prints no JSON or another shape: one line, and one gh call only.
- gh past the limit: one line; patch the limit to a short value in the module test.
- A local-path origin: gh is not started. A run that exits 1 and `--put-back`: gh is not started.
- The same stub answers nothing different for the pull: the pull's own stdout lines stay the same and the exit code is 0 for a red, failed and slow gh.
- The gh arguments recorded by the stub are `run list` with the branch and fields only.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: `python3 tests/parallel_tests.py test_branch_ci.py`
- [x] **Test-verified**: `python3 tests/parallel_tests.py test_pull_keep_index.py test_ci_run.py test_land_lane.py`
- [x] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/branch_ci.py claude/.claude/scripts/lib/ci_run.py claude/.claude/scripts/tools/pull_keep_index.py tests/scripts/test_branch_ci.py tests/scripts/test_pull_keep_index.py tests/scripts/test_ci_run.py`

#### Manual Verification:

- [x] N/A: the tests run the real script by subprocess.

**Size estimate**: about 130 source lines and 250 test lines.

## Testing Strategy

The stubbed gh stands in for GitHub. The GitHub script-tests run on the pushed hash is the suite gate.

## Plan Deviations

See D10 to D19 in `03-decisions.md`.

## References

- `claude/.claude/scripts/tools/lane_status.py:284` holds the same default-branch order (another lane owns herdr scripts and lane files: read it, do not edit it).
