---
type: "Change"
change_type: "changed"
title: "Quality-check cap keys a check by its words, so wrappers and redirections drop out"
description: "The quality-check cap builds its check key from the command's words, so a memory-capped run and the plain run share one key."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T19:30:55-06:00"}
seq: 32
kind: "fix"
components: ["script/quality-check-cap"]
evidence: ["test run"]
watches: []
test: "tests/scripts/test_quality_check_cap.py::test_a_memory_capped_run_and_the_plain_run_share_one_key"
---

## Change

`gates/quality_check_cap.py` drops the regex `normalize()` and `without_systemd_run()` and builds the check key with `first_command_words`, `peel_wrappers` and `check_key_text` (`bash_ast`, `command_after_wrappers` and `shlex.join`). Every wrapper, redirection and run of blanks drops out of the key, so a memory-capped run and the plain run of one check share one key. Risks: (1) run records written under the old key stop matching, so each check runs once more until the 2-day prune clears the old records; (2) the deny text shows the `shlex.join` spelling of the check, which can differ in quoting from what was typed.

## Evidence

test run

## Result

`tests/scripts/test_quality_check_cap.py` covers wrappers, redirects and spacing leaving the key unchanged, and a memory-capped run sharing the plain run's key.

## Watch

-

## Back-out

Revert `gates/quality_check_cap.py` and `tests/scripts/test_quality_check_cap.py` to the regex `normalize()` and `without_systemd_run()`.
