---
type: "Change"
change_type: "changed"
title: "Support bare-repo worktree layout in git-bare-clone, herdr-worktree, herdr-lane-resume, land_lane, and git_discipline_gate"
description: "Add git-bare-clone (clone or --convert into <project>/.bare + .git pointer + <default-branch>/) and teach herdr-worktree, herdr-lane-resume, land_lane.py, and git_calls.py to support bare-repo worktrees while keeping non-bare repos unchanged."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T14:33:00-06:00"}
seq: 10
origin: "user"
kind: "fix"
components: ["script/land-lane", "script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "568"
---

## Change

Added `scripts/.local/bin/git-bare-clone` to clone a repository (or `--convert` an existing clean checkout while preserving gitignored files) into `<dir>/.bare` + `.git` (`gitdir: ./.bare`) + `<dir>/<default-branch>/` with `remote.origin.fetch` configured. Updated `main-checkout.bash`, `herdr-worktree`, and `herdr-lane-resume` to accept bare-repo roots and place new worktrees at `<project>/<suffix>` (with label `<project>-<basename>`) instead of sibling `<project>-<suffix>` folders. Added `script_core.branch_worktree` so `land_lane.py` resolves and fast-forwards the base-branch worktree in a bare repo, and updated `git_calls.is_linked_git_folder` so a bare repo's `main`/`master` worktree stays protected as a main checkout by `git_discipline_gate.py`.

## Evidence

`tests/scripts/test_git_bare_clone.py`, `test_herdr_worktree.py`, `test_herdr_lane_resume.py`, `test_land_lane.py`, `test_git_discipline_gate.py`, and `bash tests/lint.sh` pass.

## Result

Worktrees for bare-layout repos live cleanly inside `~/dev/<PROJECT>/<worktree>` instead of polluting `~/dev/` with sibling folders, while existing non-bare checkouts continue to work unchanged.

## Watch

-

## Back-out

Revert the `#568` PR commit.
