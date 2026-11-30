# Research Questions

1. How does `scripts/.local/bin/herdr-worktree` resolve its base ref from the `--base` option, the `--fork` option and the current checkout's branch? Trace each step from argument parsing to the point where the worktree is created.
2. How does `herdr-worktree` relate a local branch to its upstream and to origin's default branch, and what git commands does it already run to read branch, upstream or remote state?
3. What messages, warnings and exit codes does `herdr-worktree` print or return for its existing checks, and where is each emitted?
4. How does `scripts/.local/bin/herdr-lane-resume` handle `--close <name>`? Trace the path from the lane file lookup to worktree removal, branch deletion and pane close.
5. What sweep logic runs during a close in `herdr-lane-resume`, and how does it relate to `herdr-worktree-prune` and any shared lane-sweep code? What conditions (clean tree, pushed, merged into which ref) decide whether a worktree or branch is removed, and what does it print about it?
6. Which scripts under `scripts/.local/bin` and `scripts/.local/lib` call `mise`, node or jq, and how does mise output (including stderr) reach the output that jq parses?
7. What test files exist under `tests/scripts/` for `herdr-worktree`, `herdr-lane-resume`, `herdr-worktree-watch`, `herdr-wake-limited` and the lane sweep? How does each build its temporary repos, fake binaries, environment and script-path variable?
8. How do `tests/run.sh`, `tests/parallel_tests.py` and `tests/scripts/toolkit_paths.py` set up the environment passed to test processes, and is any mise-related variable set there today?
9. What existing tests cover `--close` behavior (dirty tree, merged, unmerged, pushed branch), and what fixtures do they use for remotes and upstream tracking?

## Exploration Map

- `scripts/.local/bin/herdr-worktree` — base ref resolution, `--base` and `--fork` handling
- `scripts/.local/bin/herdr-lane-resume` — `--close` flow and sweep
- `scripts/.local/bin/herdr-worktree-prune` — worktree and branch removal criteria
- `scripts/.local/lib/` — shared defaults and sourced helpers for these scripts
- `tests/scripts/` — test files for the herdr scripts and shared path helpers
- `tests/run.sh`, `tests/parallel_tests.py` — test harness environment
- `install/mise`, `zsh/` — how mise is configured and invoked
