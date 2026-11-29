# A close pass that stops on an ask is logged done once the ask is ruled, with close-branch never rerun

Source: ~/agent-evals/queue/a-close-pass-that-stops-on-an-ask-is-logged-done.md

## A close pass that stops on an ask is logged done once the ask is ruled, with close-branch never rerun
## Context
2026-11-29, lane fix/piped-check-commit. Its close pass stopped on an ask. The orchestrating session ruled it. The resume logged a fresh code-reviewer PASS and ticked Phase 2 in Phase Status. /close-branch was never rerun: no report, no filled smoke checklist, no rerun of the fix-diff gate after its fix coder. The close pass printed two flags, concentration TRIGGERED and docs OVERSIZED, and the recap left both out. The plan's Phase 2 criteria boxes stayed unticked. verify-log still took 14 rows with "Phase 2: close pass = done" and printed no gap. A second plan-verifier, run at the v3 merge, marked 3 rows missing and 2 partial, and the push stopped.

Deletes: nothing.

## Done when
- A test: after a close pass stopped on an ask, the resume that records the ruling ends with a close-branch rerun or leaves the phase unticked; and a "done" row for a close pass whose plan criteria boxes are unticked is refused or logged as partial. A finished close pass still logs done with no extra step.

## Comments

none
