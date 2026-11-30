# Acceptance Criteria — git-gate-coder-rule-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — `CODER_INDEX_DENIED` no longer names `git restore` or `git checkout -- <paths>`: it says to undo your own edit with Edit.
- **AC2** — A coder's `git restore <paths>` or `git checkout -- <paths>` (worktree form, also `git restore --worktree`) on a file with uncommitted changes is denied, with the same way out. A clean file passes. The main session is unchanged.
- **AC3** — A test runs each form from a coder on a dirty file and sees the deny, and fails on the gate as it was.
- **AC4** — Lets the toolkit delete: the discard sentence in the deny text.
- **AC5** — A coder's other ways to overwrite a dirty file from the index (a restore from a named tree, a checkout that merges, takes a side or patches, and a bare `git checkout <path>`) are denied the same way, and the deny names the file.
- **AC6** — A coder's discard of a file whose only change is staged, of an untracked name, or of a file deleted from the work tree is allowed.
- **AC7** — A coder's branch switch, branch creation or detach that names no dirty file is allowed, in a folder the gate can read; in any other folder the deny names `git -C <dir> ...`, and that form is allowed.
- **AC8** — Every coder type is held to the discard deny, in a linked worktree as in the main checkout; the main session and non-coder agents may still discard.
- **AC9** — When the gate cannot tell which folder a coder's discard runs in, or git cannot list the changes of the named paths, the discard is denied and the message names that cause.
- **AC10** — A coder's index write (`restore --staged`, `checkout <tree> -- <file>`) still gets the index-write message, not the discard message.

The forms listed as left out in `03-decisions.md` `## Direction & Constraints` are outside AC2, AC5 and AC9 (agent-evals-06, 2026-11-29).

## Manual only

(none)
