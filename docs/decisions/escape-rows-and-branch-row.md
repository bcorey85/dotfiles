# Agent-evals #444: Count escapes after review credit, not catches during review

- **Status**: Accepted
- **Ticket**: [agent-evals#444](https://github.com/bcorey85/agent-evals/issues/444)
- **PR**: [dotfiles#73](https://github.com/bcorey85/dotfiles/pull/73)
- **Date**: 2026-12-12
- **Reversibility**: one-way door — earlier records lack the evidence needed to recreate the new cohort.

## TL;DR

An escape is a user-reported defect found after qualifying review credit on the branch.
Capture the evidence before a fix changes the tree, and keep catches made during review separate.
Measure escapes against observed credited branches, not against the number of findings.

## Problem

The old stream mixed successful internal catches with defects reported after review.
Increasing plan review volume could therefore make review quality appear worse.
Of 1,071 work rows, 462 were plan catches and only 123 had a line number.
A later checkout cannot reliably identify the reviewed line, especially after a fix or a rebase.

## Decision

Seed the selected checkout, original line commit and qualifying credit before fixing a report.
Log each distinct reported defect even if the fix fails. Route pre-credit catches to findings.
Derive the miss reason from credited runs, nearby findings and the reviewed diff, not a model's explanation.
Persist available evidence and label failed sources so readers can distinguish missing data from a clean review.

Capture commits, asks and turn usage when they happen. Close and eligible pushes append branch recaps.
The latest recap per repository and branch supersedes earlier ones. Intake checks changed lines locally
and joins retained credits before exporting keyed identities. An empty cohort has no measurable rate.

## Alternatives rejected

- **Reconstruct everything at intake.** A pruned checkout can lose the original tree and session evidence.
  Later findings can also change which review appears responsible.
- **Ask the model to name the missed guard.** A plausible explanation is not evidence that the reviewer
  saw, dismissed or attempted to fix a nearby finding.
- **Match merge commits by patch alone.** An incoming merge and its local integration can have identical
  first-parent diffs. Prefer exact identities and follow unambiguous replays through branch reflog updates.

## Assumptions

- Branch and repository identities agree across writers; revisit if branches are routinely reused.
- Retained credits and review runs cover the observation window. Compare coverage before comparing rates.
- Rebase attribution depends on retained reflogs and uniquely matching replay metadata.
- The five-line proximity window is a classification rule, not a proof of causality.

## Watch out for

- Hook failures or missing turn facts leave partial recaps. Inspect `failed` before interpreting zeros.
- A withdrawal may reach just one stream. Intake reconciles both before publishing a rate.
- The recap reports the last completed verifier result only when no newer recording is pending.
- The historical stream is not a baseline. The first scratch intake had no eligible recaps.
- Post-merge outcomes, churn, copied-block share and calibrated size tiers are separate intake work under #444.
