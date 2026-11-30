# The git gate tells a coder to discard edits with a checkout that also drops earlier uncommitted work

Source: ~/agent-evals/queue/the-git-gate-tells-a-coder-to-discard-edits-with-a.md

## The git gate tells a coder to discard edits with a checkout that also drops earlier uncommitted work
## Context
2026-11-29, agent-evals-bench-shared-fix: the class-closure fix coder of a review loop backed out its edit to two files with `git checkout <files>`. The gate denied it as an index write, and its deny text (`CODER_INDEX_DENIED`) says "To discard worktree edits, run `git restore <paths>` or `git checkout -- <paths>`". The coder ran that form. It put both files at HEAD, so the uncommitted work the run had written there earlier was lost too. The lane rebuilt it from the loop's saved diff. In a review loop the work under review is uncommitted, so the form drops other calls' lines on any run where a coder backs out an edit. One sighting; triaged under rule 1 (loses work).

## Done when
- `CODER_INDEX_DENIED` no longer names `git restore` or `git checkout -- <paths>`: it says to undo your own edit with Edit.
- A coder's `git restore <paths>` or `git checkout -- <paths>` (worktree form, also `git restore --worktree`) on a file with uncommitted changes is denied, with the same way out. A clean file passes. The main session is unchanged.
- A test runs each form from a coder on a dirty file and sees the deny, and fails on the gate as it was.
- Lets the toolkit delete: the discard sentence in the deny text.

## Comments

none
