# A check fails when a Claude Code deny rule disappears from the live settings files

Source: ~/agent-evals/queue/a-check-fails-when-a-claude-code-deny-rule.md

## A check fails when a Claude Code deny rule disappears from the live settings files
## Context
A 2026-11 paper shows that answering a permission prompt can remove a Claude Code deny rule (6 of 6 runs per route, still open on 2.1.327). The toolkit's safety rails rest on deny rules in settings.json and settings.local.json.

## Done when
- A SessionStart check compares the live permissions.deny lists against the git-tracked copy in dotfiles and prints every missing rule by name; a test that removes one rule from a fixture settings file sees it reported, and an unchanged file reports nothing.

## Comments

none
