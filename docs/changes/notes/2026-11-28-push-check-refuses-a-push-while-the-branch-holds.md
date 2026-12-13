---
type: "Change"
change_type: "fixed"
title: "Push check refuses a push while the branch holds an unruled phase ask"
description: "git push is denied while the checked-out branch, when it is what is pushed, holds a phase reviewer ask with no ruling, unless the open batch holds a user-only ask, which passes with a note."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T16:56:32-06:00"}
seq: 5
kind: "fix"
components: ["script/git-discipline-gate", "script/push-asks"]
evidence: ["census"]
watches: ["push-refuses-unruled-phase-asks"]
test: "tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_plain_ask_denies_push_until_ruled_also_when_the_tree_is_reviewed, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_batch_with_a_user_only_ask_passes_with_a_note_that_never_offers_by_user, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_asks_of_another_branch_pass_silently, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_of_another_branch_passes_with_an_ask_on_the_checked_out_branch, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_an_unplaced_push_is_not_checked_for_asks, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_quoted_folder_push_of_another_repo_passes_with_no_output_when_the_cwd_repo_holds_an_ask, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_gh_pr_create_is_not_checked_for_asks_on_a_reviewed_tree, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_detached_head_push_is_denied_by_an_ask_stored_with_the_placeholder_branch, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_of_a_branch_named_with_a_heads_prefix_is_denied_by_its_plain_name, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_after_a_switch_or_head_moving_checkout_in_the_same_folder_passes, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_after_a_switch_from_another_branch_passes, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_after_a_path_checkout_or_before_a_switch_or_in_another_folder_is_denied, tests/scripts/test_git_discipline_gate.py::PushUnruledAsksTest::test_a_push_of_the_checked_out_branch_in_any_spelling_is_denied, tests/scripts/test_git_discipline_gate.py::PushNotesOnlyTest::test_a_notes_only_push_passes_with_a_plain_ask_open_on_the_branch"
---

## Change

Rule 8 of the git discipline gate now denies a `git push` of the checked-out branch (a push with no refspec or a source of `HEAD`, `@` or that branch) while that branch holds a phase reviewer ask with no ruling. `gh pr create` is not checked for asks. Any other push form passes: another source, a deletion, a tag push, `--all`, `--branches`, `--mirror`, or a push whose folder the gate cannot place. A push after a `switch` or a HEAD-moving `checkout` earlier in the same command and folder also passes, since the branch at the hook is not the branch it sends; a path checkout (`git checkout -- <path>`, `git checkout <tree> -- <path>`, `git checkout -q <path>`, `--ours` or `--theirs`) and `git checkout HEAD` keep the check. The value word of an option the parsing owners cannot read is read as a remote or refspec, so such a push may be judged either way. The denial names `phase_asks.py list`, and the push passes once each ask is ruled. When the open batch holds a user-only ask, which a session cannot accept, the push passes with a note instead. Asks of another branch or repo pass silently, and a detached HEAD is judged by the placeholder branch the ask was stored under. The new `review/push_asks.py` holds the read; `may_reject_wanted` moved to `review/review_asks.py`; `branch_or_placeholder` and `tracks_path` were added to `lib/script_utils.py`. The "number (reason)" text of user-only asks has one owner, `ask_outcome_words.numbered_reasons`, and the gate picks a call's repo folder in one helper, `repo_folder_of_call`.

## Evidence

census

Home repo-branches with a push attempt while unruled asks stood: 5 of 49. Four of those five held user-only asks that a session cannot accept. With the user-only narrowing, 1 of 49 repo-branches is denied and none is stuck. By finding_id, the ruled share of phase asks was 0.66 while the commit gate refused unruled asks and 0.33 after the commit gate was removed and the push check that replaced it had no ask check.

## Result

A push with an unruled plain ask on its branch is denied and passes after the ruling. A batch with a user-only ask is never denied. The ruled share is not yet measured after this change.

## Watch

The watch `push-refuses-unruled-phase-asks` reads the ruled share of phase reviewer asks by finding_id, and starts on the merge date, 2026-11-28. The closed watch `phase-asks-need-a-ruling-before-the-commit` holds the earlier readings (0.36 before the commit gate, 0.66 with it, 0.33 after its removal). Baselines for the new watch: 5 of 49 repo-branches with a push attempt and unruled asks, 1 of 49 denied.

Reading 2026-12-11 (`push-refuses-unruled-phase-asks`): NO CHANGE — before median 0.24 (range 0.05-0.66, 6 bins), after 0.61 (113/185 phase-scope asks, 2026-11-28..12-10). Ruling: kept (the after share matches the 0.66 the commit gate reached and sits well above the 0.33 after its removal; NO CHANGE only because the before range holds that commit-gate bin).

## Back-out

Revert the change; the push check returns to the reviewed-tree comparison alone, and unruled asks no longer stop a push.
