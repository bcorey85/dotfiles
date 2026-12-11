---
name: fix
description: Dispatch coder subagents to fix review feedback (from a `/cc` comment handoff or a `/review` handoff), then run the review loop. Pass the findings, or the `/review` handoff block, in the args. To act on inline comments left in `~/.claude/claude-comments.md`, use `/cc` — it reads them and routes here. When it hands back, run `python3 ~/.claude/scripts/code/code_relay.py` in the same directory and do what it prints. When the user replies to a stop, run the stop's `To go on:` line with their reply as its feedback.
context: fork
agent: code-fork
model: sonnet
allowed-tools: [Agent, Bash, Read, Write]
---

# Fix Code Review Feedback

## Instructions

Read `~/.claude/skills/_shared/fork-runner.md` whole first and follow it. **End the run only at a STOP or at the end of the run.**

`<run folder>` is the fork-runner's run folder. Your run-folder files are `fix-findings.json`, `fix-loop.md` (the loop's `<state>`), `fix-loop-end.json` and `review-stop.md`. `<repo>` is the repo's absolute root: the args' `--repo <absolute path>`, else your starting directory's repo.

1. With no findings in args and no `resume`: end the run at once with one line asking for the findings, and start no loop. If `~/.claude/claude-comments.md` may hold inline comments, that line points the user at `/cc` rather than parsing that file here.

   **Start the loop**, unless the task text starts with `resume`. A run that is not a resume starts a fresh `<state>`: write `<run folder>/fix-loop.md` new and remove any `fix-loop-end.json` left from an earlier run. Write the findings to `<run folder>/fix-findings.json`:

   ```json
   {"findings": [{"file": "<repo-relative path>", "line": 1, "severity": "fix", "title": "<short title>", "detail": "<detail>", "level": "<must-fix|should-fix|nit>", "rule_id": "<core:M3|code:S1|...>", "class": "<bug|smell|...>"}]}
   ```

   Grade each finding by `~/.claude/skills/_shared/severity-core.md`.

   Take them from the args: `/cc` entries (`path`, `line`, `body`, `id` — highest priority, user-authored), a `/review` report, or findings the caller pasted.

   When a finding names no file, resolve its target file before you write the findings file or start the loop: search the repo for the symptom and symbols in the finding, read the candidate it names, and put that repo-relative path in the finding. If the search finds no candidate, end with one line naming the finding and saying no file matched; never guess a path to fill the findings JSON.

   Then run the review loop in `~/.claude/skills/_shared/review-loop.md` with these inputs, and make no edit in the repo until it ends:
   - `<repo>`; `<state>` is `<run folder>/fix-loop.md`; the seeded findings are `<run folder>/fix-findings.json`.
   - `<base>`: `base=<ref>` from the args, else the merge base with the default branch (`git merge-base HEAD <ref>`, with `<ref>` the remote's default branch, else the first that exists of `origin/master`, `origin/main`, `master`, `main`), uncommitted work included.
   - `<scope>`: `branch-exit` with `base=`, else `standalone`.
   - Lane: the args' lane, else `eng-spec` when `plan=` names an eng-spec `spec.md`, else `code`.
   - `plan=<path>`: the plan.
   - `no-review`: `<round budget>` 1; else 2.
   - `+fast`: coder model `haiku`.

2. **Handle the loop's result block** when it ends.
   - Either action: write each `strays` line that is not `none` to `<run folder>/review-stop.md`.
   - `action: ask`: write each ask (id, `file:line`, title, detail) to `<run folder>/review-stop.md` and STOP. Never rule a user-handed ask yourself.
   - `action: done`: write `<run folder>/fix-loop-end.json` from the result block and `<state>`, then run each of these that applies; a failure never blocks:

     ```json
     {"repo": "<repo>", "reason": "<reason>", "blocker": "<blocker text>" | null, "findings": [{"file": "<path>", "line": 1, "title": "<title>", "status": "<fixed|skipped|rejected|open|advisory>", "reason": "<skip or reject reason>"}]}
     ```

     ```bash
     python3 ~/.claude/scripts/review/fix_loop_end.py escape --state <run folder>/fix-loop-end.json --escape "file=<path>|class=<class>|level=<must-fix|should-fix|nit>[|rule_id=<pack>:<rule>]|gate_missed=<review|drift-gate|test-intent|stage|coder|eng-spec>|guard=<type|convention|gotcha|rule|check|none|n-a>|desc=<one line>" [--escape ...] [--lane <lane>]
     python3 ~/.claude/scripts/review/fix_loop_end.py reply --state <run folder>/fix-loop-end.json --aikido "<path>:<line>=<comment_id>" [--aikido ...] [--pr <number>]
     ```

     Then write their `notes`, `replies` and `failures`, `reason`, each `fixed`, `skipped`, `advisory` and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit` to `<run folder>/review-stop.md`. When `credit` is not `recorded`, say that the push check will remind about this tree when it changes code (it never blocks the push) and why, and that merge needs the review credit.

   - `--escape`, one per distinct defect: only for findings the caller pasted in the args, when the args say the user reported it, on code a prior `/review` on this branch already passed, and it is a defect, not a new requirement or a change of direction. Before you log it, read `~/.claude/skills/_shared/escape-ratchet.md` and pick `guard`, without pausing. `--lane <lane>` when the args name one. When the user reports the defect after the run, run the same command then; a repeat logs nothing twice.
   - `--aikido`, one per finding that is an Aikido PR comment (`author` is `aikido-pr-checks[bot]`, or the body carries `@AikidoSec` / `app.aikido.dev`, and it has a `comment_id`). With them, `--pr` with the PR number the findings came with. A repeat posts nothing twice.

   State a proposed escape guard in your closing line; on resume, a coder applies it when the user accepts it.

3. **End the run.** Per `fork-runner.md`, make `<run folder>/review-stop.md` your final reply. A STOP that waits on the user (an `ask`, a `blocker`, a `failed_check`, or `open` findings) ends with `To go on: /fix resume <your feedback>`; a finished run with `credit: recorded` has no `To go on:` line.

4. **Resume** (the task text starts with `resume`; the rest is the user's reply to `<run folder>/review-stop.md`). Read `<run folder>/review-stop.md` and `<state>`.
   - The loop stopped on `action: ask`: apply each ruling to its ask in `<state>` (accept: it becomes a fix; reject: it stays as is), then go on at the review loop's Step 6 with the rulings made, and go on at step 2.
   - The loop ended `action: done`: rewrite `<run folder>/fix-findings.json` from the reply in the step 1 format, one finding per file or change the reply names, and run step 1's "Then run the review loop" paragraph with the rewritten `fix-findings.json` and a fresh `<state>`. A reply that names no finding starts no loop: run step 2's `escape` command for a defect it reports, and end with the last stop.

## Arguments

$ARGUMENTS
