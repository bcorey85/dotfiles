# Lane own picks: a lane builds the picks its brief leaves open

## Scope

- In: `claude/.claude/skills/_shared/lane-brief.md`, its three rows in `docs/rule-anchors.md`, one change file under `docs/changes/`; in agent-evals (branch bench/lane-own-picks) the scenarios, detector, registration and finding.
- Out: `settings.json`, every CLAUDE.md, `orchestration.md`, and every other skill.

## Phase Status

- [x] Phase 1: the rule-meter scenario, registered and run (risk: low)
- [x] Phase 2: the lane-brief text, when the meter moves (risk: low)

## Phase 1: the rule-meter scenario, registered and run

In agent-evals: the fixtures, the detector and its tests (its own plan there), scenarios LB06 and LB07 (LB03 to LB05 are retired smoke rounds), a registration pushed before any run, then the runs.

### Success Criteria

#### Automated Verification

- [x] **Agent-run**: the registration commit is older than the first counted row

## Phase 2: the lane-brief text, when the meter moves

Bar: on minus off of 33 points or more at 8 runs per arm. Below it: the finding, and no text change. At or above it: the text, flat line count, anchors, change file with per-arm counts.

### Success Criteria

#### Automated Verification

- [x] The lane-brief tests pass - `python3 tests/parallel_tests.py test_lane_brief.py`
- [x] The anchors hold - `bash claude/.claude/scripts/tools/rule-anchors.sh check`

## Plan Deviations
