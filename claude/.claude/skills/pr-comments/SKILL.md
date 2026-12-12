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

   Save its output to `<run folder>/pr-comments.json`. Its `inline` entries exclude replies and keep the latest comment per file, line and author. Its `reviews` entries are nonempty review bodies, sorted by submission time. A no-PR exit means tell the user and stop. Never re-fetch or re-dedup by hand.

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

4. **Log Valid (Actionable) defects** before any fix. The writer distinguishes escapes from pre-credit findings. Do not log Already Fixed, Invalid, Low Priority or new requirements.

   Write the Valid defects to `<run folder>/pr-findings.json` in the format from `~/.claude/skills/review-findings/SKILL.md` step 1, each with `user_reported: true`. Use `comment_id` only for an inline comment and `review_id` only for a review body, using the entry's `id`. Locate each defect at a real file and positive line before seeding. `class`: a comment that says a comment, doc or description is false or stale about the code is `docs`, never `smell` or `other`. Then run in the PR's checkout:

   ```bash
   python3 ~/.claude/scripts/review/fix_loop_end.py seed --findings <run folder>/pr-findings.json --pr-comments <run folder>/pr-comments.json
   python3 ~/.claude/scripts/telemetry/log_escape.py --findings <run folder>/pr-findings.json [--lane <eng-spec|code|other>]
   ```

   On seed exit 2, fix the file and rerun. `lane` from planning artifacts; ask when ambiguous. If the user reverses a Valid rating and a live escape (not a pre-credit finding) was written, retract it in the same checkout: `python3 ~/.claude/scripts/telemetry/log_escape.py --retract --file <path> --line <n> --reason "<why reversed>"`. Escape counts skip withdrawn rows.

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
   - For Aikido thread replies, pass the fetch output’s `pr` number. Keep each inline `comment_id` in the seeded JSON.
   - Invoke `/review` with args that start with `findings=`, then the seeded `<run folder>/pr-findings.json` and `<run folder>/pr-comments.json`. Pass `--repo <absolute PR checkout>` and any +fast or +deep modifier. If step 0 reused an earlier triage, pass that triage’s seeded artifacts; if they are unavailable, start at step 1.
6. **If `+fix` is NOT present**, end with:
   > Run `/pr-comments +fix` to auto-fix the valid items, or `/review findings=<the valid items>` manually after reviewing.

## Arguments

$ARGUMENTS
