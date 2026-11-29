# Reproduction on d3355f7c6 (before any change)

- Item 4. A mise config that names `node = "lts"`, an empty mise data folder, a mise `python3` shim first on PATH and no
  network (`unshare -rn`): 206 tests ran, all four files failed, 56 failures (mise WARN on stderr, `jq: parse error`,
  `session_pane.py agents-in printed an unexpected shape`). The same setup with `MISE_OFFLINE=1`: 206 OK.
  `session_pane.py` runs with `2>&1` in `agents_in` of herdr-lane-resume, so the warning lands in the JSON.
  With the machine's own mise config (no python shim, node pinned and installed) and no network, all 206 pass.
- Item 1. Main checkout on `master` tracking `origin/master`, one commit behind: `herdr-worktree --fork --prompt` exits 0,
  bases the lane on the old local tip and prints nothing about the gap.
- Item 2. `--base master` one commit behind `origin/master`: exit 0, the worktree is made, nothing is printed about the gap.
- Item 3. A clean, pushed, unmerged lane closed with the real prune: the named worktree stays (`1 commits not on ...`)
  and another worktree, merged but not named, is removed with its branch. The case merged into a linked integration
  worktree passes today only for the named tree when that integration branch is checked out in a linked worktree that
  is no open lane (`test_close_removes_a_lane_merged_into_a_linked_integration_worktree_with_its_plan_files`).

None of the four passes on this code.
