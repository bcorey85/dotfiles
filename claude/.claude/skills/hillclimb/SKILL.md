---
name: hillclimb
description: Reads a session and its subagents, and queues the Claude toolkit fixes (skills, agents, rules, hooks, gates, scripts, global CLAUDE.md) that would have made it go better. Fixes to the project repo the session worked in are listed in the report, never queued. When it hands back, present its report verbatim to the user; the fork already queued the toolkit candidates.
context: fork
disable-model-invocation: true
allowed-tools: [Bash, Read, Glob, Grep, Skill, Agent]
---

# Hillclimb — fixes to the environment from a session and its subagents

Every change to a skill, agent or log is the user's call: queue the candidates that clear the bar in `## Queue`, log each one you queued and count the ones you skipped.

Read a session and its subagents, for waste first and then for what else went wrong, and propose changes to the Claude toolkit that would have made it go better.

The toolkit is `~/dotfiles/claude/.claude/` (skills, agents, rules, hooks, `settings.json`, gates, scripts, the global CLAUDE.md) and `~/agent-evals/`. The queue is for toolkit fixes only. A candidate whose fix lands only in the project repo the session worked in (its code, tests, CI, project CLAUDE.md, project `.claude/skills/`) goes in the report's `Project repo` list. Never run `gh_queue.py` for it.

## Input

$ARGUMENTS

- Load the `toolkit-writing` skill first. Its terms (no-op, duplicate, cache, sprawl, weak pointer, sediment, dense rule) judge every steering file you read.
- The main input is a ticket session: one session that took one ticket to done. An orchestrating session works too, under the same bar.
- No argument: the current session with its subagents. When it started lanes, also each lane session with its subagents. In Antigravity CLI (`agy`), pass the conversation ID explicitly to `hillclimb_reads.py list <conversation-id>` (it also discovers child `invoke_subagent` conversations).
- Session or conversation ids: those sessions with their subagents.

## Read the run

1. Run `python3 ~/.claude/scripts/tools/hillclimb_reads.py list`, with the session ids when you have them. Pass `--until $(date -u +%Y-%m-%dT%H:%M:%SZ)` when a session you read is still open: the run reads only rows up to that time, so it can finish. It prints the run id, every item that has a page or is gone, a count of the rest, and the groups.
2. Run `python3 ~/agent-evals/bin/tao_scoreboard.py --json` and take every entry of `collapse_candidates`: keys `dotfiles` and `agent_evals`, each a list of `{"path", "fix_commits"}`, or null when that repo could not be read. Write each path in its live form: `~/.claude/<rest>` for a dotfiles `claude/.claude/<rest>` path, `~/agent-evals/<path>` for an agent-evals path.
3. Run `python3 ~/.claude/scripts/tools/hillclimb_waste.py <run>` with one `--collapse-file <live path>` for each candidate. Each line is a moment, saved in the run's moments file as a `mechanical` row; its file, row and target stand for its quote. A `collapse` line is the first call of a transcript that names that file. You decide whether a repeat was needed. A question about a line goes to each reader that holds pages of that transcript. Keep the harness lines apart. When it exits above 0, report its message and go on with the readers.
4. Dispatch one `general-purpose` agent with `model: sonnet` for each group, all in one message (or `invoke_subagent` with `TypeName: self` and `Model: flash` or `inherit` in `agy`). Its prompt is one line: `Read ~/.claude/skills/hillclimb/reader-brief.md and follow it for run <run> group <group>.`
5. When the readers are back, run `hillclimb_reads.py check <run>`. For each group it names unread pages of, dispatch one new reader on that group. When it says an item is new or a page is in group `none`, run `list --run <run>` and dispatch a reader on each new group. For each group it says has no moments list, ask that group's reader to save it with `SendMessage` (`send_message` in `agy`); when the reader is gone, launch a new one on the group. Launch each round's readers in one message. Then run `check` again.
6. Done when `check` exits 0. When it still exits 1 after one round of new readers, the run is incomplete.

