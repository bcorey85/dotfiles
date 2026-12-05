---
type: "Change"
change_type: "added"
title: "hillclimb_session_waste totals recurring per-source toolkit context cost across sessions"
description: "A new tool totals startup files, hook text, skill and agent loads, repeated identical tool calls, and refused calls across recent sessions on this machine, fresh tokens apart from cache reads."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T11:57:01-06:00"}
seq: 3
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_hillclimb_session_waste.py::HillclimbSessionWasteTest::test_totals_each_source_once_per_request_with_fresh_apart_from_cache_read"
---

## Change

Added `claude/.claude/scripts/tools/hillclimb_session_waste.py` to scan local transcripts modified within `--days` (default 7, skipping `-dev-evals-` bench folders) and total per-source tokens across startup instructions/nested memory/listings, hook injections, skill and agent loads, repeated identical tool calls, and refused calls. Each source is counted once per assistant request it remains in context (fresh on its first request, cache read on subsequent requests until compaction), broken down by model and session count. Wired into `skills/hillclimb/SKILL.md` under `## Read the environment`.

## Evidence

Fixture unit test in `tests/scripts/test_hillclimb_session_waste.py` and a live 7-day local run over 2,187 sessions (7,113 transcripts) filed in `agent-evals/findings/2026-12-04-seven-day-cross-session-toolkit-context-waste-on.md`.

## Result

Fixture test, `tests/lint.sh`, and `tests/duplicate_code.py` pass; local 7-day run completed in 24 s and ranked the top recurring toolkit sources.

## Watch

Next hillclimb run on home and work machines: check whether top recurring sources surface actionable toolkit cuts backed by work-log counts.

## Back-out

Remove `hillclimb_session_waste.py`, `test_hillclimb_session_waste.py`, and the bullet in `skills/hillclimb/SKILL.md`.
