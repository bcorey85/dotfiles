# Acceptance Criteria — suite-hook-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — The suite hook denies a full-suite command when the uncommitted diff is one script under claude/.claude/scripts plus its test file, and its message names the scoped command (parallel_tests.py on that test file, then lint on the changed files). A test drives the hook with that diff and fails before the change.
- **AC2** — The scoped command the message names, run as written, passes the hook without a further deny, including when the repo path holds a space.
- **AC3** — The same deny applies whether the full suite runs in the foreground or background, from the main session or a subagent, and however the suite is started (`tests/run.sh`, `parallel_tests.py`, behind a timeout, after a `cd` into the repo).
- **AC4** — A new, still untracked script and its test file count as the one-script change and are denied; a file under docs/ beside them does not lift the deny.
- **AC5** — A full-suite command still runs when the change is not exactly the pair: a script with no test edit, a test with no script edit, two scripts, another script's test, any other changed file outside docs/, a script under scripts/lib/, a renamed or deleted script or test, or a clean tree.
- **AC6** — A full-suite command still runs when the hook cannot be sure of the repo: no or relative working folder, a folder the shell expands, a wrapper that moves the directory, a git error, an unborn HEAD, or a repo that is not the toolkit checkout. A failing `git status` is reported on stderr naming the hook and the earlier foreground-suite answer still applies.
- **AC7** — A committed tree, such as a branch of several scripts whose last edit is already committed, is not denied; only the uncommitted diff is judged.
- **AC8** — Targeted test runs and commands that only mention the suite in text are not denied, and an inline-interpreter call keeps its existing message.
- **AC9** — The deny message tells a subagent or lane session to report to its caller when the user wants the full suite, and tells only the main session to hand the user a command; there is no opt-out flag or variable.

## Manual only

None.
