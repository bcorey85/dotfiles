# Acceptance criteria

The ticket's `## Done when` list is the contract, word for word. These lines name where each item is checked.

- **AC1** — `agents/code-reviewer.md` holds the four-line bar in place of the "however rare the path" sentence. A finding that misses one line is left out, zero findings is a valid report, and CI, build and test failures pass the bar. (Phase 1)
- **AC2** — Rule-meter arms on a plant with one likely bug and one rare one: the new line drops the rare one and keeps the likely one, against the old line. (Phase 1)
- **AC3** — The change file, the rule anchor row and the opencode port are updated on this branch. (Phase 2)
- **AC4** — A replay of the 2026-11-02 known-bug set counts which known bugs the bar drops, and the user sees the list before the change goes to master. (Phase 3)
