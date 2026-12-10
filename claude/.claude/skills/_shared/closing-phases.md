# Mandatory Closing Phase (single source of truth)

Every `/eng-spec` plan ends with ONE closing phase after the last feature phase — **not negotiable, never omitted**. A real `## Phase Status` entry; `/code` invokes the named skill instead of a coder. Numbered continuing from the last feature phase.

## The phase

**Close pass** (risk: high) — `/close-branch`: scripts first, then two report-only reviewers in parallel on the whole branch diff (structure, test intent), ONE `coder` that fixes their blocking findings, then the review loop over the whole branch (review rounds and fix passes, full check, review credit, and plan-verifier verdicts on the ticket's and plan's criteria), then the recap sheet. **Root-cause rule:** a cast/`?? default` papering a fixable wide type or loose structure is a finding; fix the source.

Success Criteria: quality checks green; every reviewer finding fixed, shown wrong, or (an ask that changes a ticket AC) put to the user; the review loop ended done with no blocker, open finding or failing check, credit recorded; every acceptance criterion mapped to a test or explicitly retired; concentration counts stated; recap and smoke-test checklist delivered.

A scope box diffs two recorded commit ids, never a branch name (`main...HEAD` is empty once the branch merges), and fails on an empty diff: `test -n "$(git diff --name-only <base-sha>..<head-sha>)"`. `plan check` fails a box that diffs a branch name.

When the skill reports no open finding, a coder writes one line of evidence under each open Success Criteria item.

A plan written with the older four closing phases (Refactor pass, Test audit, Verify pass, Recap) runs them as written, except its Recap phase runs `/close-branch`, and that run also covers the Verify pass: the Verify pass is ticked with the evidence line `covered by the Recap phase's /close-branch`.

Nothing after this is a phase. `/adr` runs at branch end, after the PR is open (`/close-branch` runs it once the PR is open; the branch is not finished until `adr_flow.py status <plan folder>` prints `adr: done`).

## Phase Status line (copy verbatim, renumbering)

```markdown
- [ ] Phase N: Close pass — /close-branch review, full check and criteria through the review loop, recap (risk: high)
```
