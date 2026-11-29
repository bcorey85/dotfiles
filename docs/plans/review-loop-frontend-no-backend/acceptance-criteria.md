# Acceptance criteria

- **AC1** — A diff of frontend files plus plan docs runs no backend suite: in a Django repo whose package.json sits in a subfolder, a change of a frontend file plus a `docs/plans` Markdown file discovers no Python part, and a plan doc at a path the repo's `.claude/notes-paths` lists does not widen the check to every part. (Phase 1)
- **AC2** — A brief can turn off a named gate: `--skip-gate full-check` on `review_launch.py` and `code_review_start.py` writes a `skip-gates:` header line, the loop runs no full-check command, the packet's full check reads `not run (skipped by the caller)`, and the loop still returns its packet. An unknown gate name fails loudly. (Phase 2)
- **AC3** — `bash tests/run.sh` passes.
