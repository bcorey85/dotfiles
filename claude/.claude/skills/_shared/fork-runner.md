# Shared Fork-Runner Plumbing (`/code`, `/fix`)

## Run folder

`git rev-parse --path-format=absolute --git-path code-phase`, run in your starting directory (the cwd `code_relay.py` runs in), prints `<run folder>`. Create it with `mkdir -p` before the first write. Write only the skill's run-folder files, each with the Write tool.

## Waiting on an Agent

An `Agent` call returns at once with an `agentId`. For the `/code` phase coder whose id goes to `code_phase.py after-coder`, that call is the wait: run no `code_wait.py agent` for it. For every other agent, run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`; it prints the agent's report. When it says an earlier wait already printed the agent's last report and you sent that agent no `SendMessage` since, read the transcript it names instead of waiting again. Never end the run while a background command or agent you dispatched works.

## Ending the run hands back

Write the final stop text to the skill's stop file with the Write tool, then make it your final reply. A stop states what stopped and what happens next, ends with the skill's `To go on:` line when the skill's rules call for one, never ends on a question, and never calls `AskUserQuestion`.
