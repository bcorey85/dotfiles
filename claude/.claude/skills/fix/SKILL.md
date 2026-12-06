---
name: fix
description: Dispatch coder subagents to fix review feedback (from a `/cc` comment handoff or a `/review` handoff), then auto-run `/review`. Pass the findings, or the `/review` handoff block, in the args. To act on inline comments left in `~/.claude/claude-comments.md`, use `/cc` — it reads them and routes here. When it hands back, run `python3 ~/.claude/scripts/code/code_relay.py` in the same directory and do what it prints. When the user replies to a stop, run the stop's `To go on:` line with their reply as its feedback.
context: fork
agent: code-fork
model: sonnet
allowed-tools: [Agent, Bash, Read, Write]
---

# Fix Code Review Feedback

## Instructions

Read `~/.claude/skills/_shared/review-fork-run.md` whole first and follow it. **End the run only at a STOP or at the end of the run.**

1. With no findings in args and no `resume`: end the run at once with one line asking for the findings, and start no loop. If `~/.claude/claude-comments.md` may hold inline comments, that line points the user at `/cc` rather than parsing that file here.

   **Start the loop**, unless the task text starts with `resume`. Write the findings to `<run folder>/fix-findings.json` in `review_core` JSON format:

   ```json
   {"findings": [{"file": "<repo-relative path>", "line": 1, "severity": "fix", "title": "<short title>", "detail": "<detail>"}]}
   ```

   Take them from the args: `/cc` entries (`path`, `line`, `body`, `id` — highest priority, user-authored), a `/review` report, or findings the caller pasted. Then run with Bash `run_in_background: true`:

   ```bash
   python3 ~/.claude/scripts/review/review_driver.py --harness claude --repo <repo> --state <run folder>/review-core-state.json --check 'python3 ~/.claude/scripts/review/full_check.py <repo> --log <run folder>/review-full-check.log' --max-rounds 2 --rule-asks --findings <run folder>/fix-findings.json [flags] > <run folder>/review-result.json 2> <run folder>/review-driver.log
   ```

   Flags from the args:
   - `base=<ref>`: `--base <ref>`
   - `plan=<path>`: `--plan <path>`
   - `no-review`: `--max-rounds 1`
   - `+fast`: `--fix-model haiku`
   - `--repo <absolute path>` when the work lives outside your cwd's repo

2. **Handle `<run folder>/review-result.json`** when it exits, per `~/.claude/skills/_shared/review-fork-run.md`.

## Arguments

$ARGUMENTS
