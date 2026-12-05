---
type: "Change"
change_type: "added"
title: "Shape clones covers Rust functions and SQL CTEs"
description: "shape_clones now extracts normalized Rust fn bodies and SQL WITH CTE blocks alongside Python and TypeScript."
generated: {"by": "antigravity/gemini-3-pro", "at": "2026-12-04T23:07:47-06:00"}
seq: 20
kind: "user-rule"
components: ["skill/refactor"]
evidence: ["user rule", "tests"]
watches: []
asked: "2026-12-04: add Rust fn and SQL WITH CTE clone hashing to refactor shape clones"
---

## Change

Added `shape_rust_sql.py` (pure-stdlib Rust `fn` and SQL `WITH <cte> AS (...)` scanners and normalizers) and wired it into `shape_clones.read_functions`, updating `skills/refactor/SKILL.md` and `docs/rule-anchors.md`.

## Evidence

User request plus unit tests in `tests/scripts/test_shape_clones.py` (`RustShapeTest`, `SqlCteShapeTest`) covering renamed copies, near matches, comments/raw strings/lifetimes, trait declarations, multi-CTE `WITH` clauses, and nearest-helper catalog listings.

## Result

`/refactor branch-prep` and `/review` nearest-helper catalogs now surface renamed copies and near matches on Rust functions and SQL CTEs without external parser grammars.

## Watch

-

## Back-out

Revert the commit removing `shape_rust_sql.py` and the `read_functions` calls in `shape_clones.py`.
