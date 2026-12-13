---
type: "Change"
change_type: "changed"
title: "Shell word helpers move to their own modules"
description: "Shell word helpers now live in command_words, launched_command and git_subcommand_options, and the old shell modules re-export them."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-12T21:14:23-06:00"}
seq: 52
kind: "fix"
components: ["script/shell-parsers"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

The word-level helpers move out of the `shell_*` modules into `lib/command_words.py`, `lib/launched_command.py` and `lib/git_subcommand_options.py`. The old `shell_*` modules re-export them one way, so no importer breaks. `launched_command.placed_statements` and `command_words.pipefail_states` are new.

## Evidence

The tests for the moved functions keep their inputs and expected results. New tests cover command_words and git_subcommand_options.

## Result

Gate decisions are unchanged. The move adds no import cycle.

## Watch

-

## Back-out

Revert the new modules and the re-exports together.
