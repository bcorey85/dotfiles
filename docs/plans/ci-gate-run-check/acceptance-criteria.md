# Acceptance criteria

- **AC1** — A named run counts as satisfied only when GitHub reports it completed, successful and on the reviewed head sha; any other state, and a run that cannot be read, writes an unsatisfied row that says why. (Phase 1)
- **AC2** — Tests cover a green run on the sha, a green run on another sha, a pending run, a red run and an unreadable run. (Phase 1)
