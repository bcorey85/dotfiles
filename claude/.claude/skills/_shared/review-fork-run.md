# The /fix code-fork run

Read `~/.claude/skills/_shared/fork-runner.md` whole first and follow it.

## The run folder

`<repo>` is the repo's absolute root. Your run-folder files are `fix-findings.json` and `review-stop.md`.

When `<repo>` is not your starting directory's repo, `review-result.json`, `review-driver.log` and `review-core-state.json` are in the folder `git -C <repo> rev-parse --path-format=absolute --git-path code-phase` prints. Use that folder wherever this file or `/fix` names one of the three under `<run folder>`. `fix-findings.json` and `review-stop.md` stay in `<run folder>`.

## Reading `<run folder>/review-result.json`

Make no edit in the repo until `code_wait.py review` names the result.

- `code_wait.py review` exits 1: write the log lines it printed to `<run folder>/review-stop.md` and STOP.
- `action: "ask"`: write each ask (`id`, `file:line`, `title`, `detail`) to `<run folder>/review-stop.md` and STOP. Never rule a user-handed ask yourself.
- `action: "done"`: run the `/fix` skill's step 2 `escape` and `reply` commands that apply, then write their notes, replies and failures, `reason`, each `fixed`, `skipped`, `advisory`, and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit` to `<run folder>/review-stop.md`. When `credit` is not `recorded`, say that the push check will remind about this tree when it changes code (it never blocks the push) and why, and that merge needs the credit.

## Ending the run hands back

Per `fork-runner.md`, write `<run folder>/review-stop.md` and make it your final reply. A STOP that waits on the user (an `ask`, a non-zero exit, a `blocker`, a `failed_check`, or `open` findings) ends with `To go on: /fix resume <your feedback>`; a finished run with `credit: "recorded"` has no `To go on:` line.
## Resume

When the task text starts with `resume`, the rest is the user's reply to `<run folder>/review-stop.md`. Read `<run folder>/review-stop.md` and `<run folder>/review-result.json`.

- For each ask, run `python3 ~/.claude/scripts/review/review_core.py rule --state <run folder>/review-core-state.json --id <id> --ruling <accept|reject> --reason '<the user's reason>'`.
- When `review-result.json` holds `action: "done"`, rewrite `<run folder>/fix-findings.json` from the user's reply in the `/fix` step 1 format, one finding per file or change the reply names; a reply that names none leaves the file as it is. The rerun's `--findings` makes the driver start a new run only when the file holds a finding the saved run lacks.
- Rerun the `code_wait.py review` command with `--resume` and the same flags, then handle `<run folder>/review-result.json` as above.
