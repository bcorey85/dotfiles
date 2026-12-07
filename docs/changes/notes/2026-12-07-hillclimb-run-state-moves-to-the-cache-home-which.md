---
type: "Change"
change_type: "fixed"
title: "hillclimb run state moves to the cache home, which the agy sandbox writes"
description: "hillclimb_reads.py keeps run state under ${XDG_CACHE_HOME:-~/.cache}/hillclimb-reads for both harnesses, so an agy reader writes it with no write_file rule and the agy settings hold no home path."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:51:40-06:00"}
seq: 7
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["session"]
watches: []
test: ""
queue: "198"
---

## Change

`read_run_store.run_dir` builds the run folder from the new `script_utils.xdg_cache_home()` (`$XDG_CACHE_HOME`, or `~/.cache` when it is unset or relative) in place of `xdg_state_home()`. Claude Code and agy use the same path. Runs already under `~/.local/state/hillclimb-reads` stay there and are not moved. The agy settings drop both `write_file(.../.local/state/hillclimb-reads)` rules.

## Evidence

session: an `agy --sandbox` probe on Linux (2026-12-07) wrote to `/tmp` and `~/.cache`, and `~/.local/state` was a read-only file system.

## Result

On Linux the agy sandbox writes `~/.cache` with no rule. Not yet confirmed on macOS: a Mac agy hillclimb reader run is still open.

## Watch

-

## Back-out

Point `run_dir` back at `xdg_state_home()` and restore the agy `write_file` rule for that folder.
