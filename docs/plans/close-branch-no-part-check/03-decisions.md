# Decisions — close-branch-no-part-check

- Compact plan in place of the architect run: one function in one script. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- The fix is in `check_discovery.py`, not in close-branch/SKILL.md: a script change has a test and needs no rule-meter run. Every caller of the discovered check, the review loop included, gets it. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- A root package part wins: a nested package adds commands only when the root package gives none, so a workspace root's own scripts are not run twice. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
- A package with nothing to run still reads as no-part, because it has no check to fall back to. Picked by the lane session fix/close-branch-no-part-check, 2026-11-29.
