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
asked: "2026-12-09: Keep formatting automatic at turn end and select the web formatter from the repository's configuration."
watches: []
test: "tests/scripts/test_format_changed.py::FormatChangedTest::test_biome_repo_uses_its_own_formatter_on_changed_files"
---

## Change

Use the nearest recognized formatter configuration for changed web files, preferring Biome, oxfmt, then Prettier when configs coexist in one directory. An installed binary alone does not opt the repo into formatting, and a missing Biome executable does not trigger a fallback.

If a nested `package.yaml` is the only candidate config in its directory, skip formatting rather than apply an ancestor's formatter. The hook does not parse YAML package manifests.

Linter selection and the review loop's formatter selection are unchanged.

## Evidence

test run

## Result

The Stop hook dispatches a changed TSX file to the local Biome and skips a locally installed Prettier in a repo with no formatter config. The format hook and shared formatter suites passed (112 tests).

The 112-test run predates the nested-config regressions. With those cases included, both suites passed (118 tests, no skips).

## Watch

-

## Back-out

Revert the formatter selection change in format_changed.py and format_files.py.
