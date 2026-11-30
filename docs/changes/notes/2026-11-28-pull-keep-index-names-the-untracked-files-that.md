---
type: "Change"
change_type: "fixed"
title: "pull_keep_index names the untracked files that block a failed pull"
description: "A failed pull or failed shared fast-forward now lists each untracked, not ignored file the incoming commit adds, with whether it matches the upstream copy."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T19:10:38-06:00"}
seq: 5
kind: "fix"
components: ["script/pull-keep-index"]
evidence: ["tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_pull_lists_each_untracked_file_the_upstream_adds_with_its_verdict"]
watches: []
test: "tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_pull_lists_each_untracked_file_the_upstream_adds_with_its_verdict; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_pull_of_a_diverged_branch_lists_the_untracked_files_too; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_shared_fast_forward_lists_the_untracked_files_and_keeps_the_dirty_file; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_blocking_path_with_a_space_and_a_non_ascii_letter_is_printed_unquoted; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_pull_with_another_cause_prints_the_stop_with_no_untracked_list; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_targeted_pull_of_a_branch_with_no_upstream_setting_lists_the_untracked_file; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_an_untracked_file_the_upstream_does_not_add_is_not_listed; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_an_ignored_file_the_upstream_adds_is_not_listed; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_detached_head_failure_does_not_blame_untracked_files; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_matching_file_is_reported_as_matching_with_auto_refresh_off; tests/scripts/test_pull_keep_index.py::BlockingFilesTextTest::test_a_failed_scratch_index_diff_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::BlockingFilesTextTest::test_a_failed_diff_paths_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::BlockingFilesTextTest::test_a_failed_untracked_listing_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::BlockingFilesTextTest::test_a_commit_that_does_not_resolve_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_required_filter_that_fails_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_required_filter_on_an_unrelated_tracked_file_does_not_hide_the_list; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_an_unreadable_blocking_file_lists_no_blocking_files; tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_an_ignore_edit_that_the_put_back_restores_does_not_hide_the_list; tests/scripts/test_pull_keep_index.py::BlockingFilesTextTest::test_a_blocking_file_with_nothing_failing_is_listed"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A failed pull ended on "git pull failed" with no path. The stop now adds one line per untracked, not ignored file that the incoming commit adds, each saying whether it matches or differs from the upstream copy. The shared route does the same after a failed fast-forward. Nothing is moved or deleted. File names go to git in the bytes git gave them.

## Evidence

The nineteen tests named in `test`.

## Result

The user sees which local file blocks the pull and whether it can be deleted without losing work.

## Watch

—

## Back-out

Revert the change to `pull_keep_index.py`.
