# Shared Fork-Runner Plumbing (`/code`, `/review`, `/fix`)

Claude Code fork-runner mechanics shared across `/code`, `/review`, and `/fix`. Skill-specific workflow intent stays in each `SKILL.md`.

## Run folder

`git rev-parse --path-format=absolute --git-path code-phase` from the repo root (or starting directory) prints `<run folder>`. Create it with `mkdir -p` before the first write. Write only the skill's run-folder files with the Write tool; a coder makes every other edit.

## Waiting on an Agent

An `Agent` call returns at once with an `agentId`. Run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`; it prints the agent's report. When it says an earlier wait already printed the agent's last report and you sent that agent no `SendMessage` since, read the transcript it names instead of waiting again. Never end the run while an agent you dispatched works.

## Review loop wait and reviewer dispatch

Launch the review loop with `--detach` in the foreground, then run `python3 ~/.claude/scripts/code/code_wait.py review` (with `--loop <loop dir>` when the launch command prints it), again while it prints `Still working`. On exit 1 of this or any later `code_wait.py review` call, do the step its last line names.

On `ACTION: dispatch-reviewer`: in one message, dispatch one `Agent` per `- round <n>: <role>; agent ...` line (`subagent_type` its agent, `model` only when the line names one, prompt the line's quoted prompt word for word). Reviewers write no file. Then run `python3 ~/.claude/scripts/code/code_wait.py review [--loop <loop dir>] <agentId> <report file> ...`, one pair per agent written out as its own word (no shell variable, loop, or function), again while it prints `Still working`; it writes each report as its agent finishes. A later round prints its own `round <n>:` lines from the same wait call: dispatch them as new agents under those roles. Dispatch no other agent for the review.

## Ending the run hands back

Write the final stop text to the skill's stop file (`<run folder>/stop.md` for `/code`, `<run folder>/review-stop.md` for `/review` and `/fix`) with the Write tool, then make it your final reply. A stop states what stopped and what happens next, ends with the skill's `To go on:` line, never ends on a question, and never calls `AskUserQuestion`.
