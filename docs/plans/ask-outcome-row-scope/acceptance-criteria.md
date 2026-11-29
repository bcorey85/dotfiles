# Acceptance criteria

- **AC1** — An outcome row logged for a phase ask is written with scope `phase` and the ask's lane, gate and phase, also when the run that rules it has another scope and lane. (Phase 1)
- **AC2** — A review run row is written with a pass kind that tells a review round from each post-cap read. (Phase 1)
- **AC3** — A test in tests/scripts shows an outcome row logged for a phase ask written with scope phase, the ask's lane, gate and phase, and a review run row written with review_round (or a pass kind for post-cap passes); both fail before and pass after.
- **AC4** — An ask with no recorded identity (an older packet or stop row) logs its outcome as before; no old row is rewritten. (Phase 1)
- **AC5** — the script-tests CI run whose headSha is the pushed hash concludes success.
