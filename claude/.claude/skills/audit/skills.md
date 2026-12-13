# Lane: skills — toolkit vs usage telemetry

Monthly audit of `~/.claude/skills/`: find skills whose always-loaded description does not earn its cost.

## Inputs

1. **Telemetry**: the file `~/.claude/scripts/telemetry/append-jsonl-row --local-path review_scope` prints. `via` is `user` for a typed slash command, `model` for a Skill-tool call and `agent` for a `review-scope` row (read its header). Give each `via`'s newest `ts`; when a `via`'s newest row is over 7 days old, mark the usage flags that read it provisional. If the file is missing or empty, still run the static checks below.
2. **Inventory**: every `~/.claude/skills/*/SKILL.md` — name, description, body line count.

## Exempt list (never flag)

- `coder-core` — preloaded via agent `skills:` frontmatter; it can never appear in telemetry.
- `_shared/` files and lane files inside a skill dir (like this one) — not skills.
- `review`: count its typed (`via: user`) and Skill-tool (`via: model`) rows together; a review loop dispatched directly by `/code` or `/close-branch` writes no `review` row, so a low count is expected.

## Process (single pass, jq/awk — don't re-read the log per skill)

1. Build the inventory table: skill | description length | body lines.
2. From telemetry: invocation counts per skill for the last 30 and 90 days, split by `via`. Drop log entries that don't match any skill directory (built-in commands like `/clear`, `/model` land in the log too).
3. Flag, with thresholds. Judge cost vs. value, not raw counts: never flag a skill only for being niche.
   - **Untriggered ≥ 30 days** (with ≥ 30 days of telemetry history) → retire/merge candidate.
   - **Description > ~4 lines or body > 150 lines** on a low-use skill → trim candidate.
   - **Overlapping trigger domains** — two descriptions a reasonable router could confuse → merge or sharpen-description candidate.
   - **Built-in shadowing** — a custom skill whose job a harness built-in now covers.
4. Report (cap ~60 lines): usage table, then flags, each with a one-line recommended action (delete / merge into X / trim to Y / sharpen description). If telemetry history is thin (< 30 days), say so and mark usage-based flags provisional.
