---
type: "Change"
change_type: "changed"
title: "Concentration gate flags growing god files and Rust test-binary fan-out"
description: "Concentration gate flags growing god files, shared test-helper sinks, and standalone Rust integration binaries importing mod common."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T22:39:46-06:00"}
seq: 17
kind: "fix"
components: ["script/concentration"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_concentration.py::ConcentrationGateTest.test_growing_an_existing_file_past_the_godfile_limit_is_flagged"
---

## Change

`claude/.claude/scripts/code/concentration.py` now emits `GODFILE:` when a branch grows an existing source/test file past 800 lines (or a shared test-helper sink like `conftest.py`, `testUtils.ts`, or `tests/common/mod.rs` past 500 lines), and emits `TEST-FANOUT:` in Rust repos (`Cargo.toml` present) when a branch adds a new standalone `tests/<name>.rs` binary that imports `mod common;`. Four unit tests in `tests/scripts/test_concentration.py` cover both checks.

## Evidence

census

## Result

Appending to god files, shared test-helper sinks, or standalone Rust test binaries is surfaced mechanically at `/close-branch` instead of accreting silently.

## Watch

-

## Back-out

-
