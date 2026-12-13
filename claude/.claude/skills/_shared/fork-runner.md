# Shared Fork-Runner Plumbing (`/code`, `/review findings=`)

## Run folder

`git rev-parse --path-format=absolute --git-path code-phase`, run in your starting directory, prints `<run folder>`. Create it with `mkdir -p` before the first write. Write only the skill's run-folder files, each with the Write tool.

## Waiting on an Agent

Dispatch every agent in the foreground (omit `run_in_background`): the Agent call returns when the agent ends, with its report, or says the report came as a message from the agent; use that report. When the call returns only an agent id, wait for its completion notice; with no notice and no report yet, run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`. Never end the run while a background command or agent you dispatched works.

## Ending the run hands back

Write the final stop text to the skill's stop file with the Write tool, then make it your final reply. A stop states what stopped and what happens next, ends with the skill's `To go on:` line when the skill's rules call for one, never ends on a question, and never calls `AskUserQuestion`.
