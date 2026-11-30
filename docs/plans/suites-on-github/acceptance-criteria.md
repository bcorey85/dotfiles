# Acceptance criteria

- **AC1** — With one user-level setting on: a test shows the review loop starts no local full suite at any commit, base commit included. (Phase 1)
- **AC2** — With one user-level setting on: a test shows the push gate lets a lane push its own branch so that a CI run can exist before review, and still refuses it with the setting off. (Phase 1)
- **AC3** — lane-brief.md says which CI result counts, including for a docs-only push that starts no run. (Phase 2)
