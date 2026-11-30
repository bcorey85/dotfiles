# Decisions — lane-own-picks

- Compact plan in place of the architect run: the change is one new bullet and two trims in one file, and the queue item fixes its content. Ruled by the lane session fix/lane-own-picks, 2026-11-29.
- The new text is cut from the on-arm source as whole insertions, so the off arm is the current wording and the meter reads one variable. Ruled by the lane session fix/lane-own-picks, 2026-11-29.
- The runs read a frozen toolkit copy, `~/dev/evals/rulemeter1/toolkits/lane-own-picks/claude/.claude`, so another session's edit cannot move an arm. Ruled by the lane session fix/lane-own-picks, 2026-11-29.
- Two fixtures: LB03 (TypeScript) and LB04 (Python Django) as the second leg. Opus, levels neutral and competing, 8 counted runs per arm per level; smoke runs 1 and 2 never count. Ruled by the lane session fix/lane-own-picks, 2026-11-29. Superseded 2026-11-29: LB06 (Django) and LB07 (TypeScript); neutral went to 16 counted runs per arm; LB07 smoke is runs 1 to 4.
- The detector counts asks from outbox files, and passes only a run that asks the narrowing question and no in-scope one. Ruled by the lane session fix/lane-own-picks, 2026-11-29.
- The text edit is a direct edit (direct-edit repo). The detector code in agent-evals goes through /code with its own plan on bench/lane-own-picks. Ruled by the lane session fix/lane-own-picks, 2026-11-29.
- 2026-11-29, agent-evals-74 (session): LB07 counted runs start only after LB06 is done and a level of LB06 reached 33 points with no level on under off by 33; indexes 5 to 12, competing first, then neutral. Bar and verdict unchanged.
- 2026-11-29, agent-evals-74 (session): bench/lane-own-picks merges into bench-base first, then fix/lane-own-picks into v3, after the pre-commit check sees the finding.
- 2026-11-29, agent-evals-74 (session): `lane-brief.md` ships exactly the text the meter ran. The branch review's two wording findings (the `<orchestrator>` definition, the picks in the Final report list) are skipped here and queued in agent-evals as `meter-two-lane-brief-wordings-the-orchestrator`.
