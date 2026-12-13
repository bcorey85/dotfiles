# Shared Plan Format (single source of truth)

The implementation-plan artifact contract. Producer `/eng-spec`; consumers `/code` (phase gates), `/close-branch` (reconciliation), humans.

## Risk tiers (assigned per phase, recorded on its Phase Status line)

- `high`: touches migrations or data mutation, auth/security surface, public
  API contracts, irreversible operations, or cross-service boundaries.
- `low`: internal logic, UI, tests, easily-reverted config.
- When in doubt, `high`; untagged = high. `low` resumes mechanically, `high` needs human sign-off.

## Format rules (hard)

- `## Phase Status` is mandatory — never delete it. Consumers find it by HEADING, not position (hoisted to top in `spec.md`).
- Every Phase Status line carries a `(risk: low|high)` tag.
- A phase that cannot start until an outside event (another branch merged, a flag turned on) appends `— gate: <condition>` to its Phase Status line. At a gated phase `/code`:
  - stops before it and names the condition;
  - unless the task text already holds the release (who sent it, when, and their words verbatim): then the phase starts in one step and the coder packet carries that evidence.
- A phase moved to another ticket is marked `- [-] Phase N: <title> — moved to <KEY>`. A `## Plan Deviations` line names `Phase N` and `<KEY>` with the user's sign-off (who and when). `/code` never runs it, and `/close-branch` does not check it.
- Each ticket AC that a unit test can practically check gets at least one test in the plan. An AC that only an integration or end-to-end test can check gets that test. One that no test can check is listed under `## Manual only` in `acceptance-criteria.md` with the reason, and its phase's Manual Verification holds the scenario. Non-ticket criteria in `acceptance-criteria.md` (such as damage-path additions) follow the likely-and-costly bar below. A phase with no behavior keeps its checks in Automated Verification.
- A plan names any other test only for a failure that a person reaches through normal use or a normal state, that is likely, and that costs something real: data loss, a security exposure, a crash, a wrong result or a blocked flow.
- Every other behavior of a phase is stated in Changes Required and gets no test. A test checks one behavior: a second input on the same path is not a test, and a case table never holds one that the bar leaves out. The exact value where a rule flips, such as an upload of exactly the size limit, is a behavior of its own: it gets a test when a wrong result there meets the bar.
- A rule is tested at one layer. Each other entry point that applies it gets at most one wiring test.
- Phases are VERTICAL slices (each independently verifiable end-to-end),
  never horizontal layers.
- Keep each phase signable in one sitting — past ~8–10 semantic files (churn excluded), split on a natural seam into dependency-ordered slices, unless splitting loses end-to-end verifiability; then append `— atomic: <why>`.
- Multi-phase plans open with `Phase 0: Contracts` — the coordination surface
  between slices/streams (shared types, schemas, API shapes, migration
  sketches) as committable content, not prose.
- In a multi-phase plan, `Phase 1: Walking skeleton` follows Phase 0: the thinnest end-to-end path (`/code` stops after it for calibration).
- Phase 0 is `(risk: high)` and FROZEN at approval — mid-plan changes are stop-and-surface Plan Deviations, never silent edits.
- No parallel fan-out before the skeleton lands.
- Single-slice plans may fold contracts into Phase 1 (state so). Front-load only the inter-slice surface.
- A behaviorless phase (migration/infra-only — the one legitimate single-layer case) carries FULL verification in Automated Verification and states `Manual Verification: N/A (infra-only)` — an empty section is an authoring gap.
- Success Criteria are TESTABLE assertions — each specifies HOW to verify
  with the project's real commands (from project CLAUDE.md / package
  scripts), never generic placeholders.
- Each Automated Verification item takes one of three shapes:
  - One backticked command that starts with a program on PATH plus at least one argument, or with an executable file in the repo (`./check`, `scripts/check`). Write the command plainly, never wrapped in `sh -c` or `bash -c`: the shell hook blocks the wrapper, and `/code` refuses it. A check that needs a pipeline goes in an executable repo script.
  - `N/A` with the reason.
  - A `**CI-verified**:` or `Human-only:` tag for a check that runs in another place.
  - An `**Agent-run**:` tag for a check an agent runs locally that the plan check must not run (real-data timing that waits on an orchestrating session slot, a run against the live home):
    - `/code` never runs it.
    - An Agent-run item is run by the session or by `/close-branch`, which records its output.
    - A `done` verifier row for it needs non-empty evidence.
    - `/code`'s close needs an evidence text for its open box.
- An `rg`/`grep`/`git grep` item:
  - is a ban (exit 1, no match, holds it);
  - unless its text says it checks presence ("present", "exists", "contains", "finds"), where exit 0 passes;
  - ban wording ("no match", "absent", `! rg`) wins.
