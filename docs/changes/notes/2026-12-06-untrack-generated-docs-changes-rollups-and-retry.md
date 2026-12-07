---
type: "Change"
change_type: "changed"
title: "Untrack generated docs/changes rollups and retry transient 5xx in github_run"
description: "Stop tracking the 6 generated docs/changes/*.md rollup pages in git (validating notes only in hooks) and retry transient GitHub API 5xx/network errors in github_run.require_green_run."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T19:53:01-06:00"}
seq: 33
kind: "user-rule"
components: ["script/github-run", "script/land-lane"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: stop tracking generated docs/changes/*.md rollup pages in git and retry transient 5xx errors in github_run"
proof: []
unmeasured: "Eliminates docs/changes merge conflicts and transient 502 CI-poll failures when landing dotfiles lanes."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Untracked and gitignored the 6 generated `docs/changes/*.md` rollup pages (`index.md`, `what-worked.md`, `ruled-out.md`, `changelog.md`, `in-progress.md`, `fixes-by-script.md`); `docs/changes/notes/*.md` remains tracked and append-only.
- Removed the 6 `docs/changes/*.md` entries from `.gitattributes` and updated `.githooks/pre-commit` and `.githooks/pre-push` to run `build_changes.py --check --notes-only`.
- Updated `claude/.claude/scripts/lib/github_run.py` (`poll_kept_runs`, `is_transient_gh_error`) to retry up to 5 consecutive transient GitHub API 5xx / network errors during `require_green_run` instead of aborting a lane land.

## Evidence

Multiple lane lands failed on generated `docs/changes/index.md` and `changelog.md` merge conflicts and a transient HTTP 502 from `gh run list`. Approved by user on 2026-12-06.

## Result

Lanes no longer conflict on generated change-log rollups or fail `pre-push` on stale `index.md`, and transient 5xx responses from `gh run list` retry on the next poll instead of forcing a full CI rerun.

## Watch

None (user rule).

## Back-out

Revert the commit on `refactor/untrack-generated-changes` and rerun `python3 ~/agent-evals/bin/build_changes.py` to re-track the 6 generated rollup pages.
