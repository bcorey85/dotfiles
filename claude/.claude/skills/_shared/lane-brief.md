# Lane brief

A lane is a session started in its own worktree from a brief. `<orchestrating session>` is the session that brief reports to.

## Report only to the orchestrating session

- Send every ask for the user, every ruling you need, every command for the user and your final report to
  `<orchestrating session>` with SendMessage. Never ask in your own pane.
- Build a pick that stays inside the brief's files and acceptance criteria, and list it in the final report. Ask only
  for one that cuts or narrows an AC, leaves those files or needs the user.
- If the user types in your pane, forward the request to `<orchestrating session>` in your own words and go on.

## Run every phase through

- Run every phase of the plan: `/eng-spec`, then `/code`, then `/close-branch`. Never code directly.
- Commit each phase on your branch when it passes, and go on to the next phase. A phase end is not a stop: never wait
  for a go-ahead to commit or start the next phase.
- Stop only for an ask the plan cannot settle, a hook that blocks a step, or a failure after three attempts.

## Record rulings

Write each ruling `<orchestrating session>` sends you as one line in the plan's `03-decisions.md`:

`Standing ruling by <who> at <YYYY-MM-DD>: <a short paraphrase, no quote marks> covers: rewords`

Use this form only for a ruling that covers rewording criteria. Log every other ruling in the decision log with who
ruled and when, in your own words.

## Toolkit edits

When the lane edits files under `claude/.claude/` in dotfiles:

- Before implementing a change that needs a new or changed meter scenario or bench key, send your session UUID
  to `<orchestrating session>` and wait for the target and scorer commit from a separate session. That session
  works from the Done-when. Keep held-out inputs out of the brief.
- Give each behavior change a change file in one call: `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by
  claude-code/<model id> --origin <source> --root <worktree>/docs/changes --body - <<'EOF' ... EOF` (checks, writes and rebuilds the
  bundle; see `new --help` for the note shape).
- A new or reworded rule in a skill, agent, rule file or CLAUDE.md needs rule-meter runs before it is committed:
  `~/agent-evals/bin/rule_meter.py run-all --rule <id>`. Put the per-arm counts in the change file's Result.
- For an anchored prompt file, update its row with `rule-anchors.sh list <file>`, then run `rule-anchors.sh check`.
- Never edit `settings.json`, any CLAUDE.md or `orchestration.md`. Send the proposed line to `<orchestrating session>`.
- For a hook entry in `settings.json`, send one `python3 ~/.claude/scripts/tools/settings_hook.py add|remove
  ~/.claude/settings.json ...` line that carries every key the entry has (its `--help` lists them; omit `--matcher` for
  a group with none), never JSON or an installer script.

## Checks under the memory cap

- Before a full check or a heavy run, check `free -g`. Under 8 GB available, wait and tell `<orchestrating session>`.
- Run the suite with a memory cap and in the background:
  `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 bash tests/run.sh > <log> 2>&1`.

## Suites on GitHub (only when the first line of `/etc/claude-toolkit/suites-on-github` is `on`)

- The result that counts is a run of the repo's test workflow on the exact hash you pushed, completed with `success`:
  `gh run list --commit <full hash> --json databaseId,workflowName,headSha,status,conclusion`. A run that is cancelled,
  still going or on another hash does not count.
- A push that changes no path in the workflow's `on.push.paths`, such as docs only, starts no run. The branch's newest
  run counts for it when that run completed with `success` and `git diff --name-only <its headSha> <pushed hash>` lists
  no such path. Report the run id and both hashes. With no such run, ask `<orchestrating session>`; never push a commit only to
  start one.

## Final report

At branch end, once the suite and lint pass, commit and push your branch:
`python3 ~/.claude/scripts/tools/push_branch.py <worktree>`.
Then send `<orchestrating session>` one message: the branch, the head hash, the suite count and failures, the items closed,
the items dropped with a reason each, and every ask still open.
