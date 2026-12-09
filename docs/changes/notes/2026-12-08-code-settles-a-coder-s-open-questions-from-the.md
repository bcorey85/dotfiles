---
type: "Change"
change_type: "fixed"
title: "Code settles a coder's open questions from the code, glossary and plan before any reaches the user"
description: "After each coder report, /code's after-coder step has a read-only ruler answer every open question that the code, the repo's glossary or the plan documents settle, saves each ruling with its answer and source, sends the coder back when an answer needs an edit, and passes only the rest to the user."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T20:42:03-06:00"}
seq: 9
kind: "fix"
components: ["skill/code", "script/code-step"]
evidence: ["transcript", "A/B runs"]
watches: []
test: "tests/scripts/test_code_phase.py::CodePhaseTest::test_a_settled_question_that_needs_an_edit_sends_the_coder_back_before_the_review"
---

## Change

`code_phase.py after-coder` gains a stage between the coder wait and the coder gate. It reads the coder report's
`OPEN QUESTIONS` line (`coder_report.open_questions`) and gives each question no earlier report of that coder asked to
one headless read-only ruler call inside `code_phase.py` (`rule_questions`, Read/Glob/Grep tools, the coder role's model); no new script. The ruler
gets every tracked `glossary.md`, the plan and, when the plan has a folder of its own, the criteria, ticket (found by `plan_format.ticket_beside`) and decision log in it
(`review_loop_plan.domain_sources`), and the prompt `review_loop_plan.coder_questions_prompt`. Each question comes back
`settled` (answer, file:line source, needs_edit) or `user` (a tradeoff, a contract or criterion change, a step only the
user can take, or nothing answers it). The call has its own 10-minute timeout, apart from the step's wait deadline. A failed or timed-out
call saves nothing and the next `after-coder` call retries it; after the second failure every question goes to the user,
and each question for the user prints with its reason. Rulings are appended to
`<run folder>/coder-questions.json`. The step prints `CODER QUESTIONS SETTLED` and `CODER QUESTIONS FOR THE USER`;
a settled answer that needs an edit prints a `NEXT:` that sends the coder back before the gate and review. The /code
skill (`claude/.claude/skills/code/SKILL.md`) lists settled questions under the phase-end block's `Coder questions settled` (`claude/.claude/skills/code/phase-end-block.md`) and only the rest under
`Questions for you`. Deletes nothing.

## Evidence

Transcript: a code-fork relayed a coder's `OPEN QUESTIONS` verbatim to the user as "Gaps and open questions", one of
them answered by an existing install script's pattern; a sample of 25 distinct non-empty `OPEN QUESTIONS` lines from
local runs holds several that a recorded ruling, the repo CLAUDE.md or the code answered. Nothing in the loop checked
them. Review asks already pass a ruler: a 5-runs-per-arm A/B of that ruler's prompt with and without the domain
sources named showed no difference (both arms settled the glossary-answered and code-answered asks 5/5), so that
prompt is left as it was.

## Result

A/B on a 30-file fixture whose glossary and people service say inactive people never hold access, 5 runs, sonnet:
off arm (today) hands all 4 questions to the user in every run, 20/20. On arm: the glossary-answered question settled
5/5 with `docs/glossary.md:7` as source; the code-answered question (screen can read the total the response carries)
settled 5/5 with needs_edit true and the criterion file as source; the service-account tradeoff went to the user 5/5;
the staging live-check went to the user 5/5. Questions reaching the user: 20/20 off, 10/20 on, every real one kept.
Procedure lines in the skill (route on the two printed groups, two phase-end lists): no meter run; the new
code_phase test shows the route.

## Watch

-

## Back-out

Revert the commit; after-coder then goes from the coder wait straight to the gate.
