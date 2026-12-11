---
name: escape
description: Log a defect that escaped the automated loop — caught by human PR reading, in production, or anywhere downstream of the gates. Writes a `review_escape` row through `log-escape`, the ground-truth side of the review flywheel (aggregated by /audit review). Triggers on "log escape", "the loop missed this", "this got past review", "/escape", and "log these over-engineering findings".
allowed-tools: [Bash, Read, Glob, Grep, Edit]
---

# Log an Escape

One escape = one defect found downstream of its gate. `/cc`/`/review findings=`/`/refactor`/`/close-branch` log their own automatically; this is the manual channel for everything else (PR reads, prod bugs, late-noticed smells).

## Instructions

1. **Extract the fields** from `$ARGUMENTS` and the conversation:
   - `stage_found` — where it surfaced; the allowed values and what each means are in the header of `~/.claude/scripts/telemetry/log-escape`.
   - `gate_missed` — which layer should have caught it: `review` (bugs/quality), `drift-gate` (plan drift), `test-intent` (bug-pinning), `stage` (SAFE-tier invariant failed), `coder` (should never have been written), `eng-spec` (**defect was in the plan** — use whenever implementation faithfully matched a wrong spec, never `coder`).
   - `class` — `bug` | `smell` | `duplication` | `complexity` | `plan-drift` | `test-gap` | `docs` | `other` (`complexity` = code that need not have existed, the `/refactor simplify` class; `docs` = prose that is false or stale about the code: a comment, docstring, doc, ADR or run-time description, even when the code is right)
   - `level` — `must-fix` | `should-fix` | `nit`, graded by `~/.claude/skills/_shared/severity-core.md`; `rule_id` (`<pack>:<rule>`) when a rule matched, else omit
   - `desc` — one line, specific enough to be legible in 3 months (the logger refuses a row without it; stored in the local escape-text file at every stage, never in the review_escape row)
   - `file` — representative path (the logger refuses a row without it unless `gate_missed=eng-spec`)
   - `lane` — optional planning lane (`eng-spec`/`code`/`other`); ask when ambiguous.

   If the description is too vague to classify, ask ONE clarifying question. A new requirement or changed mind is NOT an escape.

2. **Ratchet** — before you log the escape, read `~/.claude/skills/_shared/escape-ratchet.md` (including its ADR addendum), run the guard decision and pick the miss reason, and carry both into the log line below.

3. **Log it**:

   ```bash
   ~/.claude/scripts/telemetry/log-escape stage_found=<...> gate_missed=<...> class=<...> level=<...> [rule_id=<...>] lane=<...> guard=<...> miss_reason=<...> desc="<...>" file=<...>
   ```

4. **Confirm** by echoing the logged fields plus guard, then stop. Never fixes — route through `/review findings=`.

## Batch mode: an over-engineering review's finding list

Triggered by `/escape ponytail` (or any complexity-review finding list in this conversation) — converts the list into escape rows.

**Filter first:**

- Log ONLY branch-loop-produced, gate-blessed code. Pre-existing debt is not an escape.
- Skip anything already logged this branch by a structure or complexity finder
  — same file, same shape, one row.
- A list that ends in nothing to cut logs nothing. Say so and stop.

**Map each surviving finding:**

| Finding tag | `class` |
| --- | --- |
| dead code, speculative feature, one-implementation abstraction, config nobody sets | `complexity` |
| hand-rolled standard-library function, dependency doing what the platform ships | `complexity` |
| same logic in fewer lines | `smell` |

Fixed fields: `stage_found=refactor` (same shape as the structure sweep — one comparable series, never a new value) and `gate_missed=review`. `level` graded by `~/.claude/skills/_shared/severity-core.md`. One row per distinct finding, not per file. Ratchet once per `class` group, step-3 command per row.

State the kept-vs-filtered count when you confirm.

## Prod mode

`/escape prod`: run `python3 ~/.claude/skills/escape/scripts/prod_escape.py attribute --merge <sha> --test "<cmd>" [--branch <name>] [--key <ticket key>] [--until <sha>]` with the fix's red test as `<cmd>` (reach the test file through `$PROD_ESCAPE_ORIGIN`). The test command sets up its own deps from `$PROD_ESCAPE_ORIGIN` and exits 125 when setup fails. Run it once per `prior work:` line in `<task dir>/prior-work.md` that has a merge sha, with that sha as `--merge` and its key as `--key`; when the line's evidence has `review rows on <branch>`, also pass `--branch <branch>`. A line with `-` as the merge: report it as undetermined (no merge found) and log nothing.

- Verdict `ours`: ask the user once per `ours` verdict (defect, feature, changed mind, or other author). On defect, run step 3 with the printed `log-escape fields`, filling the rest per steps 1 and 2.
- Any other verdict: report it and log nothing.

## Arguments

$ARGUMENTS
