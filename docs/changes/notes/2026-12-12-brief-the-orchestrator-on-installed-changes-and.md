---
type: "Change"
change_type: "added"
title: "Brief the orchestrating session on installed changes and combine helper trial reports"
description: "Orchestrating sessions see selected changes and active trials from the installed toolkit, then report distinct helper observations together."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T20:39:20-06:00"}
seq: 52
kind: "procedure-rule"
components: ["script/toolkit-brief", "script/append-jsonl-row", "script/merge-gate", "agent/review-loop", "skill/code", "skill/review", "skill/review-findings", "skill/refactor", "skill/close-branch"]
evidence: ["procedure run", "user ruling"]
watches: []
asked: "2026-12-12: The user proposed weekly awareness of new toolkit behavior and active trials to report benefits and problems, then approved pursuing this after installed release attribution."
proof: ["2026-12-12: Ran toolkit_brief.py in two disposable stowed revisions. A detached older pin showed only its one highlight. The newer revision showed two and the helper trial. Old highlights dropped while the trial remained through its last UTC date. The next day and an empty selection returned no text. Both bench guards stayed silent.", "2026-12-12: Ran toolkit_brief.py --check, then walked the preview and real skill steps with a separate reader. Two reports of release_monday reusing parse_iso_date and a distinct false positive against parse_strict_iso_date produced one HELPER TRIAL line. A README-only review had neither lookup request nor line. Refactor kept an incomplete path alongside the lead."]
queue: "518"
---

## Change

`claude/.claude/scripts/tools/toolkit_brief.py` reads the selected change notes in `docs/changes/weekly.json` at the installed commit. `claude/.claude/scripts/telemetry/append-jsonl-row --toolkit-version` returns the same provenance as review runs without writing a row. The flag must stand alone. `claude/.claude/scripts/tools/merge_gate.py` and the reader share the unchanged note parser in `claude/.claude/scripts/lib/change_note.py`.

`claude/.claude/skills/code/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/refactor/SKILL.md` and `claude/.claude/skills/_shared/review-loop.md` call it at the first relevant step, once per task. No new hook, always-loaded rule, reviewer, or dispatch prompt. Skip blinded work. The existing helper lookup gives the observation request to the assigned role, not every agent.

`claude/.claude/skills/review/SKILL.md` passes saved refactor observations into loop state separately from the handoff. `claude/.claude/skills/review-findings/SKILL.md` and `claude/.claude/skills/code/phase-end-block.md` relay one combined line. Keep distinct effects, disagreements and incomplete reasons out of notes, findings and credit. On resume, omit observations already shown, not pending recap items.

## Evidence

The helper trial already collected feedback after independent search. Forwarding all lines repeated the same observation and did not identify the active trial or its review date. A walkthrough exposed the risk of losing refactor evidence on resume if combined only at the final print. The loop now takes it before dispatch.

## Result

The example installed brief used 96 words (647 bytes) for a descendant. The seven triggered skill bodies grew by 243 words total, not loaded together; descriptions and session startup are unchanged. Median over seven local runs was 60.9 ms with output, 47.7 ms suppressed, 7.5 ms for bare Python. Moving the parser out of the landing CLI preserved field and section results for 1,822 of 1,822 notes. Full lint and 328 focused tests passed. The reader also matched the writer on a tagged install and its descendant and withheld context on a dirty installation. These are procedure controls, not a measured improvement in reuse or review.

## Watch

Select at most three significant note stems and two trials in `docs/changes/weekly.json`; run `python3 claude/.claude/scripts/tools/toolkit_brief.py --check` from the edited checkout. Highlights last seven UTC dates. A trial names its trigger, observing role, benefits, problems and last UTC date. Revisit helper feedback by 2026-12-27; expiration ends the reminder only. Look for verified leads, misses, distracting suggestions, lost independent findings and repeated reports. Keep examples local. No inference from invocation, non-use or silence.

## Back-out

Clear both lists of selections to stop the brief, or revert the procedure and anchors together. Keep the existing lookup and release stamps.
