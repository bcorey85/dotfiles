---
type: "Change"
change_type: "fixed"
title: "The push check passes a push whose commits change only notes paths"
description: "The push check passes a lone git push whose every commit changes only notes paths, and a denial of a push whose folder the gate could not read names the folder it judged."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T13:17:09-06:00"}
seq: 3
kind: "fix"
components: ["script/git-discipline-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_push_of_notes_only_commits_passes, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_code_commit_is_denied_with_the_unchanged_text, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_every_commit_is_judged_not_the_net_diff, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_file_under_a_folder_the_upstream_list_lacks_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_code_file_moved_into_a_notes_path_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_merge_commit_in_the_range_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_pushes_that_are_not_one_plain_branch_push_are_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_an_unplaced_push_is_denied_and_the_denial_names_the_folder_judged, tests/scripts/test_notes_paths.py::CommittedNotesListAtCommitTest::test_the_list_is_read_at_the_named_commit_and_head_by_default, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_the_fixture_state_is_changed, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_the_notes_list_is_read_at_the_commit_the_push_updates, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_push_that_commits_the_notes_list_file_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_push_of_nothing_new_is_denied, tests/scripts/test_notes_paths.py::CommittedNotesListAtCommitTest::test_a_bad_entry_error_names_the_commit, tests/scripts/test_notes_paths.py::CommittedNotesListAtCommitTest::test_an_unknown_commit_gives_no_entries, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_push_to_the_refs_heads_name_passes, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_detached_head_push_to_a_named_branch_passes, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_gitlink_bump_under_an_ignored_submodule_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_bad_list_upstream_leaves_only_docs_markdown_as_notes, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_gh_pr_create_keeps_the_whole_tree_check_with_notes_only_commits, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_an_unreadable_step_is_denied_and_named_on_stderr, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_push_all_is_denied_from_a_linked_worktree_of_notes_only_commits, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_push_with_no_colon_is_denied_when_config_can_remap_the_destination, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_git_failure_reading_the_range_gives_none, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_pushes_only_notes_refuses_all_and_forcing_forms, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_pushes_only_notes_refuses_a_moved_git_dir_or_work_tree, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_placed_denial_has_no_unplaced_note, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_git_failure_reading_the_list_answers_false, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_pushes_only_notes_refuses_config_set_through_the_environment"
---

## Change

The push check compared the whole HEAD tree with the trees a converged review recorded, so a branch rebased onto other sessions' code never matched and a push of a notes-only commit was denied. A lone `git push` of one plain branch now passes when every commit it adds changes only notes paths, read commit by commit against the list of notes paths at the commit the push updates. A denial of a push whose folder the gate could not read now says so, names the folder it judged and gives the `git -C <literal path> push <remote> <refspec>` form.

## Evidence

census

## Result

A push of notes-only commits passes in a worktree whose upstream holds unreviewed code. `notes_paths.read_notes_list` is the one read of the list, at HEAD or at the target commit, and the README names the push that passes. The owner list in `claude/.claude/scripts/CLAUDE.md` names `pushes_only_notes` and `read_notes_list`. A code commit, a code commit and its revert beside a notes commit, a moved code file, a merge commit, a widened notes list and any push that is not one plain branch push keep the whole-tree check.

## Watch

—

## Back-out

Revert the change; the push check returns to the whole-tree comparison alone.
