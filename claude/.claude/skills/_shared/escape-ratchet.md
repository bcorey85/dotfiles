# Guard follow-up (one guard per escape)

The guard decision offered after an escape is logged. It is an unlogged follow-up: no row carries it.

Consumers: `/review-findings`.

## The decision

Per escape: _cheapest structural guard that would have caught it?_ First applicable rung:

1. **`type`** — type / lint / schema change that makes the illegal state
   unrepresentable (e.g. token union turns `xxs` vs `2xs` into a compile error).
2. **`convention`** — one line where coders/reviewers already look (project CLAUDE.md).
3. **`gotcha`** — one dated line in the owning SKILL.md's `## Gotchas` (create if absent); for workflow defects, not code conventions.
4. **`rule`** — a calibration line in the relevant agent file. Weakest rung —
   use only when 1–3 are impossible.

**Plan-stage escapes take a different rung** (code matched spec; no reviewer could catch): rungs 1–4 mostly don't apply. Take:

5. **`check`** — one command where finalization already runs commands: a falsification-sweep line. FIRST rung for plan-stage, before `none`.

`none` is legal for one-offs — but a decision, not a default: reach it only after rejecting 1–4.

Propose the guard; once accepted, apply it (or ticket it for another repo).

## Batching

Several escapes one pass → group by `class`, ONE guard per group.

## ADR addendum

Defect tracing to an ADR decision → also append a dated `## Addenda` line (never touch sections above).
