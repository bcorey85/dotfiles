---
name: hillclimb
description: Reads one session and queues the Claude toolkit fixes (skills, agents, rules, hooks, gates, scripts, global CLAUDE.md) that would have made it go better. Fixes to the project repo the session worked in are listed in the report, never queued.
disable-model-invocation: true
allowed-tools: [Bash, Read, Glob, Grep, Skill, mcp__ledger__search, mcp__ledger__session]
---

# Hillclimb — fixes to the environment from one session

Every change to a skill, agent or log is the user's call: queue the candidates that clear the bar in `## Queue`, log each one you queued and count the ones you skipped.

Read one session, for waste first and then for what else went wrong, and propose changes to the Claude toolkit that would have made it go better.

The toolkit is `~/dotfiles/claude/.claude/` (skills, agents, rules, hooks, `settings.json`, gates, scripts, the global CLAUDE.md) and `~/agent-evals/`. The queue is for toolkit fixes only. A candidate whose fix lands only in the project repo the session worked in (its code, tests, CI, project CLAUDE.md, project `.claude/skills/`) goes in the report's `Project repo` list. Never run `build_queue.py` for it.

## Input

$ARGUMENTS

- Load the `toolkit-writing` skill first. Its terms (no-op, duplicate, cache, sprawl, weak pointer, sediment, dense rule) judge every steering file you read.
- The main input is a ticket session: one session that took one ticket to done. An orchestrating session works too, under the same bar.
- No argument: the current session.
- A session id, or words that find one: `mcp__ledger__search` for the session, then read it in order with `mcp__ledger__session` (pages of 50 blocks, `from_index` to go on).
- Read every block of the session before you list a candidate.

## Find the moments

Waste of any sort comes first: tokens, calls, time, context, a rework round, a repeat read, a stop, or a stage, rule, agent or step that buys nothing. Look for waste before any other moment, and list each one you find:

- many calls to find one file or fact
- a repeat read of a file or fact the session already had
- a rework round
- a hook block, a retry, a failed approach
- a tool call that cost far more than it returned
- a no-op: a rule line the session read that changed nothing it did
- a stage, lane or agent pass that ran and changed nothing (a review with no fix, a lane whose change was dropped)
- a step in the wrong owner: the main session doing work a subagent, lane or script could own, or a hop that only relays
- a model or context mismatch: Opus where Sonnet would do, a poll or subagent that re-reads context to do nothing
- a stop for the user, or a stop for a ruling the session could make itself
- the user corrected the session, repeated an instruction, or said a message was unclear; a new request is none of these

Then list each other moment that went wrong:

- a mistake a tool could have caught, found late or by the user
- a reviewer pass that missed a judgment-call mistake
- a fact the agent could not reach (a log, a service, a machine)

Each moment carries its block index or turn and a short quote. A cost repeated over many turns is one moment that lists every turn. Drop any candidate you cannot tie to a moment.

## Read the environment

Before you place a fix, read what the toolkit already has:

- Its checks: `settings.json` hooks, `scripts/gates/`, toolkit tests. A check that exists but did not run, or runs and is broken, is the finding.
- The toolkit steering files the session loaded: the global CLAUDE.md, `rules/*.md`, the toolkit skills and agents that ran. Count their lines. In any file over 150 lines, list the lines a check or a reviewer rule could hold, and the no-ops.

## Place each fix

Classify each mistake first. A mechanical one (a fixed pattern, a banned API, a command form, an import shape, a file location) gets a check. Only a judgment call gets prose.

| Moment | Fix |
| --- | --- |
| Slow lookup | A pointer in a toolkit file the agent already reads (global CLAUDE.md, a rule, the toolkit skill that ran) |
| Mechanical mistake (wrong API, path, shape, command form) | A check: gate under `scripts/gates/`, test under `tests/`, lint rule |
| Judgment-call miss | A rule for the reviewer (`rules/*.md`, the reviewer agent), never the implementer or CLAUDE.md |
| A check exists but did not run | Wire it (`settings.json` hook, `tests/run.sh`, CI); never build a second one |
| Expensive tool call | Streamline or replace the tool or script |
| No-op rule line | A cut, or a shorter line, under the cut rule below; test a cut with `~/agent-evals/bin/rule_meter.py` |
| Fact out of reach | Widen access (tee a log to a file, a read-only command) |
| Large steering file | Move its lines into a check or a reviewer rule; keep only navigation pointers |
| Stage or pass that changed nothing | A cut, or a cheaper step, under the cut rule below; bench a cut as a removal round |
| Step in the wrong owner | Move the step between main session, subagent, lane and script in the skill or `orchestration.md` |
| Model or context mismatch | Change the agent's `model`, what its brief carries, or the loop's interval |
| User correction, repeated instruction or unclear message | Name the steering line that failed (`file:line`), or write `no steering line`. A line that exists and was not followed: a check, a reword of that line, or a cut of it under the cut rule below, never a second copy of it |
| Stop for the user or a ruling | Let the session rule in the skill that stopped, or make the step a script |

