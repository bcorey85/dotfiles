---
name: escape
description: Log a user-reported defect. It counts as an escape only after qualifying review credit on the branch, including defects found while reading a PR or in production. Triggers on "log escape", "the loop missed this", "this got past review", "/escape", and "log these over-engineering findings".
allowed-tools: [Bash, Read, Glob, Grep, Edit]
---

# Log an Escape

An escape is a user-reported defect found after a qualifying review credit on the branch. Without that credit, the writer logs a pre-credit finding instead. `/cc`, `/pr-comments` and `/review findings=` log their own through `log_escape.py`; this is the manual channel for everything else (PR reads, prod bugs, late-noticed smells). `/refactor` and `/close-branch` no longer log escapes.

## Instructions

1. **Extract the findings** from `$ARGUMENTS` and the conversation, one per distinct defect:
   - `file`, `line` — where the defect is.
   - `severity` `fix`; `title` — one line, specific enough to be legible in 3 months; `detail`.
   - `class` — one of the classes `python3 ~/.claude/scripts/lib/review_row_vocab.py check-labels --help` lists (`complexity` = code that need not have existed; `docs` = prose that is false or stale about the code: a comment, docstring, doc, ADR or run-time description, even when the code is right).
   - `level` — `must-fix` | `should-fix` | `nit`, graded by `~/.claude/skills/_shared/severity-core.md`; `rule_id` (`<pack>:<rule>`) required.
   - `user_reported: true`.
   - `stage` — where it was found: `pr-human` for a person's read of a PR, `cc` only for a `/cc` comment. Prod mode stamps its own.
   - `lane` — optional planning lane (`eng-spec`/`code`/`other`); ask when ambiguous.

   If the description is too vague to classify, ask ONE clarifying question. A new requirement or changed mind is NOT an escape.

2. **Write and check** the findings JSON per `~/.claude/skills/review-findings/SKILL.md` step 1 to `<scratch>/escape-findings.json`, then run:

   ```bash
   python3 ~/.claude/scripts/telemetry/log_escape.py --findings <file> --check
   ```

   On an error, fix the file and rerun.

3. **Log it**:

   ```bash
   python3 ~/.claude/scripts/telemetry/log_escape.py --findings <file> [--lane <lane>]
   ```

   Exit 4 means a source or write failed. Report stderr; confirm a write only when the output confirms it.

4. **Confirm** by echoing the logged fields, then stop. Never fixes — route through `/review findings=`.

## Prod mode

`/escape prod`: run `python3 ~/.claude/skills/escape/scripts/prod_escape.py attribute --merge <sha> --test "<cmd>" [--branch <name>] [--key <ticket key>] [--until <sha>]` with the fix's red test as `<cmd>` (reach the test file through `$PROD_ESCAPE_ORIGIN`). The test command sets up its own deps from `$PROD_ESCAPE_ORIGIN` and exits 125 when setup fails. Run it once per `prior work:` line in `<task dir>/prior-work.md` that has a merge sha, with that sha as `--merge` and its key as `--key`; when the line's evidence has `review rows on <branch>`, also pass `--branch <branch>`. A line with `-` as the merge: report it as undetermined (no merge found) and log nothing.

- Verdict `ours`: ask the user once per `ours` verdict (defect, feature, changed mind, or other author). On defect, fill the printed escape findings JSON per step 1, set `user_reported: true`, then run steps 2 and 3 on it.
- Any other verdict: report it and log nothing.

## Arguments

$ARGUMENTS
