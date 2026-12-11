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
   {"findings": [{"file": "<repo-relative path>", "line": 1, "severity": "fix", "title": "<short title>", "detail": "<detail>", "level": "<must-fix|should-fix|nit>", "rule_id": "<core:M3|code:S1|...>", "class": "<bug|smell|...>"}]}
   ```

   Grade each finding by `~/.claude/skills/_shared/severity-core.md`.

   Take them from the args: `/cc` entries (`path`, `line`, `body`, `id` — highest priority, user-authored), a `/review` report, or findings the caller pasted.

   When a finding names no file, resolve its target file before you write the findings file or start the loop: search the repo for the symptom and symbols in the finding, read the candidate it names, and put that repo-relative path in the finding. If the search finds no candidate, end with one line naming the finding and saying no file matched; never guess a path to fill the findings JSON. Then run this in the foreground; it starts `review_driver.py` detached, with its result in `<run folder>/review-result.json` and its log in `<run folder>/review-driver.log`:

   ```bash
   python3 ~/.claude/scripts/code/code_wait.py review <repo> -- --harness claude --full-check --max-rounds 2 --rule-asks --findings <run folder>/fix-findings.json --lane <lane> --scope <scope> [flags]
   ```

   While it prints `Still working`, run the command that line names.

   `<lane>` is the args' lane, else `eng-spec` when `plan=` names an eng-spec `spec.md`, else `code`. `<scope>` is `branch-exit` with `base=`, else `standalone`.

   Flags from the args:
   - `base=<ref>`: `--base <ref>`
   - `plan=<path>`: `--plan <path>`
   - `no-review`: `--max-rounds 1`
   - `+fast`: `--fix-model haiku`
   - `--repo <absolute path>`: that path is `<repo>`

2. **Handle `<run folder>/review-result.json`** when it exits, per `~/.claude/skills/_shared/review-fork-run.md`. On `action: "done"`, first run each of these that applies and put its `notes`, `replies` and `failures` in the stop; a failure never blocks:

   ```bash
   python3 ~/.claude/scripts/review/fix_loop_end.py escape --state <run folder>/review-core-state.json --escape "file=<path>|class=<class>|level=<must-fix|should-fix|nit>[|rule_id=<pack>:<rule>]|gate_missed=<review|drift-gate|test-intent|stage|coder|eng-spec>|guard=<type|convention|gotcha|rule|check|none|n-a>|desc=<one line>" [--escape ...] [--lane <lane>]
   python3 ~/.claude/scripts/review/fix_loop_end.py reply --state <run folder>/review-core-state.json --aikido "<path>:<line>=<comment_id>" [--aikido ...] [--pr <number>]
   ```

   - `--escape`, one per distinct defect: only for findings the caller pasted in the args, when the args say the user reported it, on code a prior `/review` on this branch already passed, and it is a defect, not a new requirement or a change of direction. Before you log it, read `~/.claude/skills/_shared/escape-ratchet.md` and pick `guard`, without pausing. `--lane <lane>` when the args name one. When the user reports the defect after the run, run the same command then; a repeat logs nothing twice.
   - `--aikido`, one per finding that is an Aikido PR comment (`author` is `aikido-pr-checks[bot]`, or the body carries `@AikidoSec` / `app.aikido.dev`, and it has a `comment_id`). With them, `--pr` with the PR number the findings came with. A repeat posts nothing twice.

   State a proposed escape guard in your closing line; on resume, a coder applies it when the user accepts it.

## Arguments

$ARGUMENTS
