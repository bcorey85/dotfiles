---
name: review
description: Review recent changes with the review loop's reviewers and fixer — the inner-loop reviewer for OUR working diff. Use for "review my changes", "review this diff", "check before I commit". Args that start with `findings=` (a findings file, a `/cc` hand-off, an Aikido or human PR comment list, or pasted findings) fix those first, then review. Others' PRs go to /peer-review; this is not the built-in PR-review skill.
allowed-tools: [Agent, Bash, Read, Write, Skill]
---

# Code Review

## Instructions

`<run folder>` is the path `git rev-parse --path-format=absolute --git-path code-phase` prints in the repo; create it with `mkdir -p`. `<repo>` is the repo's absolute root.

0. **Findings hand-off.** When `$ARGUMENTS` starts with `findings=`, or holds `findings=` after modifiers such as `+fast`, call the Skill tool with skill `review-findings` and `$ARGUMENTS` as its args, with `findings=` moved to the front, and do nothing else in this skill. When it hands back, run `python3 ~/.claude/scripts/code/code_relay.py` in the same directory and do what it prints. When the user replies to its stop, run the stop's `To go on:` line with their reply as its feedback.

1. **Start**, unless `$ARGUMENTS` starts with `resume`. Map `$ARGUMENTS` to the loop's inputs:
   - From `/refactor`, pass `HELPER TRIAL:` lines before `handoff:` to the loop as caller observations, not notes.
   - a `handoff:` block or a brief file in the session scratchpad: Write its text to `<run folder>/review-notes.txt`; it is the loop's notes
   - a file path, with no handoff block: list each under `Review these files closely:` in that same notes file
   - `phase=<N>` re-reviews a committed `/code` phase. Require `plan=<path>` and no `base=`; otherwise stop.
     From `<repo>` run `python3 ~/.claude/scripts/code/plan_edit.py review-base '<path>' '<N>'`. Stop on error.
     Use the JSON `base`, `scope`, `plan` and `phase` as `<base>`, `<scope>`, `<plan>` and `<N>`. Keep them in `<run folder>/review-loop.md` for resume.
   - `base=<ref>`: `<base>` is that ref and `<scope>` is `branch-exit`.
   - Otherwise use `standalone` scope. `<base>` is the newest branch commit you reviewed before (none: the merge base with the default branch, `git merge-base HEAD <ref>`, with `<ref>` the remote's default branch, else the first that exists of `origin/master`, `origin/main`, `master`, `main`), uncommitted work included.
   - `plan=<path>` without `phase=`: the plan
   - `+fast`: pass `model: "haiku"` to every reviewer and coder you dispatch
   - `--repo <absolute path>` when the work lives outside your cwd's repo: that path is `<repo>`

   Run the review loop in `~/.claude/skills/_shared/review-loop.md` with those inputs. Make no edit in the repo until it ends.

2. **Read the loop's result block** when it ends.
   - `action: done`: report `reason`, each `fixed`, `skipped`, `advisory` and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit`. When `credit` is not `recorded`, say that the push check will remind about this tree when it changes code (it never blocks the push) and why, and that merge needs the credit.
   - Either action: report each `strays` line that is not `none`. Relay the combined `HELPER TRIAL:` line if present.
   - `action: ask`: put each ask to the user (id, file:line, title, detail) and stop. Never rule an ask yourself. Once the user rules, go on at step 3: `/review resume <ruling>`.

3. **Resume** (`$ARGUMENTS` starts with `resume`; the rest is the user's ruling): apply each ruling to its ask in `<run folder>/review-loop.md` (accept: it becomes a fix; reject: it stays as is), then go on at the review loop's Step 6 with the rulings made, and go on at step 2.

## Arguments

$ARGUMENTS
