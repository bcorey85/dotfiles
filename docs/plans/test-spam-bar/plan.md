# A new test needs a likely, costly failure

Source and contract: `00-ticket.md`, then `acceptance-criteria.md`. Agent prose is edited directly (direct-edit repo).

## Scope

- In: `claude/.claude/skills/coder-core/SKILL.md`, `claude/.claude/agents/test-reviewer.md`,
  `opencode/.config/opencode/agents/test-reviewer.md`, `docs/toolkit-script-rules.md`, `docs/rule-anchors.md`, one
  change note.
- Out: the existing tests. Their removal is a separate task.

## Phase Status

- [x] Phase 1: edit the two prompts and the script rules, and measure them against master's text (risk: medium)
- [x] Phase 2: port, anchor rows and change note (risk: low)

## Phase 1: edit and measure

- Edit the test section of `coder-core` and Steps 2 and 3 of `test-reviewer`.
- Measure with rule meter TB01 to TB03 (control: the `M` twin reads master's text), three runs per cell.

#### Automated Verification

- [x] `rg -ci "missing test patterns|Missing Edge Cases" claude/.claude/agents/test-reviewer.md opencode/.config/opencode/agents/test-reviewer.md` prints nothing

## Phase 2: port and records

#### Automated Verification

- [x] **Anchors**: no fault for the two prompts - `claude/.claude/scripts/tools/rule-anchors.sh check`
