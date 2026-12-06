---
type: "Change"
change_type: "fixed"
title: "Review loop preserves standing resume rulings"
description: "Resume rulings recorded as Resume ruling: lines in run-notes.txt reach reviewers as Ask-only and are enforced by ruling-check."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T13:43:34-06:00"}
seq: 6
kind: "fix"
components: ["skill/code", "agent/coder", "agent/code-reviewer"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_loop_ruled.py::ResumeRulingStandingTest.test_a_resume_ruling_in_run_notes_reaches_reviewers_as_ask_only_and_puts_back_a_violating_fix_pass"
queue: "review-loop-fix-passes-undo-a-session-s-resume"
---

## Change

`review_loop_ruling_check.py` extracts `Resume ruling:` lines from `run_notes` as standing rulings (`resume_ruling`) and judges fix passes against them, putting back any pass that undoes what a resume ruling cut. `review_loop_prompts.py` instructs reviewers to file any finding that would re-add or undo a `Resume ruling:` line as an Ask on that ruling, never a Fix. `skills/code/SKILL.md` instructs a resume whose feedback cuts or closes scope to append a `Resume ruling:` line to `<run folder>/run-notes.txt` before the coder and re-review (prompt line unmeasured by rule-meter; script enforcement is deterministic and test-verified).

## Evidence

tests (tests/scripts/test_review_loop_ruled.py::ResumeRulingStandingTest.test_a_resume_ruling_in_run_notes_reaches_reviewers_as_ask_only_and_puts_back_a_violating_fix_pass)

## Result

A resume ruling that cuts or closes scope reaches every reviewer and fix coder of the re-review, and any fix pass that violates it is put back by ruling-check.

## Watch

-

## Back-out

Revert the branch commit in dotfiles.
