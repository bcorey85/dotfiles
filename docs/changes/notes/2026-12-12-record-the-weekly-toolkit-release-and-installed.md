---
type: "Change"
change_type: "changed"
title: "Record the weekly toolkit release and installed revision on branch and review runs"
description: "Record which toolkit was installed when a branch recap or review run was logged, including whether it was exactly a weekly tag."
generated: {"by": "claude-code/gpt-6.3-astra", "at": "2026-12-12T20:02:06-06:00"}
seq: 51
kind: "procedure-rule"
components: ["script/append-jsonl-row"]
evidence: ["procedure run", "user ruling"]
watches: []
asked: "2026-12-12: Start weekly releases and version attribution before briefing agents on trials."
proof: ["2026-12-12: Ran the real append-jsonl-row in a disposable tagged Git checkout through a stowed ~/.claude link from a separate tagged app with Git environment overrides. Both row types recorded the toolkit tag and commit. A later merge kept the first-parent tag with exact=false; detached old tag, no tags, modified and missing toolkit and unrelated finding controls passed. Exercised the workflow step with a recording gh stub: one ref create on a new week, none on repeat or a moved tip."]
queue: "508"
---

## Change

`.github/workflows/toolkit-release.yml` tags the first successful dispatched script-tests master tip each UTC ISO week as `toolkit-YYYY-Www`. It never moves a tag or checks out code. No passing master build means no new release.

`claude/.claude/scripts/telemetry/append-jsonl-row` stamps branch recaps and review runs at append time. `toolkit_version` is the installed dotfiles commit, `toolkit_release` its first-parent weekly tag and `toolkit_release_exact` distinguishes the tag from subsequent revisions. Without a tag, the revision alone remains. A tracked change under `claude/.claude` or unavailable checkout leaves the fields null without dropping the row. This does not identify every file loaded earlier in a session.

## Evidence

87 focused tests passed. The Git walkthrough checked the writer and the workflow step separately. No work-side comparison yet.

## Result

Review and branch logs can distinguish exact releases, newer commits and unknown versions without inferring installation from a calendar date. No new hook, agent call or project configuration.

## Watch

Compare only observed outcomes by tier; keep missing or inconsistent version evidence out of comparisons.

## Back-out

Revert the writer and tagging workflow. Keep existing tags and historical rows intact.
