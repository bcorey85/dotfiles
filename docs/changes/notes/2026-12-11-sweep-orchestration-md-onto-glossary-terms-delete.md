---
type: "Change"
change_type: "fixed"
title: "Sweep orchestration.md onto glossary terms; delete dead ask-outcome constants and stale entries"
description: "claude/.claude/orchestration.md said orchestrator and worker where the glossary owns orchestrating session and lane (four spots). lib/ask_outcome_words.py held APPLIED, HELD, USER_ONLY_KEY and USER_ONLY_MARK with no importer and no code writing those ask outcomes, plus a pointer to the missing review_asks.session_may_rule; docs/glossary.md carried the matching applied, held and user-only ask entries. All deleted; ACCEPTED and REJECTED stay."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-11T10:26:28-06:00"}
seq: 3
kind: "fix"
components: ["script/ask-outcome-words"]
evidence: ["agent-evals#427: zero importers of the four constants (grep over scripts, tests, bin); accepted/rejected outcomes in review_core unchanged"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Deleted `USER_ONLY_KEY`, `USER_ONLY_MARK`, `APPLIED` and `HELD` (with their comments, including the stale `review_asks.session_may_rule` pointer) from `claude/.claude/scripts/lib/ask_outcome_words.py`. Swept `claude/.claude/orchestration.md` onto the glossary terms: orchestrating session for orchestrator, lane for worker (four spots). Deleted the `applied`, `held` and `user-only ask` entries from `docs/glossary.md` and the pending entry's Avoid line that pointed at held.

## Evidence

agent-evals#427. Grep over `claude/.claude/scripts`, `tests/`, `~/agent-evals/bin` and `~/agent-evals/tests` found no importer of the four constants and no writer of the applied/held/user_only ask outcomes; `review_core.py` writes only `ask_outcome_words.ACCEPTED`/`REJECTED`, which stay.

## Result

`tests/scripts/test_review_core.py` (52 tests) and `test_adr_flow.py` (141 tests) pass; lint on ask_outcome_words.py clean; greps for the deleted constants, glossary entries and orchestrator/worker in orchestration.md return nothing.

## Watch

None.

## Back-out

Revert the commit.
