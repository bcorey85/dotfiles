# agent-evals-548: Fix confirmed duplicates in the close-branch fix pass

- **Status**: Accepted
- **Ticket**: agent-evals #548
- **PR**: [dotfiles#119](https://github.com/bcorey85/dotfiles/pull/119)
- **Date**: 2026-12-13
- **Reversibility**: two-way door — removing two inserted fragments from one skill bullet restores the old routing.

## TL;DR

`/close-branch` Step 3 sends a confirmed duplicate implementation of the same behavior to the fix coder, but only when it can be consolidated without changing a public contract or resolving a design ask. This is a routing exception at close. Severity grades stay as they were.

## Problem

Step 3 sent only must-fix items to the coder and deferred every should-fix item. A duplicate is graded should-fix by the smell pack, so a verified duplicate always went to the follow-up item, even when consolidating it was a mechanical extraction. The user ruled on 2026-12-12 that this kind of duplicate belongs in the immediate fix pass.

Review then found that the unqualified clause also sent duplicates whose consolidation changes a contract or needs a design call. Before the change, those waited for a person.

## Decision

The blocking bullet in `claude/.claude/skills/close-branch/SKILL.md` Step 3 adds confirmed duplicate implementations of the same behavior that can be consolidated without changing a public contract or resolving a design ask. The item cites both sites, and the coder reuses one implementation. The non-blocking bullet defers "every remaining should-fix" item.

Ticket AC asks, look-alike code with different behavior, stale docs and out-of-bar tests keep their routing. Contract-changing and design-ask duplicates stay asks.

## Alternatives rejected

- **Raise duplicates to must-fix in `severity-core.md`**: the user ruled against inflating severity. A global grade change would also move every other consumer of the ladder, not just the close.
- **Unqualified clause (all confirmed duplicates)**: the prior wording scored 8 of 8 against 0 of 8 on one five-item meter task. Review showed it let a contract-changing consolidation reach the coder with no user ruling, and the user accepted that gap.
- **Note the exception in the severity-core consumer table**: rejected as an unrelated edit, since the skill text governs Step 3.

## Assumptions

- Valid while the smell reviewer raises a duplicate that needs a design call as an `ask` or `[design-decision]`.
- The final wording is unmeasured: its repeat meter run was excluded by the independent scorer check. Revisit if a counted run shows it moves fewer decisions than the prior wording.

## Watch out for

- The severity-core consumer table still maps should-fix to "deferred" for `/close-branch`. The skill's Step 3 text is the exception that overrides it.
- The meter task had no item for look-alike code with different behavior or for an AC-cut ask.
- "Confirmed" names no confirming step beyond the finder's cited sibling `file:line`.
