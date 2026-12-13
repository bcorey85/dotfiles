# Phase 6.5: Fresh-eyes plan review

When findings or repairs expose new costs, apply **Scope warning** in
`5-decisions.md` before the next ruling, re-dispatch or finalization.

19. **Dispatch `plan-reviewer` with paths only**: the saved `spec.md`,
    `00-ticket.md`, and `acceptance-criteria.md` when step 17 wrote one. Never
    the ledger, research, or a conversation summary. First run
    `python3 ~/.claude/scripts/code/spec_surfaces.py parity <task dir>`: each printed line is a GAP.

19b. **Shard above 400 lines.**

    - Run `python3 ~/.claude/scripts/tools/plan_review_shards.py cut <task dir>/spec.md`
      and send one parallel dispatch per path it prints, in place of `spec.md`.
    - One path is the plan itself: one dispatch at the whole file.
    - Two paths are shard A and shard B in a temp folder outside the task
      directory; never write a shard into the task directory.
    - A non-zero exit names a plan defect: fix the plan and run it again.
    - Right after each hand-back, Write it whole to
      `review-round<n>-shard-<x>.md` in the task directory (`a` if unsharded).
    - Before round 2 run `python3 ~/.claude/scripts/tools/plan_review_reports.py check <task dir> 2`;
      stop if it fails. Round 2 reads those files.
    - When `cut` printed two paths, once both hand-backs are written run
      `python3 ~/.claude/scripts/tools/plan_review_shards.py clean <the folder holding them>`.
    - Dedup the two reports by (section, claim) before step 20. A finding only
      one shard raised still counts.

20. **Review rounds: STANDARD max 1, DEEP max 2.** Round 1 is a NEW dispatch,
never a `SendMessage` continuation. A DEEP round 2 is a NEW dispatch carrying
the prior findings plus the repair diff — a verification pass scoped to the
diff and what it touches, not a fresh read.

    - Only blocker and GAP re-dispatch.
    - `VERDICT: CLEAN` (no blocker or GAP — a lone ALT still reads CLEAN) ends the
      loop.
    - After the last round, outstanding blocker/GAP items go to the user as-is.

    **Report the delta after round 1**: findings, and how many the previous
    repair created.

    `BLOCKER` and `GAP` resolve like a `DESIGN GAP`: with the user, appended to `03-decisions.md`, then back to the owning architect for revised section text that you write in (step 16) — never a patch of your own design. `NIT` is yours to fix or drop.

    **`ALT` goes to the user once.** Put it with the reviewer's three parts intact; never pre-filter. Accepted or declined, it becomes a decision block (declined = considered-and-rejected for `## Approaches Considered and Not Taken`).

    A finding the user rules out of scope is resolved — log it, do not re-raise
    it next round.

    Persist the revised plan in `spec.md` before re-checking or handing off.
    Before re-dispatching, re-check every count, `file:line` citation, and
    cross-reference the repair touched — a stale pointer left by a repair returns
    as the next round's finding.

20b. **Log each round.** One run row:
    `~/.claude/skills/review/log-review-finding kind=run lane=eng-spec scope=standalone iter=<round> gate=plan-reviewer n_findings=<n> "result=<PASS|PASS WITH WARNINGS|NEEDS CHANGES>"`

    One finding row per blocker and GAP, never an `ALT`; `actioned` is `fixed` (repaired), `deferred` (open) or `skipped_fp` (ruled out):
    `~/.claude/skills/review/log-review-finding kind=finding lane=eng-spec scope=standalone iter=<round> gate=plan-reviewer disposition=fix class=<correctness|test-gap|security|perf|other> 'file=unlocated' line=0 actioned=<fixed|deferred|skipped_fp> level=<must-fix|should-fix|nit>`

21. **Log the plan.** One row, once, now that the plan is final:

    ```bash
    ~/.claude/scripts/telemetry/log-spec-run \
      slug=<task dir basename> ticket=<ID|none> verdict=finalized \
      phases=<count> criteria=<count> decisions=<count> \
      research_q=<count> gaps=<count> falsified=<count> \
      plan_review_findings=<count> plan_review_rounds=<count> \
      plan_review_alts=<raised> plan_review_alts_taken=<accepted>
    ```

    Count them, do not estimate:

    - `criteria` is every `Success Criteria` bullet across all phases plus every
      id in `acceptance-criteria.md`.
    - `gaps` is the DESIGN GAP items Phase 6 raised and resolved.
    - `falsified` is how many factual claims its sweep found wrong and repaired.
    - `plan_review_findings` is blocker plus GAP across every round of step 20.
    - `plan_review_alts` and `..._taken` are alternatives raised and accepted.

    Log `verdict=abandoned` instead if the plan is dropped after research.

    Non-blocking: if the script fails, say so in one line and continue.

Continue to Phase 7 (`7-handoff.md`).