Never open a transcript of the run yourself, before or after `check`: no page, and no script, `jq` or `rg` over its file. The one exception is `hillclimb_waste.py`. When a moment needs more than its line gives, ask the reader of its `group` with `SendMessage` (`send_message` in `agy`).

## Find the moments

Read the moments file `check` names. Merge two lines only when they are about one event. Then add each one you see across the whole run with `hillclimb_reads.py moments <run> run`: `page` is null, and the file, row and quote are those of a moment in the file. A moment that is no waste kind is a `defect`.

Waste comes first. Its kinds are the waste lines of `~/.claude/skills/hillclimb/reader-brief.md`.

Then list each other moment that went wrong. Put the defects in the work first: a wrong edit, a bug a reviewer missed, a false finding, a test that proves nothing. Then:

- a mistake a tool could have caught, found late or by the user
- a reviewer pass that missed a judgment-call mistake
- a fact the agent could not reach (a log, a service, a machine)

Each moment carries its transcript file, row and the quote from the moments file. A cost repeated over many turns is one moment that lists every turn. Drop any candidate you cannot tie to a moment.

## Read the environment

Before you place a fix, read what the toolkit already has:

- Its checks: `settings.json` hooks, `scripts/gates/`, toolkit tests. A check that exists but did not run, or runs and is broken, is the finding.
- Run `python3 ~/.claude/scripts/tools/hillclimb_session_waste.py --days 7` to read this machine's recurring per-source context cost beside the session, and put forward its largest toolkit causes; a cut still needs a work-log count.
- Take the toolkit steering files from the list `check` prints. For each file marked over 150 lines, list the lines a check or a reviewer rule could hold, and the no-ops. Save them with `hillclimb_reads.py steering <run>`, one JSON line per file on stdin: `{"file": ..., "check_lines": [...], "no_op_lines": [...]}`, or `{"file": ..., "none": true}`. It exits 1 until each marked file has an answer.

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

For each toolkit candidate run `python3 ~/agent-evals/bin/gh_queue.py prior "<title, no backticks or $>"`. `~/agent-evals` missing: queue nothing and say so in the log.

## Queue

Decide each toolkit candidate yourself. Never ask the user which to queue.

Judge each moment by normal daily work: one or two sessions, one ticket each. Skip it when any of these holds:

- Only one repo or a fleet of parallel sessions triggers it, however often or costly it was: name that as the skip reason.
- It is a one-time model slip that no toolkit part caused.

A candidate clears the bar when one of these holds (skip the rest):

- The moment wasted something, and its cause is a toolkit part that a normal session loads or runs. One sighting is enough.
- It is a cut with a work-log count behind it.
- The moment lost work, wrote a wrong record or let a defect through unseen.
- The fix is a few lines, the moment stops or misleads a normal run, and it is seen twice or fires on every run.

When a candidate's `same idea` match is still open:

- If it clears the bar above, record a new sighting with `python3 ~/agent-evals/bin/gh_queue.py progress <num> "Sighting: <price line or unpriced: reason>"` (on the work machine, pass no work text) and list it under `Raised`.
- If the moment also loses work, writes a wrong record or ships unseen and the open item is not yet a hotfix, mark it with `python3 ~/agent-evals/bin/gh_queue.py hotfix <num> "<reason>"` (the reason must contain `loses work`, `wrong record` or `ships unseen`; state only what the session shows; mark any inferred or unproven part as inferred) and list it under `Raised`.
- Otherwise skip it as `open match`.

When the `same idea` match of a candidate you queue is closed and the moment came after that fix, name the match's issue number in the body.

Price each candidate you queue, each open match you record a sighting on, and only the three costliest skipped waste moments, with one call each, and paste the line it prints unchanged:

- Export file: `python3 ~/.claude/scripts/tools/moment_price.py price <file> <first>-<last>`
- Live session by rows or call ids (preferred): `python3 ~/.claude/scripts/tools/moment_price.py price --session <session id> --rows <row numbers> [--file <transcript file>]` (or `--call <call ids>`).
- Live session when only a window is known: `python3 ~/.claude/scripts/tools/moment_price.py price --session <session id> --since <first row time> --until <last row time>` (its line carries `(whole window)`).
- The script stops with a reason: paste `unpriced: <reason>` in place of the line.

