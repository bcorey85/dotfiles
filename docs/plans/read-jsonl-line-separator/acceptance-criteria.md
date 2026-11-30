# Acceptance criteria

- **AC1** — `read_jsonl` on a file with one row that holds a raw U+2028 returns that row, shown by a run on a real transcript that has one. (Phase 1)
- **AC2** — A torn last line and a non-object line are still skipped. (Phase 1)
- **AC3** — Every other JSON-lines reader in `claude/.claude/scripts/` that uses `splitlines()` is listed. (Phase 1)
