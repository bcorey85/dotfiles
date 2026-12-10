---
type: "Change"
change_type: "changed"
title: "Land linked issue PRs automatically after checks pass"
description: "Landing verifies the active issue claim and tested PR head, then follows the repository's approved merge path."
generated: {"by": "pi/assistant", "at": "2026-12-10T07:53:04-06:00"}
seq: 4
kind: "user-rule"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["command replay"]
watches: []
asked: "2026-12-10: Merge the same regular PR automatically when the issue work passes checks, keep dotfiles on native GitHub merges, and use the tested indirect path on private agent-evals without a paid upgrade."
---

## Change

`land_lane` and `merge_gate` validate the regular PR and its active issue claim before checking and publishing the current head. At introduction, the gate required protected GitHub repositories to enforce PRs and strict status checks with no ruleset bypass. See [Automatic landing honors the repository CI rules](2026-12-10-automatic-landing-honors-the-repository-ci-rules.md) for the current requirements. The command calls GitHub's merge API with the tested head. The one approved indirect path is the private agent-evals repository, where it publishes only the tested commit with a non-force update. Ordinary PRs require exact-head GitHub CI; the existing local-test path is accepted only with a verified hotfix claim.

The command reports a publication it cannot yet confirm and leaves the PR branch intact. It attempts cleanup only after the same PR is confirmed merged and conditionally deletes only the merged head. A concurrent PR head update in the indirect path cannot publish untested code; it can leave the PR open.

## Evidence

The exact-commit indirect path was observed when agent-evals PR 402 was marked merged at its tested head. Native GitHub rules enforced the merge of dotfiles PR 20. The new combined command was verified with a real local Git remote and stubbed GitHub responses.

## Result

The landing CLI cases passed for native merge without base push, the approved indirect publish and guarded cleanup, refusal of an unprotected third-party repository, and retesting after a competing base update.

## Watch

None.

## Back-out

Revert this landing change; PR-on-claim remains available and open PRs are not landed by the command.
