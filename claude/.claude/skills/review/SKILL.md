---
name: review
description: Review recent changes with the review loop's reviewers and fixer — the inner-loop reviewer for OUR working diff. Use for "review my changes", "review this diff", "check before I commit". With `findings=` (a findings file, a `/cc` hand-off, an Aikido or human PR comment list, or pasted findings) it fixes those first, then reviews. Others' PRs go to /peer-review; this is not the built-in PR-review skill.
allowed-tools: [Agent, Bash, Read, Write]
---

# Code Review

## Instructions

`<run folder>` is the path `git rev-parse --path-format=absolute --git-path code-phase` prints in the repo; create it with `mkdir -p`. `<repo>` is the repo's absolute root.

1. **Start**, unless `$ARGUMENTS` starts with `resume`. Map `$ARGUMENTS` to the loop's inputs:
   - a `handoff:` block or a brief file in the session scratchpad: Write its text to `<run folder>/review-notes.txt`; it is the loop's notes
   - a file path, with no handoff block: list each under `Review these files closely:` in that same notes file
   - `base=<ref>`: `<base>` is that ref and `<scope>` is `branch-exit`; else `<scope>` is `standalone`
   - With no `base=`, `<base>` is the newest branch commit you reviewed before (none: the merge base with the default branch, `git merge-base HEAD main`, else `master`), uncommitted work included.
   - `plan=<path>`: the plan
   - `+fast`: pass `model: "haiku"` to every reviewer and coder you dispatch
   - `--repo <absolute path>` when the work lives outside your cwd's repo: that path is `<repo>`
   - `findings=`: seed the loop by step 1a
   - with `findings=`, the loop's lane: the args' `lane: <name>`, else `eng-spec` when `plan=` names an eng-spec `spec.md`, else `code`
   - `no-review`: `<round budget>` 1

   With `findings=`, do step 1a first. Then run the review loop in `~/.claude/skills/_shared/review-loop.md` with those inputs. Make no edit in the repo until it ends.

1a. **Seed the findings** (`findings=` only). With no `base=`, `<base>` is the merge base with the default branch (`git merge-base HEAD <ref>`, with `<ref>` the remote's default branch, else the first that exists of `origin/master`, `origin/main`, `master`, `main`), uncommitted work included. Write a fresh `<state>` at `<run folder>/review-loop.md`. `<stamp>` is this run's `date -u +%Y%m%dT%H%M%SZ`, so a second seeded run never overwrites the first run's files. Write the findings to `<run folder>/seeded-findings-<stamp>.json`; they are the loop's seeded findings, fixed in round 1 before any reviewer runs:

   ```json
   {"findings": [{"file": "<repo-relative path>", "line": 1, "severity": "fix", "title": "<short title>", "detail": "<detail>", "level": "<must-fix|should-fix|nit>", "rule_id": "<core:M3|code:S1|...>", "class": "<bug|smell|...>"}]}
   ```

   Grade each finding by `~/.claude/skills/_shared/severity-core.md`. Take them from the `findings=` value: a findings file, `/cc` entries (`path`, `line`, `body`, `id` — highest priority, user-authored), PR comments, a `/review` report, or findings the caller pasted.

   When a finding names no file, resolve its target file before you write the findings file or start the loop: search the repo for the symptom and symbols in the finding, read the candidate it names, and put that repo-relative path in the finding. If the search finds no candidate, end with one line naming the finding and saying no file matched; never guess a path to fill the findings JSON.

2. **Read the loop's result block** when it ends.
   - `action: done`: with `findings=`, run step 2a first. Report `reason`, each `fixed`, `skipped`, `advisory` and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit`. When `credit` is not `recorded`, say that the push check will remind about this tree when it changes code (it never blocks the push) and why, and that merge needs the credit.
   - `action: ask`: put each ask to the user (id, file:line, title, detail) and stop. Never rule an ask yourself. Once the user rules, go on at step 3: `/review resume <ruling>`.

2a. **Log escapes and Aikido replies** (`findings=` only). Write `<run folder>/loop-end-<stamp>.json` from the result block and `<state>`, then run each of these that applies; a failure never blocks:

   ```json
   {"repo": "<repo>", "reason": "<reason>", "blocker": "<blocker text>" | null, "findings": [{"file": "<path>", "line": 1, "title": "<title>", "status": "<fixed|skipped|rejected|open|advisory>", "reason": "<skip or reject reason>"}]}
   ```

   ```bash
   python3 ~/.claude/scripts/review/fix_loop_end.py escape --state <run folder>/loop-end-<stamp>.json --escape "file=<path>|class=<class>|level=<must-fix|should-fix|nit>[|rule_id=<pack>:<rule>]|gate_missed=<review|drift-gate|test-intent|stage|coder|eng-spec>|guard=<type|convention|gotcha|rule|check|none|n-a>|desc=<one line>" [--escape ...] [--lane <lane>]
   python3 ~/.claude/scripts/review/fix_loop_end.py reply --state <run folder>/loop-end-<stamp>.json --aikido "<path>:<line>=<comment_id>" [--aikido ...] [--pr <number>]
   ```

   Report their `notes`, `replies` and `failures` with step 2's report.

   - `--escape`, one per distinct defect: only for findings the caller pasted, when the args say the user reported it, on code a prior `/review` on this branch already passed, and it is a defect, not a new requirement or a change of direction. Before you log it, read `~/.claude/skills/_shared/escape-ratchet.md` and pick `guard`, without pausing. `--lane <lane>` when the args name one. When the user reports the defect after the run, run the same command then; a repeat logs nothing twice.
   - `--aikido`, one per finding that is an Aikido PR comment (`author` is `aikido-pr-checks[bot]`, or the body carries `@AikidoSec` / `app.aikido.dev`, and it has a `comment_id`). With them, `--pr` with the PR number the findings came with. A repeat posts nothing twice.

   State a proposed escape guard in your report; when the user accepts it, a coder applies it.

3. **Resume** (`$ARGUMENTS` starts with `resume`; the rest is the user's ruling): apply each ruling to its ask in `<run folder>/review-loop.md` (accept: it becomes a fix; reject: it stays as is), then go on at the review loop's Step 6 with the rulings made, and go on at step 2.

## Arguments

$ARGUMENTS
