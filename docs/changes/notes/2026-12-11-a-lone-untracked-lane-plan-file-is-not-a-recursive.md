---
type: "Change"
change_type: "fixed"
title: "A lone untracked lane plan file is not a recursive delete"
description: "Removing the sole untracked file of a lane's own docs/plans folder is no longer denied as a recursive delete split into files."
generated: {"by": "pi/assistant", "at": "2026-12-11T10:53:28-06:00"}
seq: 3
kind: "fix"
components: ["script/git-discipline-gate"]
evidence: ["2026-12-07 lane close needed worktree remove --force over untracked docs/plans files; 2026-12-08 land blocked and the user handed an rm -r line"]
watches: []
test: "tests/scripts/test_directory_emptying_deletes.py::EmptiedDirectoriesTest.test_the_only_untracked_file_of_the_branch_own_plan_folder_empties_nothing"
queue: "287"
---

## Change

`claude/.claude/scripts/lib/directory_emptying_deletes.py` `emptied_directories` no longer reports a folder when the command names the folder's only entry, git does not track that entry, and the folder is the checked-out branch's own `docs/plans/<lane>/` (lane segment as the last segment of the branch name, as lane close already defines it). Every other emptying delete, tracked or untracked, in any other folder, still reports and Rule 9 in `git_discipline_gate.py` still denies it.

## Evidence

2026-12-07 lane close needed `worktree remove --force` over untracked `docs/plans/<branch>/` files; 2026-12-08 land blocked, user handed an `rm -r` line. A plain `rm` of the sole untracked plan file was denied as `rm_recursive_force` split into files because it empties the folder.

## Result

On the lane, `tests/parallel_tests.py test_directory_emptying_deletes.py` passes 35 tests (the new test builds a repo on branch `fix/test-lane` whose only plan file is untracked and expects no emptied folder; without the exemption the last-file-of-a-folder case reports it). `test_git_discipline_mutations.py` passes 51 tests. `tests/lint.sh` passes on the changed Python files.

## Watch

-

## Back-out

-
