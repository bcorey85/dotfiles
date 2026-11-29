---
type: "Change"
change_type: "fixed"
title: "Frontend-only diff with plan docs runs no backend check part"
description: "A frontend change whose kind has no part in the repo (a package.json in a subfolder) runs no guessed part, so no backend suite; a plan doc at a declared notes path no longer widens the check to every part."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-27T17:37:50-06:00"}
seq: 5
kind: "fix"
components: ["script/check-discovery"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_a_frontend_file_with_a_plan_doc_discovers_the_frontend_command_and_no_backend_command"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`code/check_discovery.py` `parts_to_run` takes the repo's declared notes paths (`.claude/notes-paths`, read through `notes_paths.reported_notes_list`) and skips them as it skips Markdown under docs/. A change whose paths are all source kinds with no matching part runs no guessed part; the repo's own test command still runs. A change of notes paths only still runs every part.

## Evidence

The test above covers a frontend file beside a plan doc. The neighbouring tests cover a declared notes path beside a frontend file, a change that touches no existing part, and the own test command running when no guessed part is touched.

## Result

A frontend-only diff with plan docs runs only the parts its source kinds match, and none when no part matches (the repo's own test command still runs).

## Watch

None: a test pins it.

## Back-out

`git revert` the commit.
