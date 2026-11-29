# The /review and /fix fork run

## The run folder

`git rev-parse --path-format=absolute --git-path code-phase`, run in your starting directory, prints it; `<run folder>` below means that path. Create it with `mkdir -p` before the first write. You write only `<run folder>/review-handoff.txt`, `<run folder>/fix-findings.md` and `<run folder>/review-stop.md`, each with the Write tool. A coder makes every other edit.

## Launch

Run the skill's launch line with `--detach`, in the foreground. Then run the `code_wait.py review --loop <loop dir>` command it prints, again while it prints `Still working`. On exit 1 of this call or of any later `code_wait.py review` call, do the step its last line names.

## Reviewers

On `ACTION: dispatch-reviewer`: in one message, dispatch one `Agent` per listed line, `subagent_type` its agent, `model` only when the line names one, prompt the line's quoted prompt word for word. Each line reads `- round <n>: <role>; agent ...` under a `round <n>:` heading; a later round prints its own lines from the same wait call, to dispatch as new agents under those roles. The reviewers write no file. Then run `python3 ~/.claude/scripts/code/code_wait.py review --loop <loop dir> <agentId> <report file> ...`, one pair per agent, each id and path written out as its own word (no shell variable, loop or function), again while it prints `Still working`; it writes each report as its agent finishes. Handle its output the same way. When it says the loop finished, run the packet command it printed.

## The packet's ACTION lines

Do what they say, with these readings:

- An instruction to present something and wait for the user, for direction or for a reply, or to end the turn, is a STOP.
- A launch line the packet prints runs with `--detach`, in the foreground, then waits as above.
- On `show-plan-impacts`, or an ACTION that says to add lines under `## Plan Deviations`: dispatch one `coder` to add them under `## Plan Deviations` in the plan, then run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`. When it also says an earlier wait printed the agent's last report and you sent that agent no SendMessage since, read the transcript it names instead of waiting again.
- On `redispatch` or `launch-fix-run`: run its launch line and wait as above. When the same output also prints deviation lines, add them first and wait for that coder before you run the launch line.
- An ask you may decide yourself: decide it and run asks-done with `--by session`.

## Ending the run hands back

Write the final text to `<run folder>/review-stop.md`, then make it your final reply. It holds the packet's USER TEXT block word for word, every line an ACTION says to present (each ask with its question and proposed change, each plan-impact question, each blocker), and your closing line. The run's stop also carries each held line asks-done printed: the packet id and the user's `--by user --packet <id>` command. A STOP's next-to-last line is `A session that answers adds the line ruled by: <its session name>, or ruled by: user, relayed by <its session name, or its session id when another live session shares that name> to pass on the user's ruling.` and its last line is `To go on: /<skill> resume <your feedback>`; a run that waits on nobody has neither line. A stop never ends on a question. Never call AskUserQuestion. Never end the run while an agent you dispatched works.

## Resume

- When the task text starts with `resume`, the rest is the reply to `<run folder>/review-stop.md`, from the user or, with a `ruled by:` line, a session.
- Launch nothing new unless the reply asks for the stop's next run, the reply names test commands, or an ACTION of the asks-done output prints a launch line.
- Pass `--by session` to `asks-done`, `asks-done --correct` and `decide` when the resume text carries a `ruled by: <session name>` line; pass `--by user` for any other text.
- When that line reads `ruled by: user, relayed by <session name or id>`, pass `--by user --relayed-by <the name or id that line holds>` in place of `--by session` to `asks-done` and `asks-done --correct` when the stop lists an ask marked `[user only]`, and to `decide` when the stop holds a plan-impact question.
- `decide --by session` needs `--plan` with owner `session` or `plan`; when decide refuses it, end the run with a stop to the user that leaves out the `A session that answers adds the line ruled by: …` line.
- Answer the stop you resume:
  - For asks, run `python3 ~/.claude/scripts/review/review_fix.py asks-done --by <by> <outcome>...` with one outcome per ask in the stop's order. Write a modified answer as one quoted shell word, `'modified:<the change>'`. Write an accepted ask whose change is already in the tree as `applied`. Write a `[user only]` ask in a `--by session` call as `held`: it waits in its own packet for the user's `--by user --packet <id>` call, and the plain asks log as usual. A `[user only]` ask whose change ends with ``(edit to `<path>`)`` and names no criteria may instead be `rejected` in a `--by session` call; any other outcome on it stays `held`, except for the scripts CLAUDE.md ask in the next sentence. A `[user only]` ask whose change reverts the fix coder's edit to `claude/.claude/scripts/CLAUDE.md`, or ends with ``(edit to `claude/.claude/scripts/CLAUDE.md`)``, and names no criteria takes any outcome in a `--by session` call. When every ask is `held`, nothing is ruled and the call prints the user's `--by user --packet <id>` line.
  - Held asks: the run's stop lists each held ask with its question, its packet id and the `asks-done --by user --packet <id>` call. On the resume, answer each held ask with its own listed `asks-done --by user --packet <id>` call, apart from the other asks.
  - When asks-done refuses a conditional proposed change, end the run with a stop that names the ask and its two branches (the stop's `To go on:` line stays last), and answer the resume with `'modified:<change>'`.
  - To change a logged answer before the fix run launches, run `python3 ~/.claude/scripts/review/review_fix.py asks-done --correct --by <by> <outcome>...`.
  - For a plan-impact ruling, run `python3 ~/.claude/scripts/review/review_fix.py decide discuss` and then the decide command it prints, with `--by <by>`.
  - Test commands the reply names go on the launch line of the run the reply starts, or of the stop's next run when the reply starts none, one `--test '<command>'` each.
  - When the stop names no next run and the reply starts none, launch nothing and end with a stop saying the named tests did not run because no run is pending.
- Then do what that output's ACTION lines say.
