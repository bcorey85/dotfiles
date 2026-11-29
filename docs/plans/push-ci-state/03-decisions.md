# Decisions — push-ci-state

Decided by the lane session fix/push-ci-state on 2026-11-29 unless a line names another.

- D1 Where: `main` of pull_keep_index prints the lines after a pull that ended well, outside the lock. A run that exits 1 prints none: the chained push does not run. `--put-back` prints none.
- D2 Which branches: the checked-out branch, then the default branch when it differs. The default branch is in the list because a red master was the missed case, and a lane push never names it. It is origin/HEAD, else origin/master, else origin/main, by local refs only.
- D3 Which run: the newest run of each workflow, so a comment-triggered workflow on master cannot hide script-tests. No `--event` filter: some repos run CI on pull requests only. A skipped run is ignored: it ran nothing.
  D19 narrows this: the listing holds the last 20 runs of the branch across workflows.
- D4 A run still going, or cancelled, neutral or stale, gives no verdict: the line names it and the newest run of that workflow that has one.
- D5 A repo with no origin remote, or a local-path or file:// origin, prints nothing and starts no gh. A host is not matched against github.com: a GitHub Enterprise host counts too, and gh decides.
- D6 gh missing prints nothing (the work machine and repos with no Actions stay quiet). gh that exits non-zero, times out or prints another shape prints one plain line for the whole run, and no second gh call starts after it.
- D7 Time: one limit of 6 seconds for all gh calls of a run.
- D8 Output: stdout, one `pull_keep_index: ` line per workflow and branch. An unexpected exception prints one line and leaves the exit code as it is.
- D9 `ci_run.read_run` and the new module share one helper in `ci_run.py` that runs gh and reads its JSON.
- D10 One new lib module: the URL check and the grouping live in `branch_ci.py`. The coder's two extra modules went over the lane's bound and were folded in. Ruled by the lane session, 2026-11-29.
- D11 Size: the diff is over twice the estimate (214 lines in the new module against 130 source lines in all, about 450 test lines against 250). Accepted: every part serves D1 to D9. Ruled by the lane session, 2026-11-29.
- D12 A missing gh is found with `shutil.which` before any gh call, so `ci_run.py` needs no separate result for it. Ruled by the lane session, 2026-11-29.
- D13 A cancelled, neutral or stale newest run with no verdict behind it, and a run still going in the same state, end with `no run among the last 20 of the branch has a verdict` in place of the plan's `none of the last 20 runs finished`: a cancelled run did finish. Ruled by the lane session, 2026-11-29.
- D14 The reader is named `ci_state_lines` (the plan first said `report_lines`): the suite's duplicate-code check refuses a top-level name that `code/stale_prose.py` already defines. Ruled by the lane session, 2026-11-29.
- D15 Review asks: pull-request runs on the default branch stay in the listing (no session hit a fork whose branch is named master; D3). D13 stays as written. Both rulings by the lane session, 2026-11-29.
- D16 The line with a verdict behind it reads `the last run with a verdict, 4 on 123abc456, concluded failure`, in place of `the last finished run 4 on 123abc456 concluded failure`: a newer cancelled run did finish. No criterion changes. Ruled by the lane session, 2026-11-29.
- D17 The line with no verdict anywhere reads `no run of this workflow among the last 20 runs of the branch has a verdict`, in place of the text D13 quotes: another workflow on the branch can have a verdict. No criterion changes. A review coder wrote this line before any ruling; the lane session made the ruling afterwards, 2026-11-29.
- D18 Branch-end refactor: the `sys.stdout.flush()` at the end of `print_ci_state` is deleted (the process exits right after, which flushes), `DefaultBranchError` becomes `BranchReadError`, and two tests move verbatim into RunLinesTest. The finding that `default_branch` repeats `lane_status.default_branch_ref` is rejected in this branch: the files that share it are outside the lane's bounds. Reported to the orchestrating session. Ruled by the lane session, 2026-11-29.
- D19 Branch review: a comment workflow does not hide script-tests while a script-tests run is among the last 20 runs of the branch; the docstrings say so, and no code is added, since no session hit the case. The ask to pass `--repo <remote.origin.url>` to gh is rejected: gh decides (D5), the URL form breaks SSH host aliases, and no clone here has a second remote. In a clone with an `upstream` remote and no `gh repo set-default`, gh reads the upstream repo. No criterion changes. Ruled by the lane session, 2026-11-29.
