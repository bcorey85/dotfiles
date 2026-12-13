---
type: "Change"
change_type: "fixed"
title: "Turn-end gate no longer pushes change-verb questions naming GitHub"
description: "permission_question's outward-step grammar now treats a change verb plus pronoun plus noun phrase ending on, in or to GitHub, GitLab or Linear as an outward step, so the Stop gate no longer pushes the session to make that change unaasked."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T11:53:13-06:00"}
seq: 7
kind: "fix"
components: ["script/turn-end-gate"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_permission_question.py::PermissionQuestionOutwardTest.test_change_verb_questions_naming_github_pass"
queue: "77"
---

## Change

`gates/permission_question.py`: the pronoun branch of OUTWARD_STEP (update/change/apply/set/configure +
it/that/this/them/those/these + up to four words + `api`) now also ends at `on|in|to` GitHub, GitLab or
Linear, with the existing host-name and not-a-tracker-product guards, and gains `make` as a verb. The
module docstring's grammar statement is updated to match. No other branch changes: `look it up on
GitHub` stays a local step, because `look` is not a change verb.

## Evidence

agent-evals#77 (2026-12-10 sighting: the gate blocked a closing question before a GitHub ruleset change
via API and told the session to take the step, although the gate's own reason exempts steps that leave
the machine). Reproduced locally against `permission_question.closing_question` with an 18-case probe
(outward ruleset/API and stop/kill shapes, local controls): 4 misses before the fix, all one class —
change verb + pronoun + noun phrase + `on GitHub` — and 0 after. `bash tests/lint.sh` on both changed
files: all checks passed. `python3 tests/parallel_tests.py test_permission_question.py`: 3 tests OK,
including the new `test_change_verb_questions_naming_github_pass` (the four miss shapes pass the gate;
`look it up on GitHub` is still sent back).

## Result

A closing question like "Want me to apply that settings change on GitHub?" is now recognised as naming
an outward step and is left for the user to answer, instead of the Stop hook pushing the session to make
the change unaasked and list it under Decisions taken. The oneagent rig pin for
permission_question.py in agent-evals `oneagent/rig/pins.json` is stale after this change; the rig
re-freezes it with `drive.py pins` at its next run (not re-frozen here: the shared dotfiles tree carries
an unrelated uncommitted loop_credit.py edit).

## Watch

-

## Back-out

Revert the pronoun branch of OUTWARD_STEP to the `api`-only ending (and drop `make` from its verbs),
restore the docstring clause, and remove `test_change_verb_questions_naming_github_pass`.
