# Pack: smell
## Scope
The shape of the change: duplication, reimplemented helpers, layer and helper placement, cohesion, naming, dead
weight. Unasked files go to `code`. Hand-offs: whether a defensive branch is correct, and any security, query or
I/O cost, go to `code`. Test fluff goes to `test`. When copies that already diverged change the program's output,
the wrong output goes to `code` (core:M3), and the copy stays here.
## max_level
should-fix. A shape problem costs the next change, not this merge.
## evidence_gate
A reference count from LSP or `rg` for every dead-code claim. The `file:line` of the existing helper or sibling copy
for every duplication claim. No count and no citation means no finding.
## rules
- smell:S1 Must-stay-in-sync copies: one decision (a formula, sentinel, user-visible string, threshold or format)
  sits at two sites that already disagree, or at three or more sites; or a block of 8 lines or more is copied.
- smell:S2 The diff writes again what an existing helper already does. The finding names the helper's `file:line`.
- smell:S3 Dead weight with zero references outside tests: an export, a param, a branch, an import, or a
  sub-expression that cannot change the result; a guard with a named reason it can never fire. That reason must cite the called code's contract (`file:line`) showing the call does not need the guard, and a transaction, lock or permission check around a call into code that requires one is not S3.
- smell:S4 Misplaced logic, where the fix is a mechanical move: business logic in a handler or component; a
  plain-value helper inside a feature module; or one new function doing several jobs.
- smell:S5 A new name misleads about what the thing does, or breaks the vocabulary of its siblings.
- smell:S6 A comment the diff adds that a busy engineer new to the code would not need, or a doc block that
  catalogs callers, test names, timings or refusals.
- smell:N Naming that hides nothing, and a consolidation that would change a public contract (route it as `ask`).
## drop_floor
Never graded: code that only looks similar; a smell in code outside the dispatched bound (except in an audit of
existing code); an extraction asked for in a short script or in test setup.
## tags
`[smell] fix` = should-fix, `[smell] nit` = nit, `[smell] ask` keeps the level of the defect it asks about. This pack never
emits `[blocker]`.
