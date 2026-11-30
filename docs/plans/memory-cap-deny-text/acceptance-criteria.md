# Acceptance criteria

- **AC1** — The hook's example forms keep the test runner's exit code (for example set -o pipefail, or the runner's own exit printed after the tail). (Phase 1)
- **AC2** — A test under tests/scripts asserts every example command in the deny text exits non-zero when the runner fails. (Phase 1)
- **AC3** — What it lets the toolkit delete: nothing. (Phase 1)
