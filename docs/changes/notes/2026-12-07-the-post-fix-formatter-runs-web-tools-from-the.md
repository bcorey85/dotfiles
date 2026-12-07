---
type: "Change"
change_type: "fixed"
title: "The post-fix formatter runs web tools from the nearest folder that configures them"
description: "run_formatters groups web files by the nearest folder above each one that configures a web tool, so a repo whose eslint and prettier config live in frontend/ gets its autofix."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:55:30-06:00"}
seq: 23
kind: "fix"
components: ["script/format-files"]
evidence: ["work incident"]
watches: []
test: ""
queue: "250"
---

## Change

`format_files.web_root` walks up from each web file to the nearest folder that configures a web tool (config file or package.json key), else the repo root; `run_formatters` runs the web linter and formatter once per such folder, with that folder as cwd and paths relative to it.

## Evidence

work incident

## Result

Replay on a repo with `frontend/.prettierrc.json`, `frontend/eslint.config.mjs` and `frontend/package.json`: before, `frontend/src/a.ts` was left as is; after, prettier rewrote it with the frontend config.

## Watch

-

## Back-out

Revert the commit.
