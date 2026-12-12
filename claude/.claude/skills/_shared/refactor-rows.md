# Refactor finder rows

One plain Bash call per row; no `$HOME`, variable or `$(...)`; single-quote each path and each free-text value (`'desc=<one line>'`), and write no `'` inside it. A writer that refuses a row says why: fix that row and rerun only it. Check each value list against the writers' own vocabulary (`--help`) before writing it.

## Run row

The `Run row:` command the prep printed plus `lane=<eng-spec|code|other> n_findings=<n> result=<PASS|PASS_WITH_WARNINGS|NEEDS_CHANGES>`. Empty-handed is `n_findings=0 result=PASS`.

## Finding row

One per finder finding:

`~/.claude/skills/review/log-review-finding kind=finding lane=<lane> scope=<the run row's scope> iter=0 gate=<the run row's gate> disposition=<fix|ask|nit> class=<…> 'file=<path>' line=<n, 0 when none> actioned=<fixed|skipped_fp|deferred|ask|none> 'desc=<one line>' [level=<must-fix|should-fix|nit>] [rule_id=<pack>:<rule>]`

Add `level` and `rule_id` only when you graded the finding by `~/.claude/skills/_shared/severity-core.md`; otherwise omit both.

A `[plan-structure]` finding is `disposition=ask`; it is `actioned=fixed` only after a ruling and then adds `ask_decided_by=<user|session>`. The ruling row passes `finding_id=<id>` as the ask row printed it.

`class` is `duplication` for scope item 1, otherwise `smell`, always `complexity` in simplify mode.
