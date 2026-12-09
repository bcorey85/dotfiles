---
name: review
description: Review recent changes with review_core's reviewers and fixer — the inner-loop reviewer for OUR working diff. Use for "review my changes", "review this diff", "check before I commit". Others' PRs go to /peer-review; this is not the built-in PR-review skill.
allowed-tools: [Bash, Read, Write]
---

# Code Review

## Instructions

`<run folder>` is the path `git rev-parse --path-format=absolute --git-path code-phase` prints in the repo; create it with `mkdir -p`. `<repo>` is the repo's absolute root.

1. **Start**, unless `$ARGUMENTS` starts with `resume`. Map `$ARGUMENTS` to flags:
   - a `handoff:` block or a brief file in the session scratchpad: Write its text to `<run folder>/review-notes.txt`, then `--notes-file <run folder>/review-notes.txt`
   - a file path, with no handoff block: list each under `Review these files closely:` in that same notes file
   - `base=<ref>`: `--base <ref>`, and `--scope branch-exit` in place of `--scope standalone`
   - With no `base=`, the driver reviews every change since the last reviewed commit on the branch, else the whole branch, uncommitted work included.
   - `plan=<path>`: `--plan <path>`
   - `+fast`: `--review-model haiku --fix-model haiku`
   - `--repo <absolute path>` when the work lives outside your cwd's repo

   Run in the background: Bash `run_in_background: true`, or, when Bash lacks it, `nohup <command> &`, then wait until the pid in `<run folder>/pid` exits:

   ```bash
   python3 ~/.claude/scripts/review/review_driver.py --harness claude --repo <repo> --state <run folder>/review-core-state.json --full-check --max-rounds 2 --rule-asks --lane none --scope standalone [flags] > <run folder>/review-result.json 2> <run folder>/review-driver.log
   ```

   Make no edit in the repo until it exits.

2. **Read `<run folder>/review-result.json`** when it exits. On a non-zero exit, report the last lines of `review-driver.log` and stop.
   - `action: done`: report `reason`, each `fixed`, `skipped`, `advisory` and `rejected` finding in one line, each `open` finding, any `blocker` and `failed_check`, and `credit`. When `credit` is not `recorded`, say that the push check will refuse this tree and why.
   - `action: ask`: put each ask to the user (id, file:line, title, detail) and stop. Never rule an ask yourself. Once the user rules, go on at step 3: `/review resume <ruling>`, or run its `review_core.py rule` commands and rerun with `--resume`.

3. **Resume** (`$ARGUMENTS` starts with `resume`; the rest is the user's ruling): for each ask, run `python3 ~/.claude/scripts/review/review_core.py rule --state <run folder>/review-core-state.json --id <id> --decision <accept|reject> --reason '<the user's reason>'`. Then rerun step 1's command with `--resume` and the same flags, and go on at step 2.

## Arguments

$ARGUMENTS
