---
type: "Change"
change_type: "fixed"
title: "Turn-end formatting follows the repository web formatter configuration"
description: "The turn-end hook uses the configured web formatter instead of defaulting to Prettier."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-09T19:30:48-06:00"}
seq: 7
kind: "fix"
components: ["script/format-changed"]
evidence: ["test run"]
watches: []
test: "tests/scripts/test_format_changed.py::test_biome_repo_uses_its_own_formatter_on_changed_files"
---

## Change

Use the nearest formatter configuration for changed web files. A Biome config selects Biome, an oxfmt or Prettier config selects that formatter, and an installed binary alone does not opt the repo into formatting. Skip a missing Biome executable rather than falling back to Prettier.

## Evidence

test run

## Result

The Stop hook dispatches a changed TSX file to the local Biome and skips a locally installed Prettier in a repo with no formatter config. The format hook and shared formatter suites passed (112 tests).

## Watch

-

## Back-out

Revert the formatter selection change in format_changed.py and format_files.py.
