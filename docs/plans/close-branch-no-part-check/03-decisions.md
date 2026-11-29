# Decisions — close-branch-no-part-check

- Compact plan in place of the architect run: one function in one script. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- The fix is in `check_discovery.py`, not in close-branch/SKILL.md: a script change has a test and needs no rule-meter run. Every caller of the discovered check, the review loop included, gets it. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- A root package part wins: a nested package adds commands only when the root package gives none, so a workspace root's own scripts are not run twice. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- A package with nothing to run still reads as no-part, because it has no check to fall back to. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- Branch review ask, taken: an npm package's binary in a subfolder runs in a subshell that changes into the folder, so an npm package with tools and no scripts gets a check. `check_scope` reads the step as `whole`. This replaces the plan's item 4 limit; the no-part result above now covers only a package that names no script and no tool. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- Branch review fix, taken: `nested_package_manager` moves to `gate_commands.py` and the phase gate uses it, so the gate and the full check run one manager. /code had rejected it as out of plan scope; the branch added the second copy, so the branch removes it. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
