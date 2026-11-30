# Design Decisions — code-launch-gate-1129

> Research: ./02-research.md
> Status: 14/14 resolved

## Queue

- [x] D1. Where the gate lives — from backend-architect
- [x] D2. How the launches of a session are read — from backend-architect
- [x] D3. How args name a plan — from backend-architect
- [x] D4. The live test — from backend-architect
- [x] D5. A fork idle on its own background work — from backend-architect
- [x] D6. What the deny says — from backend-architect
- [x] G1. A tool-less assistant record that announces a tool call — design gap
- [x] P1. Meta `stoppedByUser` in the live test — plan review
- [x] Q3. The real hook event — from backend-architect
- [x] S1. The None guard in `fork_is_running` — close pass, smell review
- [x] R1. A fork that ended its turn while its child runs — close pass, code review
- [x] S2. Where the plan path is resolved — close pass, smell review
- [x] V1. The two Agent-run items the verifier did not run — branch end
- [x] T1. A plan word that ends in a period — branch review

## Resolved

Each block below is a pick of the lane session, inside the brief's files and the ticket's criterion (2026-11-29).

### 1. Where the gate lives
- **Choice:** a new `gates/code_launch_gate.py`.
- **Reasoning:** the folder holds hook gates; one concern in one file.
- **Alternatives rejected:** a verb in `code/fork_children.py`: it would load the process and wait modules on every Skill call.
- **Trade-off accepted:** one new file and one settings line.

### 2. How the launches of a session are read
- **Choice:** a small `lib/code_fork_runs.py` owns the code forks of a session with their plan path, and the test that a fork runs. The shape test of a forked Skill result moves out of `LoopTranscript.read_skill_fork` into one function that both use, with no behavior change, if that move stays small.
- **Reasoning:** `LoopTranscript` raises on a torn line and orders by line, and 13 readers import it.
- **Alternatives rejected:** extending `LoopTranscript`: the incident's fork reads as finished there.
- **Trade-off accepted:** a second reader of the main transcript; an owner line for agent-evals-06 to rule on.

### 3. How args name a plan
- **Choice:** the first word after an optional `resume` and `+` words, only when it ends in `.md`; `~` expanded, joined to the cwd of the call (the launch record's own `cwd`, the event's `cwd`), real paths compared. Anything else passes.
- **Reasoning:** 1236 of 1886 real launches name the plan this way; a path inside free text is often a shared file.
- **Alternatives rejected:** any `.md` in the text denies launches of other work; resolving a pathless resume from the branch guesses.
- **Trade-off accepted:** a pathless resume passes, as the brief rules for a launch that cannot be matched.

### 4. The live test
- **Choice:** the fork's own transcript decides, by its last whole user or assistant record. Ended: no transcript, meta `stoppedByUser`, an API error, an interrupt text, an assistant record with no tool call, or a non-error SubagentHandback result. Cannot tell, so pass: no live registry row for the session, no `startedAt`, no record timestamp. Ended: last record older than `startedAt`. Otherwise running.
- **Reasoning:** the incident's resumed fork shows as running at 22:14:31; meta `finished` and every notification are ignored, since a resume leaves the first stale and a notification does not prove an end. A crash leaves an open tail older than the new process: 10 of 10 real dead tails.
- **Alternatives rejected:** ordering main-transcript events: six event kinds, and a self-woken fork leaves none.
- **Trade-off accepted:** two launches in one assistant message both pass.

### 5. A fork idle on its own background work
- **Choice:** a fork whose last record is an ended turn is not running, so the launch passes.
- **Reasoning:** the real case (d3634e2a) had written its stop and needed the relaunch. Forks do end a turn while a child runs; decision 12 measures what that costs.
- **Alternatives rejected:** counting an open child as running: a dead child would block a launch.
- **Trade-off accepted:** such a fork that wakes later can overlap.

### 6. What the deny says
- **Choice:** the fork's agent id, the plan path, send it the feedback with SendMessage, and, to replace it: SendMessage `stop`, fork_children.py, then TaskStop. Every launch is denied while the fork runs.
- **Reasoning:** display names repeat (`code`, `code-2`); a once-only deny would let the second try through.
- **Alternatives rejected:** a once-per-fork record in the store.
- **Trade-off accepted:** none found.
- The deny text names fork_children.py because TaskStop alone leaves a detached review loop running; reviewer finding, fixed 2026-11-29.

### 7. The real hook event
- **Choice:** captured on 2026-11-29 with a denying dump hook passed through `claude -p --settings`; kept, with paths made generic, as `./skill-event.json` for the test fixture.
- **Reasoning:** the toolkit rule wants one captured event per type. A main-session event has no `agent_id` or `agent_type`.
- **Alternatives rejected:** fields assumed from a PostToolUse reader.
- **Trade-off accepted:** none.

### 8. A tool-less assistant record
- **Choice:** it ends the fork only when its `stop_reason` is not `tool_use`.
- **Reasoning:** Claude Code writes a text block before its call as its own record; the gap is 1% of fork run time and held 4.7 s of the incident. Ruled by the lane session, 2026-11-29.
- **Alternatives rejected:** every such record ends the fork: the launch leaks in that gap.
- **Trade-off accepted:** a crash in the gap reads as running until `startedAt` clears it; none in 917 ends.

### 9. Meta `stoppedByUser` is not read
- **Choice:** the meta file is never read; this replaces that part of decision 4.
- **Reasoning:** all 8 stopped subagents on disk already end on an interrupt or a delivered hand-back, and the flag is stale after a resume. Ruled by the lane session, 2026-11-29, with the other plan-review gaps (registration line, unreadable-transcript test, sweep wording) taken as written.
- **Alternatives rejected:** keeping the flag lets a resumed fork through.
- **Trade-off accepted:** a stop that leaves no interrupt record reads as running until the process restarts; none is on disk.

