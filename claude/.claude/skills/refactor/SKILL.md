---
name: refactor
description: 'Smart refactorer — specialist finds, coders fix, `/review` gates. Four modes, by args: branch audit (default, sweeps the branch diff), targeted ("refactor X"), `audit <dir|module>` (pre-existing DRY violations and pattern drift, report-only), `simplify <dir|module>` (what a module could DELETE if reshaped, via complexity-reviewer). Use for "refactor X", "clean up X", "second pass", end-of-branch cleanup, "DRY audit of <module>", "simplify X / this is too complex".'
allowed-tools: [Agent, Bash, Read, Glob, Grep, Skill]
---

# Refactor

Specialist agents find; coders fix; `/review` gates. Two finders:

- `smell-reviewer` — **what repeats or sits wrong** (duplication, placement, naming, dead weight, cohesion). Bound: a diff. Modes 3, 4, 6.
- `complexity-reviewer` — **what need not exist** (branching a data model collapses, indirection with one implementation, configurability nothing configures, guards a boundary kills, values with several owners). Bound: a whole module, or with `--diff` the added lines the prompt lists. Mode 7.

## Never modify a test to make a refactor pass

**Never edit, weaken, or delete a test to pass.** Blocked without a test change → **stop and alert the user**. Verbatim test moves (no assertion changes) are safe.

## Modifiers

- `+fast` / `+deep` — semantics defined in `~/.claude/skills/_shared/modifiers.md` (read it when either is present). `+fast` applies to the finder dispatch too (`model: "haiku"`). Never `+fast` in simplify.

## Script

`python3 ~/.claude/skills/refactor/scripts/refactor_flow.py <verb>`. Each verb prints its report and ends with a `NEXT:` line (what you still do) or a `STOP:` line (say why and stop; a repository with no commits ends in `STOP:` too). Exit 1 = a bad argument or a git failure: report it.

## Instructions

1. **Check for modifiers**: `+fast` → `model: "haiku"`. Strip modifiers from subagent prompts.

   **Ruled asks**: when the invoking message lists asks already ruled in this run, drop every finding that matches one, never undo its outcome, and pass the list to each reviewer you dispatch.

2. **Determine the mode** — first match wins, reading the argument from `## Code to refactor` below:
   - Starts with `simplify`, or names a target plus a complexity complaint ("this is too complex", "reduce the complexity in X", "why is this so convoluted") → **Simplify mode** (step 7). Bare `simplify` with no target: list top-level source dirs and ask — never the whole repo in one dispatch.
   - Starts with `audit` → **Audit mode** (step 6). Bare `audit` with no target: list top-level source dirs and ask — never the whole repo in one dispatch.
   - Empty or generic ("cleanup", "final pass", "second pass", "the branch") → **Branch audit mode** (step 3).
   - Otherwise → **Targeted mode** (step 4).

3. **Branch audit (default)**: target = entire branch diff. Do NOT ask focus, do NOT read changed files.

   Unless already read this task or blinded, run `python3 ~/.claude/scripts/tools/toolkit_brief.py` alongside branch prep. Keep weekly notes to yourself. Continue on empty output or error.

   a. Run `python3 ~/.claude/skills/refactor/scripts/refactor_flow.py branch-prep`. It prints a `Run row:` command, the base it chose (the `branch-base` helper picks it; pass `--base REF` to override), the mechanical-sweep matches, a one-line count of the jscpd clone pairs (markdown and text pairs left out) that have a site on a changed line (work tree only; a note says when detection is skipped or fails), a one-line count of the renamed-copy pairs (same body once names, attribute names and literals are stripped) and near-match pairs (a few tokens apart) between each changed Python, TypeScript, Rust function or SQL CTE and every function/CTE in the repo (a note says when TypeScript is not read), and the finder prompt with the changed-file list: committed, uncommitted and untracked changes against the merge base (deleted, renamed, binary and untracked files marked), followed by those pairs, the shape pairs, and each added function's nearest other functions. `STOP:` when the branch diff, the uncommitted changes and the untracked files are all empty, a base with no shared history, or no base found.

   b. **Finder dispatch**: ONE `smell-reviewer` (pinned; omit `model` unless `+fast`) with the prompt the script printed. Every finding must carry `file:line` (and the sibling/prior-art `file:line` for duplication).

   c. Keep the finder’s `HELPER TRIAL:` line outside the work list and findings. Relay it if stopping here, even on an empty list. Otherwise save it for step 5.

   **Work list** = finder findings + the sweep matches; present as a statement, not a question. `[design-decision]` and every `### Ask` finding → user, never coder list. Log a `[plan-structure]` ask per `~/.claude/skills/_shared/refactor-rows.md`; step 5 logs only its ruling row: `actioned=fixed ask_decided_by=<user|session>` with the `finding_id` the ask row printed (`refactor-rows.md`). Nothing found → say so, log the run row empty-handed, and stop.

