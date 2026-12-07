# The /fix fork run

Read `~/.claude/skills/_shared/fork-runner.md` for `<run folder>`, `code_wait.py` waits, and stop hand-back mechanics.

## The run folder

`<repo>` is the repo's absolute root. Write only `<run folder>/fix-findings.json` and `<run folder>/review-stop.md`, each with the Write tool. A coder makes every other edit.

## Reading `<run folder>/review-result.json`

Make no edit in the repo until `review_driver.py` exits.

- Non-zero exit: write the last lines of `<run folder>/review-driver.log` to `<run folder>/review-stop.md` and STOP.
- `action: "ask"`: write each ask (`id`, `file:line`, `title`, `detail`) to `<run folder>/review-stop.md` and STOP. Never rule a user-handed ask yourself.
- `action: "done"`: run the `/fix` skill's step 2 `escape` and `reply` commands that apply, then write their notes, replies and failures, `reason`, each `fixed`, `skipped`, `advisory`, and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit` to `<run folder>/review-stop.md`. When `credit` is not `recorded`, say that the push check will refuse this tree and why.

## Ending the run hands back

Per `fork-runner.md`, write `<run folder>/review-stop.md` and make it your final reply. A STOP that waits on the user (an `ask`, a non-zero exit, a `blocker`, a `failed_check`, or `open` findings) ends with `To go on: /fix resume <your feedback>`; a finished run with `credit: "recorded"` has no `To go on:` line. Never end the run while a background command or agent you dispatched works.

## Resume

When the task text starts with `resume`, the rest is the user's reply to `<run folder>/review-stop.md`. Read `<run folder>/review-stop.md` and `<run folder>/review-result.json`.

- For each ask, run `python3 ~/.claude/scripts/review/review_core.py rule --state <run folder>/review-core-state.json --id <id> --decision <accept|reject> --reason '<the user's reason>'`.
- Rerun `review_driver.py` with `--resume` and the same flags, then handle `<run folder>/review-result.json` as above.