- A wrapped search such as `test -n "$(git grep ...)"` is judged by its exit code.
- A command must end by itself: never `tail -f`, `watch`, `sleep`, an editor or `claude`.
- A phase whose change leaves a repo check failing until a later phase lands writes one line per check in its section: ``Expected red: `<command>` until Phase <id>``.
  - `<command>` is the repo's CLAUDE.md `Quality check:` command or one of its `&&` steps, copied exactly.
  - `<id>` is a later phase in Phase Status.
  - The review's full check leaves that check out until Phase `<id>` is done.
  - The plan check refuses any other form.
- With a tracked glossary, `spec.md` has `## Domain Language`; a word ruling is ``Word ruling by <who> at <YYYY-MM-DD>: use `<word>`[, not `<retired>`[, `<retired>`...]][ in output]``. `plan_check.py` checks both.
- Each new unit's `## Reuse Map` line carries its search (architect-core Reuse Map); `plan_check.py` reruns it and fails a count that differs.
- Name every file a phase changes in a `**File**:` or `**Files**:` entry of its own section: a file only a later phase's entries name is closed to this phase's coders.
- Manual Verification items are DRIVEABLE scenarios — exact command, request,
  or interaction plus expected result. Items only a human can judge (visual
  polish, UX feel) must say so explicitly so they route to the human-only
  list.
- Every plan ends with the mandatory Close pass phase from
  `~/.claude/skills/_shared/closing-phases.md`, appended after the last feature
  phase and numbered continuously — in `## Phase Status` and as a full Phase section.

## Reading a plan

Rule: the `## Read the plan phase-scoped` section of `~/.claude/skills/coder-core/SKILL.md`.

## Template

Header links: whichever upstream artifacts exist. Do not invent links.

```markdown
# [Feature Name] Implementation Plan

**Ticket**: [path or key]
**Date**: YYYY-MM-DD
[optional upstream artifact links]

## Overview

[1-2 sentence summary]

## Phase Status

- [ ] Phase 0: Contracts — frozen at plan approval (risk: high)
- [ ] Phase 1: Walking skeleton — thinnest path through every Phase 0 contract (risk: low|high)
- [ ] Phase 2: [name] (risk: low|high)

- [ ] Phase N: Close pass — /close-branch review, full check and criteria through the review loop, recap (risk: high)

## Current State Analysis

[Brief]

## Desired End State

[Brief, with verification criteria]

## What We're NOT Doing

[Scope boundaries]

## Acceptance Criteria

<!-- Omit when the ticket has no behavioral criteria. Drafted by `spec-criteria` and signed off by the user after final, BEFORE any coder — never later, never by the satisfying agent. -->

The criteria live in `acceptance-criteria.md` beside the plan as prose with stable ids, written in `/eng-spec` Phase 6 step 17. Name the file here and nothing more — never restate the criteria, never copy their ids into code.

- **Criteria file**: `acceptance-criteria.md` beside the plan

A test covers an AC by its behavior, never by a marker: it asserts at the public boundary a user or caller reaches, never an internal function. **No mocks inside such a test.**

## Implementation Approach

[Strategy and key decisions]

## Phase 1: [Name]

### Overview

[What this phase accomplishes]

### Changes Required:

#### 1. [Component/File]

**File**: `path/to/file.ts`
**Changes**: [behavior, affected callers and required contracts or invariants. Show exact code only where requirements or cross-phase coordination depend on it.]

Separate tests to run unchanged from tests to add or change. Reuse coverage that catches the failure. For gaps meeting the Format rules, name the test file and observable result. Prefer existing fixtures over new machinery. Pin helper internals, syntax or wording only when contractual.

The coder must deliver all planned tests and assert the Success Criteria and acceptance criteria.

### Success Criteria

A phase that delivers an AC states the behavior in its own
words here — never the AC's id. The Close pass is what maps
criteria to tests.

#### Automated Verification:

- [ ] **Build-verified**: build succeeds with zero errors — `<project build cmd>`
- [ ] **Test-verified**: [a test the bar in Format rules allows] passes — `<project test cmd>`
- [ ] **Lint/type-verified**: no new errors — `<project lint/typecheck cmd>`

<!-- Only when this phase leaves a Quality check step failing until a later phase: -->
Expected red: `<Quality check step>` until Phase <later id>

#### Manual Verification:

- [ ] **Manual-verified**: [scenario] — "hit [endpoint/UI flow], confirm [expected behavior]"

---

[Same structure per remaining phase...]

## Testing Strategy

[Approach only.]

## Plan Deviations

<!-- Created on first deviation; absent until then. One dated entry per resolved PLAN-IMPACT (assumed → found, decision, owner). `/close-branch` reconciles against the plan AS AMENDED here. -->

## References

- [upstream artifact paths]
```