One command for each candidate you queue; a cut passes `--work-evidence` (put the price line and how many times the moment happened in the session in the body):

```bash
python3 ~/agent-evals/bin/gh_queue.py new "<title, no backticks or $>" --origin hillclimb --kind <chore|method|live-edit> --source <repo-relative path the fix touches, such as claude/.claude/scripts/review/x.py> [--work-evidence "<data-ingest file>: <row count>"] --body - <<'EOF'
<one sentence naming the gain>

Session cost: <price line or unpriced: reason>
Session count: <N>

## Context
<the moment and what it cost>

## Done when
<a command or a file read that shows the result; name a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen>
EOF
```

On the work machine, write only the toolkit part: no work code, paths, ticket text or tool output.

## Report

The first line is the first line that `check` printed, unchanged. Under it goes one line when the run was cut off: `cutoff <the time>`, the `--until` you passed or the time `list` printed for the current session. Under it goes the first line that `steering` printed, unchanged, then one line for each marked file: the file, the lines a check or reviewer rule could hold and the no-ops, or `none`. Under that goes one line from `python3 ~/.claude/scripts/tools/moment_price.py run-cost <run>`, unchanged, giving the run's own tokens by model for the readers and the main session. A report with no steering lines, or with N short of M, says it is incomplete and queues nothing. A run whose `check` exited 1 says it is incomplete, names each unread transcript, and queues nothing.

Before the log, write the waste check: the moments file's path, then one line for each waste kind of `~/.claude/skills/hillclimb/reader-brief.md` and each other kind the `kinds` line names but `defect` and `collapse`. Each line: the kind, its count from the `kinds` line of `check`, and up to three moments from the file with file, row and quote, or `none`. For a `mechanical` row, its line stands for the quote. Harness rows get one line with their count. On the line for corrections, each moment also names the steering line that failed, or `no steering line`.

The `Collapse` section, after the waste check and before the log: one line for each file of the `collapse` moments, with its `fix_commits` from the `--json` output of `tao_scoreboard.py` and the open collapse item `gh_queue.py prior "Collapse <file name>"` names, or the issue number of the item you queue:

```bash
python3 ~/agent-evals/bin/gh_queue.py new "Collapse <file name>" --origin hillclimb --kind method --direction convergent --source <repo-relative path> --body "<fix count> fix commits in 90 days; this run touched it at <file, row>."
```

With no `collapse` moment, the section is the line `Collapse: none touched`. For each null list of `collapse_candidates`, the section instead has the line `Collapse: unknown, scoreboard could not read <repo>`. A `collapse` moment stays out of the log.

The log:

- `Queued`: each candidate you queued, at most 7. The list holds the waste first, then the rest, and each part is ordered by the `tokens` total of the price line, largest first; a line marked `unpriced` goes last in its part. In the rest, work defects come before the others. Every kind (waste, work defects, the rest) that has a candidate you queue is in the list. Each line: title, its row in the table above, the moment (file, row and quote), its price line, then the issue number it printed. An environment finding has no moment: its price line is `unpriced: no moment`.
- `Raised`: each open issue you raised or recorded a sighting on, with its issue number. Leave the list out when you raised none.
- `Skipped`: one line with a count for each reason, `fleet-only` among them, such as `fleet-only 3, one repo 1, one-time slip 2, open match 1`. After the counts: one line for each skipped defect in the work (file, row, quote and skip reason); then one line for each of the three costliest skipped waste moments (moment, skip reason, open match issue number if any, and price line; price only these three). Every other skipped moment stays a count.
- `Project repo`: fixes that land only in the project repo. Each line: title, the moment (file, row and quote), the file it would change. These are never queued.

Findings from reading the environment cite the file and line in place of a moment.
