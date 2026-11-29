# Research Questions

1. How does `plan_check.py owner` determine a plan or ticket's owner? Trace the data flow from the ticket file text to the printed owner value, including which lines or headings it reads.
2. What owner values exist (`user`, `session`, `plan`), and where are they defined and consumed by other scripts, skills or rules?
3. How does `lib/plan_format.py` parse ticket text, including any `Source:` line and the acceptance-criteria headings? Where is the grammar defined?
4. What steps, skills, agents or scripts write a lane ticket (`00-ticket.md`) from queue items, and how do they build its title, context and Done-when text?
5. What is the format of queue items under `~/agent-evals/queue/`, and how do the scripts that read or write them (such as `build_queue.py`) name the slug and file path?
6. How do existing tickets that carry a `Source:` line look, and how do the lane-brief, claim and snapshot steps handle that line?
7. How is a ruling on an acceptance-criteria cut or reword recorded and checked against the owner (decision log, plan deviations), and which gates read the owner?
8. What test files exist for `plan_check.py` and the ticket-writing steps under `tests/scripts/`, and what fixtures and path helpers do they use?
9. How do the existing steps handle a ticket made from several queue items, and what happens when the items have mixed authorship?

## Exploration Map

- `claude/.claude/scripts/code/` — plan check and the `owner` verb
- `claude/.claude/scripts/lib/plan_format.py` — plan and ticket text grammar
- `claude/.claude/skills/` — skills that write lane tickets or briefs from queue items
- `claude/.claude/scripts/tools/` — lane and queue helper commands
- `~/agent-evals/bin/` and `~/agent-evals/queue/` — queue item format and tooling
- `docs/plans/` — existing ticket examples
- `tests/scripts/` — test patterns for plan check and related scripts
