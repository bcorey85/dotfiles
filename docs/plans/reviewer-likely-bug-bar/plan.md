# Code reviewer: a likely-bug bar

Source and contract: `00-ticket.md`, then `acceptance-criteria.md`. Agent prose is edited directly (direct-edit repo).

## Scope

- In: `claude/.claude/agents/code-reviewer.md`, `opencode/.config/opencode/agents/code-reviewer.md`,
  `docs/rule-anchors.md`, one change note under `docs/changes/`.
- Out: `claude/.claude/skills/_shared/reviewer-calibration.md`: its `blocker` likelihood test agrees
  with the bar, and the override sentence in the agent file settles its "does not ship" and "don't flag" lines.

## Phase Status

- [x] Phase 1: measure the bar against the old line, then edit the reviewer (risk: high)
- [x] Phase 2: opencode port, rule anchor row, change file and finding file (risk: low)
- [x] Phase 3: known-bug replay list (risk: low)

## Phase 1: measure, then edit

- Measure the old and new agent files on the plant in `~/dev/evals/reviewer-likely-bug-bar/`, 8 runs per arm,
  registered and sealed before the first counted run.
- Edit `agents/code-reviewer.md` with the third text, measured in round 3. Security behavior is not measured
  (`03-decisions.md`).

#### Automated Verification

- [x] `rg -c "however rare" claude/.claude/agents/code-reviewer.md` prints nothing

#### Manual Verification

- [x] The round's hand-read counts meet the sealed reading (AC 2: rare dropped and likely kept in all three rounds;
  bound 5 of round 3, the docstring floor, MISSED and shipped on the user's ruling, `03-decisions.md`)

## Phase 2: port and records

- Update the opencode port, the `## Output Format` anchor row and the change note.

#### Automated Verification

- [x] **Anchors**: no fault for the reviewer - `claude/.claude/scripts/tools/rule-anchors.sh check`

## Phase 3: known-bug replay

- List each 2026-11-02 known bug with kept or dropped and why.

#### Manual Verification

- [x] The list has all 19 bugs and was sent to the orchestrating session
