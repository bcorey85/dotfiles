## Phase-Complete Block

**B — Stop for sign-off** (any phase but the last):

```
Phase <N> complete. Risk: <the phase's risk tag; high when untagged>. Stopped for your review.

Behavior delta (observable change + its proof, max 3 — no internals, no paths):
- <before → after, user-visible>. See it: <test name / command / UI flow>.

Material surprises or limits:
- <trigger → who is affected and what happens; evidence and where to look or how to work around it, if known>

Check yourself (answer each in your head; open the file only for one you cannot):
- <question about this phase's code>? `<path>:<line>`

Models: <each writing agent (phase coder, review loop fix coder, asks coder) — the model it ran on, or its own default>

<HELPER TRIAL: combined line for the phase, if any>

Plan impacts adopted (no AC changed):
- <deviation line>

AC changes ruled by the session (owner <session|plan>):
- <deviation line>

Plan impacts awaiting sign-off (AC changes, not applied):
- <assumed → found → what changes>

Asks ruled:
- <question> — <accepted | rejected>: <reason>

Coder asks settled:
- <question> — <answer> (<source>)

Asks for you:
- <question>

Read first (/stage queue, blast-radius order):
  ESCALATE:
  - <path> — <classifier reason>
  READ / SKIM:
  - <path>
Staged mechanically (<n>) — invariant-verified, skip.

Agent-verified (evidence in the plan):
- <item — one-line evidence summary>

Human-only verification remaining:
- <item>

Next:
  1. Read the queue (the agent notes in the hunk review pane); spot-check the evidence lines; run the human-only items.
  2. Stage what you've read, then commit it. `Commit subject: <subject>`.
  3. Run /clear and /code to start Phase <N+1> fresh, or `/code resume <plan path>` to go on in this context.

Revisions to Phase <N>: `/code resume <plan path> <your feedback>`.
```

Omit each plan-impact and asks list when it is empty.

**C — Last phase**: use block B with only its "Next" block replaced by:

```
All phases complete. Next: read the queue, stage what you've read, then commit it. `Commit subject: <subject>`. Then read the Close pass recap's residue, run its smoke-test checklist, then you open the PR.
```

Verification items come from the just-finished phase's `#### Manual Verification:` section, split by the `agent-verified` / `human-only` tags. When that section is empty, omit both lists and replace step 1 with "Read the /stage queue."

Skill-invoke `/stage` to build the "Read first" queue and render it verbatim, in its order. The behavior delta comes from the coder's handoff (absent one, derive it from the diff and mark `derived from diff`).

Use phase evidence already in hand for material surprises and limits in ordinary use, even if intended. Distinguish intended limits from defects and verification gaps from established behavior. Keep this list outside the behavior delta cap; omit it when empty.

Write two or three check-yourself questions from the coder's `WHY:` notes and the phase's diff. Each asks what calls a new function, what happens when a new branch fails, or what state a new write changes, and ends with the `path:line` that answers it. Never answer a question in the block.
