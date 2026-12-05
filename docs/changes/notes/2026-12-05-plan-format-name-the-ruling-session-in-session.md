---
type: "Change"
change_type: "fixed"
title: "plan_format: name the ruling session in session-owned Plan Deviations entries"
description: "plan_format.ruling_owner and review_fix_plan_impacts name the live session that ruled so a lane's own pick never reads as the orchestrating session's sign-off."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T09:19:50-06:00"}
seq: 4
kind: "fix"
components: ["skill/review", "skill/code"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_fix_script.py::ReviewFixScriptTest::test_decide_by_session_names_the_ruling_session_not_another_live_session"
queue: "a-review-or-code-run-s-own-ruling-reads-as-the"
---

## Change

- `claude/.claude/scripts/lib/plan_format.py`:
  - Added `session_ruling_owner(session_id=None)` which looks up the live session's display name via `session_registry.session_display_name` and returns `session <name> (the session, not the user)`, falling back to `the session, not the user` when no live registry row names it.
  - Updated `ruling_owner(repo_dir, by)` to use `session_ruling_owner()` for `--by session`.
- `claude/.claude/scripts/review/review_fix_plan_impacts.py`:
  - Updated `session_adoption_lines` and `record_standing_adoption` to call `plan_format.session_ruling_owner()`.

## Evidence

judgment

## Result

Session-owned rulings in `## Plan Deviations` name the exact live session that ruled, never attributing a lane's own ruling to another live session or an orchestrating session.

## Watch

-

## Back-out

Revert the `plan_format.py` and `review_fix_plan_impacts.py` change.
