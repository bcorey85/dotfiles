# fix/review-resume-overturned-ask

Source: queue item `review-resume-cannot-apply-a-caller-ruling-that` (a session-written queue item).

## Summary

A /review run capped with one open finding and two asks that its own session had ruled rejected. The caller resumed
with feedback: fix the open finding, and accept one ask with a reword. `asks-done` refused the new outcome as a retry,
and `--correct` works only on a pending fix run, of which there was none. Neither change was applied.

## Acceptance Criteria

1. A resume whose feedback overturns an ask the session ruled in an earlier round logs the caller's outcome and runs the fix pass for it.
2. A resume that also names an open finding fixes it in the same run.
3. A test walks capped run, session-rejected ask, resume that accepts it, and shows the fix pass runs.
