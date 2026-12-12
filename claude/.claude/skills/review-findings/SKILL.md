---
name: review-findings
description: The `/review findings=` run on a Sonnet code-fork. Called only by /review when its args start with `findings=`; never call it otherwise.
user-invocable: false
context: fork
agent: code-fork
model: sonnet
allowed-tools: [Agent, Bash, Read, Write]
---

# Review with findings

## Instructions

Read `~/.claude/skills/_shared/fork-runner.md` whole first and follow it. **End the run only at a STOP or at the end of the run.**

`<run folder>` is the fork-runner's run folder. `<repo>` is the repo's absolute root: the args' `--repo <absolute path>`, else your starting directory's repo. `<state>` is `<run folder>/seeded-loop.md`. The stop file is `<run folder>/review-stop.md`. The args start with `findings=`; the rest is the findings, or `resume` and the user's reply.

1. **Start the loop**, unless the text after `findings=` starts with `resume`. With no findings: end the run at once with one line asking for the findings, and start no loop. If `~/.claude/claude-comments.md` may hold inline comments, that line points the user at `/cc` rather than parsing that file here.

   `<stamp>` is this run's `date -u +%Y%m%dT%H%M%SZ`; the findings and loop-end files carry it, so a second run never overwrites them. Write a fresh `<state>` whose first lines hold `<stamp>`, `<base>`, the lane, the PR number the findings came with, each seeded finding's `comment_id`, and whether the args say the user reported the findings; a resume reads them from there. Write the findings to `<run folder>/seeded-findings-<stamp>.json`:

   ```json
   {"findings": [{"file": "<repo-relative path>", "line": 1, "severity": "fix", "title": "<short title>", "detail": "<detail>", "level": "<must-fix|should-fix|nit>", "rule_id": "<core:M3|code:S1|...>", "class": "<bug|smell|...>", "user_reported": true}]}
   ```

   Grade each finding by `~/.claude/skills/_shared/severity-core.md`. Take them from the args: a findings file, `/cc` entries (`path`, `line`, `body`, `id` — highest priority, user-authored), PR comments, a `/review` report, or findings the caller pasted. Set `user_reported: true` on each finding the args say the user reported, and only when it is a defect, not a new requirement or a change of direction; omit it otherwise.

   After writing the file, run `python3 ~/.claude/scripts/review/fix_loop_end.py seed --findings <run folder>/seeded-findings-<stamp>.json`, with `--pr-comments <file>` when the args carry the `fetch-pr-comments` output file. On exit 2, fix the findings file and rerun.

   When a finding names no file, resolve its target file before you write the findings file or start the loop: search the repo for the symptom and symbols in the finding, read the candidate it names, and put that repo-relative path in the finding. If the search finds no candidate, end with one line naming the finding and saying no file matched; never guess a path to fill the findings JSON.

   Then run the review loop in `~/.claude/skills/_shared/review-loop.md` with these inputs, and make no edit in the repo until it ends:
   - `<repo>`; `<state>`; the seeded findings are `<run folder>/seeded-findings-<stamp>.json`.
   - `<base>`: `base=<ref>` from the args, else the merge base with the default branch (`git merge-base HEAD <ref>`, with `<ref>` the remote's default branch, else the first that exists of `origin/master`, `origin/main`, `master`, `main`), uncommitted work included.
   - `<scope>`: `branch-exit` with `base=`, else `standalone`.
   - Lane: the args' `lane: <name>`, else `eng-spec` when `plan=` names an eng-spec `spec.md`, else `code`.
   - `plan=<path>`: the plan.
   - `no-review`: `<round budget>` 1; else 2.
   - `+fast`: coder model `haiku`.

2. **Handle the loop's result block** when it ends.
   - `action: ask`: write each ask (id, `file:line`, title, detail) and each `strays` line that is not `none` to the stop file and STOP. Never rule a user-handed ask yourself.
   - `action: done`: write `<run folder>/loop-end-<stamp>.json` from the result block and `<state>`, then run each of these that applies; a failure never blocks:

     ```json
     {"repo": "<repo>", "reason": "<reason>", "blocker": "<blocker text>" | null, "findings": [{"file": "<path>", "line": 1, "title": "<title>", "status": "<fixed|skipped|rejected|open|advisory>", "reason": "<skip or reject reason>"}]}
     ```

     ```bash
     python3 ~/.claude/scripts/review/fix_loop_end.py escape --state <run folder>/loop-end-<stamp>.json [--lane <lane>]
     python3 ~/.claude/scripts/review/fix_loop_end.py reply --state <run folder>/loop-end-<stamp>.json --aikido "<path>:<line>=<comment_id>" [--aikido ...] [--pr <number>]
     ```

     Then write their `notes`, `replies` and `failures`, `reason`, each `fixed`, `skipped`, `advisory` and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, each `strays` line that is not `none`, and `credit` to the stop file. When `credit` is not `recorded`, say that the push check will remind about this tree when it changes code (it never blocks the push) and why, and that merge needs the review credit.

   - `escape` logs the seeded findings that carry `user_reported`. `--lane <lane>` when the args name one. When the user reports the defect after the run, seed and run the same command then; a repeat logs nothing twice. When it exits 4, the loop continues and the stop file's report names the failure.
   - `--aikido`, one per seeded finding that is an Aikido PR comment (`author` is `aikido-pr-checks[bot]`, or the body carries `@AikidoSec` / `app.aikido.dev`, and it has a `comment_id`). With them, `--pr` with the PR number the findings came with. A repeat posts nothing twice.

   Offer a guard for each logged escape in your closing line as an unlogged follow-up, per `~/.claude/skills/_shared/escape-ratchet.md`.

3. **End the run.** Per `fork-runner.md`, make the stop file your final reply. A STOP that waits on the user (an `ask`, a `blocker`, a `failed_check`, or `open` findings) ends with `To go on: /review findings= resume <your feedback>`; a finished run with `credit: recorded` has no `To go on:` line.

4. **Resume** (the text after `findings=` starts with `resume`; the rest is the user's reply to the stop file). Read the stop file and `<state>`; `<stamp>`, `<base>`, the lane, the PR number, the `comment_id`s and the user-reported flag are the ones `<state>` holds.
   - The loop stopped on `action: ask`: apply each ruling to its ask in `<state>` (accept: it becomes a fix; reject: it stays as is), then go on at the review loop's Step 6 with the rulings made, and go on at step 2.
   - The loop ended `action: done`: write the reply's findings, one per file or change the reply names, as a new run by step 1 with a new `<stamp>`. A reply that names no finding starts no loop: run step 2's `escape` command for a defect it reports, and end with the last stop.

## Arguments

$ARGUMENTS
