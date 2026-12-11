---
name: pr-comments
description: Fetch all review comments on the current branch's PR (humans + bots), triage them, and optionally dispatch fixes. Use for "check the PR comments", "what did reviewers say", "address the review feedback on the PR".
allowed-tools: [Bash, Read, Glob, Grep, Skill]
---

# PR Comments

Pull every review comment on the branch PR (inline plus top-level, any author), triage, present actionable findings.

## Modifiers

- `+fix` means auto-dispatch `/review findings=` with the valid findings after triage.
- `+fast` and `+deep` pass through to `/review`, with `+fix` only.

## Instructions

0. **Prior triage table with Valid findings already in conversation means skip to step 5 and reuse them.**

1. **Fetch + dedup via the bundled script**:

   ```bash
   bash "${CLAUDE_SKILL_DIR}/fetch-pr-comments"
   ```

   Outputs pr, url, inline, reviews JSON, deduped to latest per file-line-author with non-empty bodies. A no-PR exit means tell the user and stop. Never re-fetch or re-dedup by hand.

2. **Triage each comment** by reading the file at the referenced path and line:
   - **Already fixed** (code moved past it)
   - **Valid** (still present)
   - **Invalid** (commenter misunderstood)
   - **Low priority** (valid but not worth it now)

3. **Present findings** as tables (Author column weights bot vs human):

   ```
   ## PR Comments Triage — PR #{number}

   ### Already Fixed
   | Author | File | Line | Finding |
   | ...    | ...  | ...  | ...   |

   ### Valid (Actionable)
   | # | Author | File | Line | Finding | Recommended Fix |
   | . | ...    | ...  | ...  | ...   | ...             |

   ### Invalid / Wrong
   | Author | File | Line | Finding | Why Invalid |
   | ...    | ...  | ...  | ...   | ...         |

   ### Low Priority
   | Author | File | Line | Finding | Reason |
   | ...    | ...  | ...  | ...   | ...    |
   ```

4. **Log escapes** — one line per **Valid (Actionable)** finding, before any fix. Nothing else logs: Already Fixed never escaped, Invalid is not a defect, Low Priority is calibrated suppression, new-requirement comments are not escapes.

   Before you log each escape, read `~/.claude/skills/_shared/escape-ratchet.md` and pick the rung, including the ADR addendum, batched by class; then per finding:

   ```bash
   ~/.claude/scripts/telemetry/log-escape stage_found=<pr-human|pr-bot> gate_missed=<review|test-intent|eng-spec> class=<bug|smell|duplication|complexity|plan-drift|test-gap|docs|other> level=<must-fix|should-fix|nit> [rule_id=<pack>:<rule>] lane=<eng-spec|code|other> guard=<...> miss_reason=<...> desc="<comment gist>" file=<repo-relative path> line=<comment line; omit when the comment names none> commit=<comment commit_id>
   ```

   If the user reverses a Valid rating after it was logged, retract that row in the same session: `~/.claude/scripts/telemetry/log-escape --retract desc="<same gist>" file=<path> reason="<why reversed>"`. Escape counts skip withdrawn rows.

`class`: a comment that says a comment, doc or description is false or stale about the code is `docs`, never `smell` or `other`. `stage_found`: human commenter means pr-human, automated reviewer means pr-bot. `gate_missed`: faithful-to-wrong-plan means eng-spec, test-pinning-behavior means test-intent, else review. `lane` from planning artifacts; ask when ambiguous. `miss_reason` per the ratchet file. Surface proposed guard with the table; apply on approval.

   **Reply to every Aikido comment, always, with or without `+fix`.** An Aikido comment has author `aikido-pr-checks[bot]` (or its body carries `@AikidoSec` / `app.aikido.dev`). Every one gets exactly one reply, by its `id` from the fetch output. Post the triage replies right after this step:

   - **Already Fixed** → `Fixed.` plus a one-line note naming what changed.
   - **Invalid** → `@AikidoSec ignore: <the Why Invalid reason>`.
   - **Low Priority** → `@AikidoSec ignore: low priority — <the Reason>`.
   - **Valid** → no triage reply. `/review findings=` replies after the fix (`+fix`, or a later `/review findings=` given the `comment_id`). When `+fix` is absent, pass the `comment_id`s in the step-6 line so a later `/review findings=` carries them.

   A hook blocks every mutating `gh api` call from a session, so never run the replies yourself. Under `### Aikido replies`, list each reply and hand the user one `!` line that posts them all, with the literal `<owner>/<name>` from `gh repo view --json nameWithOwner --jq '.nameWithOwner'` run in the PR's checkout:

   ```bash
   ! gh api --method POST "repos/<owner>/<name>/pulls/<pr>/comments/<id>/replies" -f body='<reply>' && gh api --method POST "repos/<owner>/<name>/pulls/<pr>/comments/<id2>/replies" -f body='<reply2>'
   ```

   Best-effort: an unposted reply never blocks the triage or the fix.

5. **If `+fix` modifier is present** and there are valid actionable items:
   - Format valid findings as review feedback (paths, lines, findings, author). Aikido findings also pass each comment's `id` from the fetch output as `comment_id` for thread replies in `/review`, and the fetch output's `pr` number once.
   - Invoke `/review` with args that start with `findings=`, then those findings, passing through +fast or +deep; nothing valid means say so.
6. **If `+fix` is NOT present**, end with:
   > Run `/pr-comments +fix` to auto-fix the valid items, or `/review findings=<the valid items>` manually after reviewing.

## Arguments

$ARGUMENTS
