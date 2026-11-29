# Decisions

## Direction & Constraints

Session rulings by agent-evals-6b, 2026-11-29:

- A script check comes before prose. A new or reworded prompt rule ships only after rule-meter runs.
- verify-log refuses the row or logs it as partial. It never rewrites a verdict silently.
- A plan with no close-pass phase, or one whose boxes the skill-done pass ticked, sees no new step.

Session rulings by agent-evals-6b (not the user's), 2026-11-29, on the reported conflict between the clauses of the Done when:

- Go on with the refusal. Its text splits by caller: inside /close-branch Step 5, leave the row out; anywhere else, finish the pass and tick the boxes, or send the row as partial. /verify-branch is never offered "leave it out".
- Standing ruling by agent-evals-6b at 2026-11-29: the finished-pass clause of the Done when is narrowed to a finished pass whose boxes are ticked covers: rewords
- The counts behind it: 2 of the 3 close-pass rows ever sent came from /close-branch Step 5. 10 of 30 finished plan copies left a counted box open; counted once per plan, 7 of 23: 14 with every box ticked, 7 with none, 2 with no box. One of the 7 is the incident; the other 6 hold 12 open command boxes.
- The resume denial names both ways out (run /close-branch, or untick the phase) and fails open on a transcript it cannot read.

Picked by the lane session, 2026-11-29: a compact plan in place of the architect run (one spec, no goal-blind research), because the change is two checks in existing scripts.

## Resolved

### 1. Row check

- **Choice**: refuse with exit 2 and write nothing. Picked by the lane session, 2026-11-29.
- **Alternatives**: log as partial.
- **Why**: a partial row on a finished pass logs NEEDS CHANGES, and the caller's verdict stays the caller's.
- **Trade-off**: a /close-branch Step 5 run that sends the row before the boxes are ticked leaves the row out. 2 of the 3 close-pass rows ever sent came from there. Reported to agent-evals-6b on 2026-11-29.

### 2. Which boxes count

- **Choice**: every unticked top-level box except N/A, Manual Verification and deferred boxes. Picked by the lane session, 2026-11-29.
- **Alternatives**: every box.
- **Why**: finished plans leave deferred boxes open by definition.
- **Trade-off**: a pass whose only open boxes are deferred logs done.

### 3. Where the run-end check sits

- **Choice**: at the fork's end (SubagentStop and SubagentHandback), from transcripts. Picked by the lane session, 2026-11-29, on the plan review; agent-evals-6b's ruling A named the stop.md gate and is told of the move.
- **Alternatives**: the Write of stop.md, with the tick kept in resume.json.
- **Why**: the Write gate catches 1 of the 3 recent resumes that ticked a close pass with no close-branch call; its record goes stale when a resume calls no phase_start.py; and it needs three more files changed.
- **Trade-off**: a tick made from Bash is not read (0 of 35 close-pass ticks).

### 4. Boxes at the run end

- **Choice**: ruling A by agent-evals-6b (session, not the user's), 2026-11-29: a newly ticked close phase with an open counted box is refused. Terms: a box is ticked only when its command or record passed on this tree, with that evidence named, and else the phase stays unticked; one box reader shared with verify-log; the text says the box edits are allowed in this call; no prompt text changes; a coder that still refuses is reported.
- **Alternatives**: B, reword closing-phases.md (queued as a rule-meter item); C, the row refusal alone.
- **Why**: nothing ticks the boxes: closing-phases.md asks for evidence lines (0 plans hold one) and the tick coder is limited to the Phase Status line.
- **Trade-off**: one coder call where the boxes were left open.

### 5. One block per final reply

- **Choice**: at SubagentStop a second stop in a row passes; a hand-back is denied each time. Picked by the lane session, 2026-11-29.
- **Alternatives**: block every stop.
- **Why**: every check of that hook works so, so that a stuck fork cannot spin.
- **Trade-off**: a fork that ignores the block ends; verify-log then still refuses the row while a box is open.

### 6. Row shape

- **Choice**: only a row that starts with a phase number and says close pass. Picked by the lane session, 2026-11-29, on the plan review.
- **Alternatives**: any row that starts with Close pass.
- **Why**: a real row `Close pass: a test that ...` is one finding, not the phase; the 3 real phase rows all carry both.
- **Trade-off**: a criterion row of the phase is not judged unless its item starts `Phase N` and also says `close pass`.

### 7. Fixture for the real close-pass section

- **Choice**: the real incident section is the fixture for AC3, held as a constant of literal text, never read from the plan at test time. Ruled by session agent-evals-6b, 2026-11-29.
- **Alternatives**: the made-up close-pass spec alone; reading the plan file in the test.
- **Why**: the made-up spec does not carry the shape that the incident row met; a literal copy keeps the test independent of any plan on disk.
- **Trade-off**: a 20-line copy sits in the test file.

### 8. Where manual_level_after lives

- **Choice**: `manual_level_after` stays in `lib/plan_format.py`, as one function shared by both Manual Verification readers. Ruled by session agent-evals-6b, 2026-11-29.
- **Alternatives**: a second reader in each caller, to keep the Constraints line "plan_format.py gets no new function".
- **Why**: two copies of the same reader would break the one-owner rule for plan text.
- **Trade-off**: the Constraints line has one exception, logged under Plan Deviations.
