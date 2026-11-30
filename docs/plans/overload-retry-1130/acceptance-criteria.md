# Acceptance Criteria — overload-retry-1130

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — When a code fork's completion notice carries an overload or 5xx API error, the session schedules one retry (a timer or Monitor wait) before its turn ends, and reports a blocker only after that retry fails. A test feeds the notice and sees the retry scheduled.
- **AC2** — The retry resumes the same run by messaging the failed fork's id, not by starting a fresh /code run.
- **AC3** — Only /code forks are covered: a failed /review or /fix fork notice does not stop the turn from ending.
- **AC4** — One retry covers the whole spell: once the session has launched the wait for a failed /code notice, a later failure with any id ends the turn without another request, until a /code run finishes or the user types a message. A fresh relaunch that dies after a wait counts as the retry that failed.
- **AC5** — The message that holds the turn back is one or two lines: the whole wait command, the failed run's id, and that a second failure is a blocker to report.
- **AC6** — A 429 or rate-limit failure does not hold the turn back.
- **AC7** — Headless child sessions and subagent stops are never held back by the check.
- **AC8** — When the session transcript cannot be read, the turn ends as it does today, with a one-line stderr note naming the check.
- **AC9** — A very large transcript is checked from its tail only, and the extra time the check adds to each stop is measured and reported at hand-over.
- **AC10** — A turn is not held back when the failure notice text appears only quoted inside a tool result or a user paste.
- **AC11** — A turn is not held back after a success notice, or after a failed test run that is not a /code API failure.
- **AC12** — A turn is not held back when a wait that names the failed run was launched after the failure notice and is still running. A wait launched before the notice is not the retry and does not count.
- **AC13** — The change adds no settings line and no skill line.

## Manual only

(none)
