# Acceptance criteria

- **AC1** — close-branch runs a fallback check (or the frontend package's own tests) on the no-part result: in a Django repo whose only package.json sits in `frontend/`, the full check close-branch runs on a frontend-only change runs the frontend package's lint, type check and tests, not `not run (the change touches no part of the discovered check)`. (Phase 1)
- **AC2** — A test or script check fails before the change and passes after. (Phase 1)
- **AC3** — A change of docs or notes paths only discovers the same command as before the change. (Phase 1)
