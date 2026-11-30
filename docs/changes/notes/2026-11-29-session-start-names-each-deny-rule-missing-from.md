---
type: "Change"
change_type: "added"
title: "Session start names each deny rule missing from the live settings"
description: "A deny rule that git tracks in the dotfiles settings and the live settings file lacks is named in the session at its start."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T08:17:51-06:00"}
seq: 6
kind: "fix"
components: ["script/deny-rule-check"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_deny_rule_check.py::ReportTest::test_a_removed_rule_is_reported_by_name_and_no_other_rule_is; tests/scripts/test_deny_rule_check.py::ReportTest::test_an_unchanged_file_reports_nothing; tests/scripts/test_deny_rule_check.py::CalibrationGuardWiringTest::test_the_missing_rule_prints_and_the_exit_code_is_zero"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

New `gates/deny_rule_check.py`, run by the SessionStart hook `gates/calibration_guard.py`. It compares the `permissions.deny` list of the live `settings.json` with the `settings.json` git holds at HEAD and at the merge base of HEAD and `origin/master`.

## Evidence

A 2026-11 paper shows that a permission-prompt answer can remove a deny rule. Nothing compared the live lists with the tracked ones.

## Result

Each missing rule is printed by name into the session. A rule moved to `settings.local.json` is named too: that file applies to one project only, so it is not read. A matching file, an added rule and a folder that is no clone print nothing. The check reads only, uses no network, and fails open. The report says the rule can come from HEAD or the merge base. The check loads only for a report, so `--live` prints nothing even when the check cannot load. The list-of-strings test is `script_utils.is_string_list`. A live file that cannot be read as settings is named: the report says the check counted none of its rules and lists every tracked rule, without saying the file lacks them. The config folder comes from a new `session_registry.config_dir`, the parent of the sessions folder, so the home folder lookup still names a data folder.

## Watch

None: the tests are the check.

## Back-out

`git revert` the commit.
