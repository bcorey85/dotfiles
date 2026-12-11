---
type: "Change"
change_type: "fixed"
title: "The post-fix formatter runs web tools from the nearest folder that configures them"
description: "run_formatters groups web files, for lint and for format separately, by the nearest folder above each one that configures that kind of tool, so a repo whose eslint and prettier config live in frontend/ gets its autofix."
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

`format_files.web_root` walks up from each web file to the nearest folder that configures one of the asked tools (config file, package.json key or node_modules/.bin), else the repo root. `run_formatters` asks separately for the linters and the formatters, and runs each once per such folder, with that folder as cwd and paths relative to it. The tool binary is looked up in `node_modules/.bin` from that folder up to the repo root, so a hoisted install is found.

The check-mode `lint_problems` groups its web files the same way, except that only a config file or package.json key marks a folder: a folder that merely holds a linter binary does not hide a config above it.

## Evidence

work incident

## Result

Replay on a repo with `frontend/.prettierrc.json`, `frontend/eslint.config.mjs` and `frontend/package.json`: before, `frontend/src/a.ts` was left as is; after, prettier rewrote it with the frontend config.

## Watch

-

## Back-out

Revert the commit.
