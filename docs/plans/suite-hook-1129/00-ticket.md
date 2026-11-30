# A full test suite runs for a one-script toolkit change

Source: ~/agent-evals/queue/a-full-test-suite-runs-for-a-one-script-toolkit.md

## A full test suite runs for a one-script toolkit change
## Context
Twice in one session the main session ran the whole dotfiles suite after changing one gate script and its test file, because the toolkit script rules said to run the full suite before saying done. The user objected. The rule line in the dotfiles CLAUDE.md and the toolkit script rules now scopes the run to the changed script's test file, unless the user asks or a shared lib module changes existing behavior. Nothing checks it: the suite hook only moves the run to the background.

## Done when
- The suite hook denies a full-suite command when the uncommitted diff is one script under claude/.claude/scripts plus its test file, and its message names the scoped command (parallel_tests.py on that test file, then lint on the changed files). A test drives the hook with that diff and fails before the change.

## Comments

none