4. **Targeted mode** — when the argument names specific code or a specific goal:
   - Read the referenced files; name the goal (structure, readability, perf, maintainability, pattern alignment)
   - **Ask the deletion question before the extraction question**: a different data model, moved decision, or stronger invariant making the complexity unnecessary (boundary checks, unrepresentable illegal states, one canonical owner).
   - **Every change must earn its keep**: state what it deletes or what bug class it kills. Shape-only moves aren't worth the diff — drop them. Redesign (not refactor) → `/eng-spec`.

5. **Dispatch the coder** (branch-audit and targeted modes only — audit mode never dispatches coders):

   Dispatch a single `coder` for the whole work list — never split it by layer.

   For the coder:
   - Pass the work list (with file paths per finding) or the targeted refactoring description, plus any context you gathered
   - **Pass the test rule verbatim** (never modify/weaken/delete a test; blocked → stop and report; verbatim moves fine)
   - Needs redesign → report back, recommend `/eng-spec`

   **After coders complete**, summarize: what, why, structural changes, concerns. Save any `HELPER TRIAL:` lines with the finder’s. On an earlier stop, relay the distinct observations once yourself.

   **Test audit (conditional)**: dispatch `test-reviewer` (pinned; omit `model`) when the refactor could change test guarantees (moved/split/merged logic, behavior-adjacent paths, touched test files, coder uncertainty). SKIP for purely mechanical refactors with green checks. Weakened/altered tests flagged → test-rule violation: stop, alert the user.

   **Log.** Read `~/.claude/skills/_shared/refactor-rows.md`. Run the run row the prep printed and one finding row per finder finding; `lane` from conversation or planning artifacts; targeted mode has no finder and logs nothing.

   **Auto-dispatch review**: tell the user you're auto-dispatching `/review`, then Skill-invoke `/review` with the saved `HELPER TRIAL:` lines before a separate `handoff:` block holding `tests-run:` (the test command and result from the coder report) and `flagged:` (the coder's concerns, or `none`).

6. **Audit mode — global DRY / pattern sweep of pre-existing code. Report-only: no coders, no `/review`, no code changes.**

   a. Run `python3 ~/.claude/skills/refactor/scripts/refactor_flow.py audit-prep <target-dir>`. It runs jscpd (or prints "no mechanical detection — agent prior-art search only", or the `jscpd output did not parse` note) and prints the finder prompt, with the candidate clone pairs when there are any.

   b. **Judgment dispatch**: ONE `smell-reviewer` (omit `model` unless `+fast`) with the printed prompt.

   c. **Report the work list.** For each surviving finding: the sites, the proposed consolidation, and its route — small single-module extraction → a follow-up **targeted `/refactor`** invocation; `[design-decision]` / cross-module / public-contract → **`/eng-spec`**.

   d. Log the run row `audit-prep` printed and one finding row per finding (`~/.claude/skills/_shared/refactor-rows.md`).

7. **Simplify mode — what could be DELETED if this module were shaped differently.** Fixes are opt-in per finding, never wholesale.

   a. Run `python3 ~/.claude/skills/refactor/scripts/refactor_flow.py simplify-prep <target...>`. It expands the target to its tracked and untracked (not ignored) files, drops test, index, style and generated files, and over 25 source files splits along module folders and runs slice 1 (it STOPs when no source file is left, or with `--diff` when no file of the target has an added line or the base shares no history with HEAD) — tell the user which slice runs and its modules (`--slice N` for the others). When the user asks to simplify only the lines a branch or PR changed, add `--diff BASE`: the prompt then lists each file of the slice that has an added line, with those lines, and bounds findings to them; use the printed prompt as is, never hand-write a bound.

   b. **Do NOT read the files yourself.**

   c. **Finder dispatch**: ONE `complexity-reviewer` (pinned; omit `model`) with the printed prompt. Add any project constraint you already know that makes a shape mandatory (a required layer, a framework seam, a public contract).

   d. **Triage before offering**: drop oracle-failures, under-floor, and irreducible-complexity collapses. `[design-decision]` (contracts, cross-module, migrations, test-assertion changes) → user, never a coder list.

   e. **Present survivors for the user to choose** (sites, quantified disappearance, enabling change, cost). Nothing found → say so, log the run row empty-handed, and stop. The user picks none → log the run row and every finder finding anyway (declined survivors `actioned=none`, triage drops `actioned=skipped_fp`), and stop. Empty-handed means the finder returned nothing.

   f. **Dispatch chosen findings** via step 5 with two changes: test audit **mandatory**; after the coder and test audit, before `/review`, run the `Growth check` command `simplify-prep` printed. On `STOP:` tell the user the files and counts and do not call the pass a collapse pass until they rule. No growth command printed (no base) → skip it.

## Code to refactor

$ARGUMENTS