### 10. The None guard in `fork_is_running`
- **Choice:** deleted, with its docstring words and its subtest. Accepted by the lane session, 2026-11-29.
- **Reasoning:** `running_forks` returns early on no session start, so the guard never runs; AC6 is held by the gate's own test.
- **Alternatives rejected:** keeping a second check of the same fact.
- **Trade-off accepted:** `fork_is_running` needs a number; its one caller gives one.

### 11. Where the plan path is resolved
- **Choice:** it stays in `plan_path`; no `lib/real_path.py`. Rejected by the lane session, 2026-11-29.
- **Reasoning:** a relative word with no cwd being no plan is a rule of the plan path. A search of the toolkit found no other code that expands, joins to a cwd and takes the real path with that rule.
- **Alternatives rejected:** a new module for `os.path.expanduser`, `os.path.join` and `os.path.realpath`.
- **Trade-off accepted:** none.

### 12. A fork that ended its turn while its child runs
- **Choice:** decision 5 stands; the children are not read. Rejected by the lane session, 2026-11-29.
- **Reasoning:** over 2603 real same-plan launch pairs, 2580 had an ended fork. No launch met a child of it at work. The proposed rule would have counted one pair as running: a coder whose last record was 54 minutes old, which never wrote again. The toolkit rule adds code only for a defect a session hit.
- **Alternatives rejected:** counting the fork as running when a child passes `fork_is_running`.
- **Trade-off accepted:** a launch in that window passes; such a fork that wakes later can overlap.

### 13. The two Agent-run items the verifier did not run
- **Choice:** the sweep and the hook timing are accepted as run on c436bd4b3. They are not rerun on the head. Ruled by agent-evals-06, 2026-11-29.
- **Reasoning:** the auto-mode classifier denied the verifier's own run. Since c436bd4b3 `code_forks` is unchanged; the None guard is gone (the caller has the check), and the rest is text and a rename. Sweep: 876 of 876 parsed, 575 launches with no plan path, the incident pair running, 22 other running pairs all of the five named forks. Median 0.216 s on the largest transcript, 0.048 s on another skill.
- **Alternatives rejected:** a rerun on the head.
- **Trade-off accepted:** the numbers are from the earlier tree.
- The same ruling covers the owner line in `claude/.claude/scripts/CLAUDE.md`.

### 14. A plan word that ends in a period
- **Choice:** trailing periods of the plan word are cut before the `.md` test; this amends decision 3. No criterion changes. Picked by the lane session, 2026-11-30, on the branch review's ask. Accepted by agent-evals-06, 2026-11-30.
- **Reasoning:** 3 of 1739 real launches write `spec.md. Tests run ...`; such a fork maps to no plan, so a second launch passes.
- **Alternatives rejected:** other punctuation too: no real launch has it.
- **Trade-off accepted:** a plan file whose name ends in `.md.` is not seen.
- agent-evals-06 also accepted the cut of the replace steps from the gate's docstring, and kept decision 13, 2026-11-30.

## Direction & Constraints

- Lane brief (agent-evals-06, 2026-11-29): a gate, not skill prose. A dead fork never blocks a launch. A fork of another
  session, or of another plan, is no match. When the gate cannot tell, the launch passes. Keep the diff small.
- Lane brief: edit no `lib/script_utils.py`, `review/review_loop_calls.py` or `review/review_fix*.py`. Edit no
  `settings.json` and no CLAUDE.md: the `settings_hook.py` line and any owner line go to agent-evals-06.
- Defect proven on 32ddbe512: `settings.json` has no PreToolUse `Skill` matcher, so no hook can refuse a Skill launch.
  Its one `Skill` matcher runs the telemetry row `ledger-hook skill-use`. `gates/waiting_review_launch.py` is a
  SessionStart reminder, `code/resume_review_gate.py` reads a fork's stop.md Write, `review/open_child_gate.py` runs on
  SubagentHandback and `fork_children.py hook` on TaskStop.
- Real data (this machine's transcripts): 1030 `/code` fork metas. Skill launch results: 750 background
  `{success, commandName, status:"forked", background:true, agentId, result}`, 9 foreground forked, 2 other. Ten pairs
  of code forks overlapped inside one session: eight on other plans or free-text briefs (must pass), two on one plan.
- The item's incident, session 19bd7034, times in UTC on 2026-11-23. Fork a61e2c667f222252d finished; its notification
  was enqueued (`queue-operation` enqueue) at 22:14:18.273. SendMessage to it ran at 22:14:19.486 and answered
  `Resuming agent code` with `resumedAgentId` at 22:14:20.325. The old notification was attached after that line in the
  file, with its earlier timestamp. The second `Skill code resume <same spec.md>` ran at 22:14:31.362. So the first
  fork was a finished fork that SendMessage resumed, and line order is wrong where timestamp order is right.
- Session d3634e2a, the other same-plan pair: the first fork was notified completed at 06:58:08, the second launch came
  at 06:59:08, and a background event woke the first fork at 07:10:01. It was finished at the launch, so it passes.
- Endings on disk: `finished` in the meta is sticky for a resumed fork and is not proof after a resume; `[Request
  interrupted by user…]` as the last record; `stoppedByUser` in the meta; task notifications with `killed`, `stopped`,
  `failed` or `completed`; an API error as the last record; nothing at all after a crash (exit code 137 as the last
  tool result), where the fork's last record is older than the session row's `startedAt`.
- The plan of a fork comes from the launching Skill call's `args`, joined to the fork through the tool result's
  `agentId`; the meta's `description` is cut at about 50 characters.
