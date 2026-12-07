# Shared Fork-Runner Plumbing (`/code`, `/fix`)

Claude Code fork-runner mechanics shared across `/code` and `/fix`. Skill-specific workflow intent stays in each `SKILL.md`.

## Run folder

`git rev-parse --path-format=absolute --git-path code-phase` from the repo root (or starting directory) prints `<run folder>`. Create it with `mkdir -p` before the first write. Write only the skill's run-folder files with the Write tool; a coder makes every other edit.

## Waiting on an Agent

An `Agent` call returns at once with an `agentId`. Run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`; it prints the agent's report. When it says an earlier wait already printed the agent's last report and you sent that agent no `SendMessage` since, read the transcript it names instead of waiting again. Never end the run while an agent you dispatched works.

## Ending the run hands back

Write the final stop text to the skill's stop file (`<run folder>/stop.md` for `/code`, `<run folder>/review-stop.md` for `/fix`) with the Write tool, then make it your final reply. A stop states what stopped and what happens next, ends with the skill's `To go on:` line when the skill's rules call for one, never ends on a question, and never calls `AskUserQuestion`.
