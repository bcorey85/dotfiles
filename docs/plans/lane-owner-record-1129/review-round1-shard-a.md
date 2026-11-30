# Plan review round 1 (whole spec)

VERDICT: NEEDS CHANGES (1 blocker, 7 gap)

- BLOCKER Phase 2 §3 `lane_agent`: the single-agent fallback applies even with a recorded session id, so a bystander session is prompted.
- GAP Phase 2 §2: mid-run cuts that end on a user prompt, a meta record or a non-`end_turn` assistant text read as not judged.
- GAP Phase 3 Success vs Phase 2 §2: a lane that ended on a plain-text question is prompted.
- GAP Phase 3 §2 PROMPT check: the readers of typed prompts are incomplete (`human_turn_lookup.py`, `announced_step.py`).
- GAP Phase 2 §2: "tool_result or tool_use" has two readings.
- GAP AC4: no owning phase, and the stow step is not scheduled.
- GAP Phase 1 shape: more than 10 files with no `— atomic:` reason.
- GAP Phase 3 §2 `prompt_lane`: failure of the re-list, and an agent with no pane id, are unspecified.
- NIT state write merge; later lanes after a failed send; corrupt state before or after the list; ban regex covers 4 of 12 moved names; no `--root` value; name-only reown output; torn line anywhere.
