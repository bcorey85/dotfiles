---
type: "Change"
change_type: "changed"
title: "code runs a phase's handoff steps through code_phase.py"
description: "One step script, code_phase.py, runs /code's phase start, coder gate, packet, coder wait, review start and wait, result route, change-file check and tick, so the code-fork spends two calls per phase on them instead of about nine turns."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T07:48:46-06:00"}
seq: 3
kind: "step-removal"
components: ["agent/code-fork", "skill/code", "script/code-wait", "script/code-phase"]
evidence: ["transcript read", "work logs", "bench run", "user rule"]
watches: ["code-fork-handoff-cache-read", "code-fork-handoff-responses"]
test: ""
proof: ["2026-12-08-scripting-the-code-phase-handoff-cuts-code-fork"]
---

## Change

- `scripts/code/code_phase.py` (new): `start <plan> <N> [--new-run|--resume] [--gate-evidence]` runs coder_gate clear, phase_start, gate_commands into coder_gate set, and coder_packet, and prints the packet for the fork to paste into the coder prompt. `after-coder <agentId|-> [-- flags]` waits on the coder through code_wait, runs coder_gate finish, starts and waits on review_driver with the phase's flags, prints one digest of review-result.json, and on a clean done runs phase_change_file.py and plan_edit tick. Each call prints one route line: `NEXT:`, `STOP:`, `TICKED:` or `Still working`.
- `scripts/code/code_wait.py`: the agent wait returns its report as `agent_report` (lines plus the plan-impact outcome) so code_phase reuses it; the `agent` and `review` verbs print as before.
- `skills/code/SKILL.md`: steps 3 to 5 become step 3 (`start`, then the coder dispatch) and step 4 (`after-coder` and its routes). Resume after an ask runs `after-coder - -- --resume`. With two parallel coders, the fork waits on one with `code_wait.py agent` first and runs `after-coder` with the other's id.
- `lib/fork_review.py`, `lib/code_run_names.py`: the hand-back gate counts `code_phase.py start` as a phase start and an `after-coder` call whose output says the review driver started as a review start, and its reason names `after-coder`.
- The fork keeps the coder dispatch and every stop; it gets no Edit or Write. The coder packet stays inline in the coder prompt.

## Evidence

Transcript read of 114 home code-forks since 2026-12-01 and the 33 forks of rawkit T run 1: handoff turns are 46% and 33% of code-fork cache read; the removable part (all handoff turns but the coder dispatch, the stop write and the two code_phase calls) is 28% and 20%. Polls are 12% at home and 0 under `claude -p`. Work logs (agent-tokens.txt, week 202649): code-fork 138 dispatches, 27 requests, 2.0M cache read and 1,673 s wall each. User rule 2026-12-08, relayed by the orchestrating session.

## Result

Handoff turns per code-fork turns, finding 2026-12-08-scripting-the-code-phase-handoff-cuts-code-fork:

| Phase | off (A, master's path, 1a2eecd65) | on (B, code_phase, 154465998) |
| --- | --- | --- |
| 0 | 21 of 48 turns, 1.26M cache read | 14 of 30 turns, 0.85M cache read |
| 1 | 9 of 16 turns, 0.46M cache read | 15 of 21 turns, 0.54M cache read |

rawkit WH-200, n=1 per arm. Phase 0: code-fork turns 48 to 30, handoff turns 21 to 14, code-fork cache read 1.26M to
0.85M. Phase 1 does not compare (B stopped once on an environment check and resumed; A did not stop): 16 to 21 turns.
Both arms ticked both phases with the same environment test failures. The user ruled 2026-12-08 that a cut near 20% is
worth shipping; the watch reads the real cut.

After the bench, `after-coder` waits on the review in one call instead of returning every 90 s: B's Phase 1 spent 7 of
its 15 handoff turns on those reruns.

The branch review then made `after-coder` save a checkpoint at each finished stage, so a killed call resumes where it
stopped; scripts/CLAUDE.md's once-per-run write rule names that exception.

## Watch

code-fork cache read per dispatch (`agent_cache_read_per_dispatch`, class code-fork) and requests per dispatch (`agent_responses_per_dispatch`, class code-fork) from data-ingest/agent-tokens.txt, both down. Baseline week 202649: 2.0M cache read and 27 requests per dispatch.

## Back-out

Revert the commit: SKILL.md steps 3 to 5 come back with the code_wait.py commands, and code_phase.py goes.
