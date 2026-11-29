# Research Questions

1. What heading and list-item shapes does the plan and ticket text format use, and where is the single function that reads them defined in `lib/plan_format.py`?
2. How does `ticket_criteria` in `lib/plan_format.py` walk a ticket's headings and items, and what does it return for each input shape?
3. What types, return values and numbering schemes does `ticket_criteria` produce, and which fields do its results carry?
4. Which scripts, skills, agents and hooks call `ticket_criteria` or read its output, and what does each do with the result?
5. How does the criteria file path (the file a plan keeps beside the ticket) get read, and how does it relate to the ticket's own criteria?
6. How do the real tickets under `~/agent-evals/queue/` and plan `00-ticket.md` files lay out their headings (levels, repeated headings, nested headings)?
7. How does `plan_check.py owner` decide who wrote the criteria, and which functions in `lib/plan_format.py` does it share with `ticket_criteria`?
8. What tests cover `ticket_criteria` and related ticket readers in `tests/scripts/`, and what fixtures and helpers do they use?
9. How do other readers in `lib/plan_format.py` (such as `ac_quotes` and `plan_ac_quotes`) handle repeated or nested sections of the same heading name?
10. How does the `REAL_PLANS=1` sweep in `tests/run.sh` exercise the plan format reader, and which functions does it call?

## Exploration Map

- `claude/.claude/scripts/lib/plan_format.py` — the owner of plan and ticket text parsing
- `claude/.claude/scripts/code/plan_check.py` — plan check commands, including owner detection
- `tests/scripts/` — test files and fixtures for the plan format and ticket readers
- `tests/run.sh` — suite runner and the real-plans sweep
- `claude/.claude/scripts/` — callers of the ticket reader across scripts and hooks
- `claude/.claude/skills/` and `claude/.claude/agents/` — skills and agents that consume ticket criteria
- `~/agent-evals/queue/` — real ticket files for heading shapes