A cut takes out or merges away a stage, rule, agent or step that did not earn its cost. Name one, in any list, only with a work-log count behind it:

- Count the component's rows under `~/agent-evals/data-ingest/`, and put the file and the count on the cut's line.
- No rows for it, or no `~/agent-evals/data-ingest/`: write `<component>: the work logs cannot answer` under the lists, and name no cut of it. When a cheaper step would do, propose that as a fix: the step still runs each time, on a smaller model, a narrower input or a shorter text.

## Before you report

For each toolkit candidate run `python3 ~/agent-evals/bin/build_queue.py prior "<title, no backticks or $>"`. `~/agent-evals` missing: queue nothing and say so in the log.

## Queue

Decide each toolkit candidate yourself. Never ask the user which to queue.

Judge each moment by normal daily work: one or two sessions, one ticket each. Skip it when any of these holds:

- Only one repo or a fleet of parallel sessions triggers it, however often or costly it was: name that as the skip reason.
- It is a one-time model slip that no toolkit part caused.
- Its `same idea` match is still open.

Queue what is left when one of these holds, and skip the rest:

- The moment wasted something, and its cause is a toolkit part that a normal session loads or runs. One sighting is enough.
- It is a cut with a work-log count behind it.
- The moment lost work, wrote a wrong record or let a defect through unseen.
- The fix is a few lines, the moment stops or misleads a normal run, and it is seen twice or fires on every run.

When the `same idea` match of a candidate you queue is closed and the moment came after that fix, name the match in `--not-dup`.

Price only a candidate you queue, with one call, and paste the line it prints, unchanged, on its line in the report:

- Export file: `python3 ~/.claude/scripts/tools/moment_price.py price <file> <first>-<last>`
- Live session: `python3 ~/.claude/scripts/tools/moment_price.py price --session <id> --since <first block ts> --until <last block ts>`, with the times `mcp__ledger__session` prints.
- The script stops with a reason: paste `unpriced: <reason>` in place of the line.

A component id is kebab-case, such as `script/build-queue`. One command for each candidate you queue:

```bash
python3 ~/agent-evals/bin/build_queue.py new "<title, no backticks or $>" --by <model>/main --kind <chore|method|live-edit> --source <toolkit path the fix touches> --components <ids> --description "<one sentence naming the gain, no backticks or $>" --body - <<'EOF'
## Context
<the moment and what it cost>

## Done when
<the check that fails before and passes after>
EOF
```

On the work machine, write only the toolkit part: no work code, paths, ticket text or tool output.

## Report

Before the log, write the waste check: one line for each waste kind in `## Find the moments`: the kind, then the index and a short quote of each moment you found in it, or `none`. On the line for corrections, each moment also names the steering line that failed, or `no steering line`.

The log:

- `Queued`: each candidate you queued, at most 7. The list holds the waste first, then the rest, and each part is ordered by the `tokens` total of the price line, largest first; a line marked `unpriced` goes last in its part. Each line: title, its row in the table above, the moment (index + quote), its price line, then the queue file written. An environment finding has no moment: its price line is `unpriced: no moment`.
- `Raised`: each open queue item you raised, with its queue file. Leave the list out when you raised none.
- `Skipped`: one line with a count for each reason, `fleet-only` among them, such as `fleet-only 3, one repo 1, one-time slip 2, open match 1`. No line and no price for a skipped candidate.
- `Project repo`: fixes that land only in the project repo. Each line: title, the moment (index + quote), the file it would change. These are never queued.

Findings from reading the environment cite the file and line in place of a moment.
