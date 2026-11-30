# Acceptance Criteria — lane-owner-record-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — herdr-worktree writes an `orchestrator` field to the lane file. A takeover command (for example `herdr-lane-resume --reown <lane> <session>`) rewrites the field and messages nothing. A listing prints each lane with its owner and whether that session is live in ListAgents. A test starts a lane owned by A, reowns it to B, and reads B back from the listing.
- **AC2** — A lane entry stores the orchestrator's session id. A lane-status read prints the live name for that id, or "orchestrator gone" when no live session has it. A test renames the session and shows that the printed owner follows the id.
- **AC3** — After a server restart, one command lists each lane whose last turn was cut off mid-run, and prompts it to go on once. A test feeds a cut-off and a finished session and shows only the cut-off one is prompted. What it lets the toolkit delete: nothing.

## Manual only

- **AC4** — After a real herdr server restart with lanes cut off mid-run, running the one command lists those lanes and each cut-off Claude pane receives a single prompt and goes on.
  No automated test can start or restart a real herdr server or a real Claude session, and the plan forbids running the live scripts on this machine.
