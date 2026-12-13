---
type: "Change"
change_type: "fixed"
title: "Landing accepts a GitHub remote written with an SSH host alias"
description: "merge_gate.py and land_lane.py resolve an SSH config host alias in a remote URL and accept it when its real host is github.com."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T15:36:05-06:00"}
seq: 6
kind: "user-rule"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-10: let the landing check accept a remote whose SSH alias points to github.com"
proof: []
unmeasured: "One sighting: every lane landing in a checkout whose origin uses an SSH host alias stopped after the fail-closed PR host change."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`lane_pr.github_repo` first matches the canonical GitHub URL forms as before. When none match, it reads the host from an SSH-form URL, resolves it with `ssh -G`, and accepts the URL only when the resolved hostname is github.com. Any other host still fails closed.

## Evidence

Judgment: merge_gate refused `git@github.com-personal:bcorey85/dotfiles.git` as an unknown PR host.

## Result

The alias remote resolves to github.com/bcorey85/dotfiles; a gitlab.com remote still returns none. Merge-gate tests pass (95).

## Watch

None.

## Back-out

Revert the commit.
