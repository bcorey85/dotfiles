---
type: "Change"
change_type: "fixed"
title: "Find short near-copy calculations alongside jscpd"
description: "Branch prep and the opt-in reader flag short calculations with renamed inputs and small boundary, default, arithmetic or guard differences."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T16:48:02-06:00"}
seq: 46
kind: "fix"
components: ["script/helper-hints", "script/shape-clones"]
evidence: ["reproduction"]
watches: []
queue: "485"
---

## Change

`claude/.claude/skills/refactor/scripts/shape_clones.py` compares short Python and TypeScript calculations even below the ordinary 16-token floor. It checks normalized shapes with a single edit or a small added operation or conditional guard, not an unrestricted edit budget. The ordinary branch comparison and jscpd still run. `claude/.claude/skills/refactor/scripts/helper_hints.py` uses the same check for new helpers. It remains opt-in. Both reports caution that similar shapes need a behavior check.

## Evidence

The user reports repeated near-copy misses despite running jscpd. In an isolated Git fixture, pinned jscpd 5.4.3 at the toolkit branch settings reported no pairs. Previous branch prep listed three direct pairs and the reader suggested none. The fixture has ten constructed calculation pairs: two boundary cases, a changed default, an extra subtraction and a conditional fallback, each in Python and TS. The snippets are deliberately short, not work code or a representative sample.

## Result

Branch prep and the reader each flagged all ten intended pairs. Two unrelated accessors and one JSX control stayed silent. Before and after, all-pairs scans of 181 and 85 named TS functions in two local apps agreed, as did the 46 suggestions from their public-helper scans. The 397-by-1677 Python tool/library replay stayed silent. Seven-call medians on the earlier TS Write/Edit probes were about 100 ms each. These are tuning checks, not measured changes in reuse. Independent review caught JSX noise and missed guards, then verified both fixes. Full lint and 187 focused tests passed.

## Watch

The matcher strips literals and names. A pair can indicate a shared pattern with deliberately different behavior. Do not automatically replace either side. Larger rewrites, simple accessors and many single-operator expressions remain outside the added comparison.

## Back-out

Revert this change. No configuration or index to remove.
