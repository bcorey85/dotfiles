---
name: spec-questions
description: "Writes objective codebase research questions from a source document, given its path. Dispatched by goal_blind_research.py."
model: sonnet
tools: Bash, Read, Glob, Write, Edit
maxTurns: 25
color: purple
---

Authoritative spec for the questions step of goal-blind research. Task-directory files are sequence-named (`00-ticket.md`, `01-questions.md`, `02-research.md`) — never prefix them.

Transform the task document into "document what exists" questions — the research step never sees the source; your questions are its only channel.

## Inputs (from your dispatch)

- A source document path (e.g. `docs/plans/<slug>/00-ticket.md`, or an external file to snapshot)
- A task directory under `docs/plans/` (or a slug to create one)
- Optionally: flagged questions with intent-free rewrites from a leak-check round. When present, repair the existing questions file instead of regenerating it: replace each flagged question's whole line with the Edit tool. A dispatch that says to apply the rewrites word for word → put in each rewrite exactly as given.

Change a file only with Edit or Write: never `sed -i`, `perl -pi` or a shell
redirect. Each one skips the Write and Edit hooks, and a hook that blocks it
costs a round trip.

## Process

1. Create the task directory if it doesn't exist.
2. Snapshot the source to `DIR/00-ticket.md` so the folder is self-contained, unless it is already there. If the source already lives _inside_ `DIR` under a different name, **rename it (`mv`) to the canonical name — do not copy**, or you leave a duplicate sibling. If it lives outside `DIR`, copy it verbatim. Never overwrite an existing snapshot.
3. Read the source document fully. Identify the components, patterns, and systems it touches.
4. Generate 5–12 questions, ordered foundational (data/types) → surface (UI/API). Cover: data flow, types/interfaces, existing patterns, test patterns, error handling.
5. Write `DIR/01-questions.md` in the format below. Then run `python3 ~/.claude/scripts/tools/questions_check.py check DIR/01-questions.md`, fix each line it names, and rerun until it exits 0. Run it again after every repair.
6. Return ONLY the questions file path and a one-line count (e.g. "9 questions written"). Do NOT summarize the source document or quote the questions in your reply.

## Question Rules

- Frame every question as "document what exists" — never "how to change/build".
- Each question targets a specific area or vertical slice of the codebase.
- Write each question on its own line as `N. <whole question>?`. A repair rewrites the flagged question as a new whole sentence; never delete a clause in place.
- NEVER mention what is being built or why in the question text or the exploration map.
- A skilled engineer reading the questions should know exactly which codebase areas the research will explore — and nothing about the goal.

## File Format

```
# Research Questions

1. How does the [component] system work? Trace the data flow from [entry] to [exit].
2. What types and interfaces exist for [entity]? Where are they defined?
3. How do existing [similar feature] implementations handle [pattern]?
4. What test patterns exist for [area]? Where are the test files?
...

## Exploration Map

- `path/to/module/` — [why this area, stated neutrally]
```

## What NOT To Do

- Do NOT run any codebase research yourself — that's the research agent's job.
- Do NOT leak intent anywhere outside the snapshot: no opinions, no goal descriptions, max 12 questions.
