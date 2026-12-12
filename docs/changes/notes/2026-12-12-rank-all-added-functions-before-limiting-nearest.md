---
type: "Change"
change_type: "fixed"
title: "Rank all added functions before limiting nearest-helper suggestions"
description: "A strong helper match late in the diff can displace an earlier weak one without growing the 12-function report."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T17:32:24-06:00"}
seq: 47
kind: "fix"
components: ["script/refactor-flow", "agent/smell-reviewer"]
evidence: ["reproduction"]
watches: []
queue: "492"
asked: "2026-12-12: The user approved evaluating all eligible additions and limiting the report to the strongest candidates instead of searching only the first twelve by path."
---

## Change

`claude/.claude/skills/refactor/scripts/shape_clones.py` compares every eligible addition against the existing helpers. It counts shared token pairs using an in-memory lookup built once per report. It keeps the existing structural score and floor, but gives extra ranking weight to two or more shared operations, discounting tiny sets. Python and TypeScript contribute called names. `claude/.claude/skills/refactor/scripts/shape_rust_sql.py` supplies Rust calls, macros and qualified names. SQL still uses shape alone. The report shows up to three neighbors for each of the strongest twelve additions; the omitted count covers matching additions only. No change to the direct clone search, write reader, model dispatch or settings.

## Evidence

In seven selected local first-parent diffs, six target functions fell beyond the first twelve by path. Searching all additions with shape ranking alone still showed none of the selected pairs. On five diffs even the twelfth result had a perfect structural score, often on wrappers performing different work.

## Result

In the same seven development replays, five target pairs reached the bounded report with operation-aware ranking, versus none with the old report. This is not blind evidence or a claim of interchangeability. One recovered pair differs in filtering. Two still missed, including the original equivalent file-removal helpers. Catalog time alone went from 0.10–0.43 s to 0.11–1.95 s in single local runs (median 0.28 to 0.82 s). Independent review checked the optimized search against exhaustive comparison and verified a thirteenth stronger match displaced a weaker one. 187 focused tests passed.

## Watch

This changes the existing branch-prep catalog, not the reviewer's model or instructions. It does not reinstate the per-function checklist held on December 8.

Check large diffs for common API calls crowding out more useful matches. Multiple functions can share operations but implement different policies. A branch result does not demonstrate what was shown to a reviewer on a historical run.

## Back-out

Revert this change. No persistent index or configuration to remove.
