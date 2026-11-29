# Session-run gate for land_lane misses the script behind a launcher option such as xargs -n or watch -n

Source: ~/agent-evals/queue/session-run-gate-for-land-lane-misses-the-script.md

## Context
The land-lane helper lane (fix/land-lane-helper, bcd4a6e6a) denies a session run of land_lane.py, but a bare script behind a launcher option that takes a value (`xargs -n 1 land_lane.py`, `watch -n 1 land_lane.py`) is not denied. A session could then merge a lane that only the user lands. The deny lives in lib/land_lane_calls.py on that branch. Lets the toolkit delete: nothing.

## Done when
A test in tests/scripts/test_git_discipline_gate.py denies `xargs -n 1 land_lane.py <path>` and `watch -n 1 land_lane.py <path>` and still allows a command that only names land_lane.py inside a quoted string.

## Comments

none
