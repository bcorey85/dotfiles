# Phase 5: Design resolution — one decision walk, logged as it lands

## Open the ledger first


11. **Open `<task dir>/03-decisions.md` on entry.** Reuse an existing ledger,
    including its IDs, rulings, dependencies and deferrals. Add only missing
    sections and items. If absent, `Write` it from the architect briefs: one
    checklist line per decision or open question, in the order you will raise them.

    ```markdown
    # Design Decisions — <slug>

    > Research: ./02-research.md
    > Status: 0/N resolved

    ## Queue

    - [ ] D1. <decision point, one line> — from <architect>
    - [ ] D2. <decision point> — from <architect>
    - [ ] Q1. <open question> — from <architect>

    ## Resolved

    ## Direction & Constraints

    <!-- NOT-a-decision context: user constraints, ruled-out directions, corrected ticket premises. -->
    ```

    Items are ADD-ONLY: a decision that surfaces mid-conversation gets appended to
    the queue, never handled off-ledger.

## Then resolve

### Scope warning

Before presenting the queue, compare the simplest complete design with the
ticket's goals. If one requirement drives disproportionate work or the total
is unexpectedly large even within scope, add one ⚠ **Scope warning** decision
to `03-decisions.md`. Otherwise stay quiet. Update a pending warning in place;
after a ruling, append a new decision only if new evidence materially changes
the trade-off.

Show the affected areas, rough size where supported, main costs and simpler
full-scope design considered. Recommend a path and contrast a concrete
alternative: what users keep, what they lose and what maintenance it avoids.
Ask the ticket owner whether to proceed or revisit the named requirements.
Keep unresolved outcome questions separate and neutral.

For a late warning return to steps 11–14, including the unattended route.
Keep the original scope and block finalization and handoff until explicitly
ruled. If scope changes, revise affected decisions, plan and acceptance criteria
with their owners. Repeat affected checks and approvals before proceeding.

### Decision walk

12. **Present understanding FIRST**: current state, patterns (confirm they're the RIGHT ones), constraints, counter-primed approaches. Read `<task dir>/prior-work.md` when it exists.
    Whatever settles goes under `## Direction & Constraints` _as it lands_.

13. **Write the answer down before you ask the next question.** The moment a
    decision resolves, `Edit` `03-decisions.md`: append the full four-field block
    under `## Resolved`, tick its queue line, bump `Status:`. The finished block — Phase 6 reads this file.

    Record each decision as one block headed `### N. [Topic]` with:
    - **Choice:** what was picked.
    - **Reasoning:** why it wins here.
    - **Alternatives rejected:** each with the user-visible failure mode it would cause.
    - **Trade-off accepted:** what this choice costs.

    - Never batch decisions into a table.
    - No real alternative = constraint: record it under `## Direction & Constraints`.
    - A ruled word is logged as a word ruling (`_shared/plan-format.md`).
    - A rejection that only narrows scope needs the user's explicit sign-off.
    - A choice that leaves credentials or data alive past the user's removal intent: state it in security terms, and it needs the user's explicit sign-off.

    Compacted, or unsure what is settled → re-read `02-research.md` and
    `03-decisions.md`. **Never reconstruct a resolved decision from memory, and
    never re-ask one that is already ticked.**

14. **Show the whole open queue in one message.**
    - **Never `AskUserQuestion` here, and never walk the queue one item at a time.**
    - **Before the list:** do the reading each recommendation needs, so every line
      rests on research, not a guess. An item whose area `02-research.md` does not
      cover gets researched first, or marked `needs research` with no
      recommendation.
    - **Decision list.** Start with the open count, then show a numbered block
      per unticked item, scope warning first, then queue order.
      Show saved deferrals and dependencies up front: “D3 only applies if D1 keeps history.” Record dependencies on
      their queue lines before presenting them.
      - Keep the recommendation-first format for routine items and headless
        runs. Use labelled lines, never meaning carried by bold alone:

        ```
        **Q7. When a person is marked gone**
        - Rec: after 2 missed runs.
        - Other options: after 1 missed run; never automatically.
        - Why: one bad read would show a current user as gone for a day.
        ```

        Every real option appears, each in a few words. Why is 1–2 sentences: the
        reason, and what the strongest other option would break.
      - Start each block's heading with an emoji for its kind, 🔷 for a decision (D) and ❓ for an open question (Q), put ➡ before `Rec:`, and put a `---` line between blocks. A ⚠ goes after the kind emoji. A drill-down section opens with the same emoji heading.
      - Prefix ⚠ on any line that needs the user's own call: the scope gate below,
        a cut or narrowing of an AC, a credential or data-retention consequence, or
        a recommendation you hold weakly. Say why in the line.
      - For an interactive item that already needs the user's answer about the
        intended outcome, show concrete contrasting outcomes, then ask what
        should happen without recommending yet. Mark questions without a
        recommendation `needs answer from <who>`.
    - **Without a live user (including a lane with `report-to`):** resolve only
      within existing authority. If a decision blocks progress, save the ledger
      and return blocked with its path and the next decision needed. Route the
      blocker via `report-to` when present, per `_shared/lane-brief.md`; do not
      invite or wait for a user reply.
    - Otherwise invite one numbered reply: answer, request discussion, give
      another outcome, say unsure, delegate, defer, or say “accept the rest.”
    - For an outcome answer, reflect the intent and what it changes for
      correction before recommending. Use the reply to skip inapplicable
      follow-ups and clarify open outcome choices that could change the plan.
    - In step 13, distinguish stated intent, accepted advice, inference and
      delegation. Mark a deferral on its unchecked queue line as it lands;
      leave applicable items deferred until the user reopens or resolves them.
      Resolve inapplicable items as `not applicable` with the reason, not as
      approved.
      When pausing, show the saved ledger path and next open item.
    - **Drill down only on explicit requests for discussion, not bare numbers.**
      Batch them in one message, one section each. Explain why the choice is
      live and each option's cost. Recommend last, except for a neutral item:
      withhold advice until the user answers or explicitly delegates. Wait for
      the reply after the drill-downs.
    - **"Accept the rest"** accepts only unnamed, applicable recommendations
      that aren't deferred, never neutral questions. Each ⚠ line still needs its
      own explicit yes; delegation does not waive it. In step 13, attribute
      batch acceptance (user, date, accepted recommendation) in **Reasoning**
      only for recommendations accepted from the list in that batch.
    - **Split the check out of the decision.** A claim shaped like _"we know X because we looked at Y"_ is its own queue item — its own line in the list, never a subordinate clause.
    - **Scope gate (blocking).** A decision that would add a migration, index,
      table, endpoint, or dependency the ticket did not imply: mark it ⚠ with the
      cost. Scope is the ticket-owner's call, so a batch ruling never covers it.
    - No spec, no finalization until every queue line in `03-decisions.md` is ticked — the completeness test is mechanical, not "feels finished".
