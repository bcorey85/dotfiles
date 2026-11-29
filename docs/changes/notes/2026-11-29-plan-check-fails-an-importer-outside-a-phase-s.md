---
type: "Change"
change_type: "added"
title: "plan_check fails an importer outside a phase's file list"
description: "plan_check.py check fails a plan whose open, non-closing phase deletes, renames or re-signs a symbol that a file outside the phase's File entries, and outside every earlier phase's, imports in the plan's base tree."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-29T04:15:36-06:00"}
seq: 4
kind: "fix"
components: ["script/plan-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_importer_check.py::OutsideImporterTest::test_a_deleted_helper_still_imported_by_an_unlisted_file_fails_and_passes_once_listed"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A plan could delete or re-sign a function while a file it never listed still imported it, so the phase broke that file. The check now reads the symbols a phase deletes, renames or re-signs, keeps those declared in a file of the same File entry, and finds importers in the base tree with `git grep -w`. An importer is a file with a Python, TypeScript, JavaScript or Rust import statement that resolves to exactly one of the defining files. The check fails the plan, naming the line, the symbol and the importer, unless the phase or an earlier one lists the importer. The declared-name tables moved to `lib/declared_names.py`, and the statement reader is `lib/import_statements.py`.

## Evidence

Most tests of `test_plan_importer_check.py` run the command on real git repos with the plan uncommitted, so the base is HEAD; some commit the plan in the root commit. The symbol reader, the missing blob and the read that fails after a hit are tested in process, as are the import-statement and declared-name readers. They cover each import form of the three languages, and each false-hit class as an exit-0 case.

## Result

An unlisted importer exits 1 with one row; listing it in the phase or an earlier phase exits 0. An import that resolves to another file or to two files, a local copy, a wildcard import, `module.attr` use, a path call and a dynamic import exit 0. A file that does not parse, a missing blob or an unreadable base gives one not-read line.

## Watch

—

## Back-out

Revert the change; the plan check reads no importer.
