# Acceptance criteria

- **AC1** — A test repo with an untracked file that the upstream commit adds sees pull_keep_index exit nonzero with that file's path and a line saying whether it matches the upstream copy. (Phase 1)
- **AC2** — The solo route and the shared route both print it, and each blocking file has its own line. (Phase 1)
- **AC3** — The untracked files, the index and the local changes are as they are after a failed pull today, and a failed pull with no blocking untracked file prints today's stop. (Phase 1)
