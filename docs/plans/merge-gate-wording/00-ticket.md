# Apply the four merge gate wordings the user approved once the gate is on master; The improvement-loop page still says the user approves every merge once the merge gate is on master

Source: ~/agent-evals/queue/apply-the-four-merge-gate-wordings-the-user.md
Source: ~/agent-evals/queue/the-improvement-loop-page-still-says-the-user.md

## Apply the four merge gate wordings the user approved once the gate is on master
## Context
The user approved each of these four changes on 2026-11-29, in the main session agent-evals-b9. Apply after feature/auto-merge-gate is on dotfiles master, with the-improvement-loop-page-still-says-the-user. The two under claude/.claude/ (global CLAUDE.md, orchestration.md) get rule-meter runs and a change file first. The dotfiles edits reach master only through the user.

- Global CLAUDE.md, go-ahead paragraph, last sentence: "A go-ahead never covers `settings.json`, a CLAUDE.md file, a step a hook denied, or master, except a dotfiles lane landed with `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>`." Lane-session sentence: "merge lines included" gains "and a `user:` line from merge_gate.py".
- agent-evals CLAUDE.md: "the user approves master only" becomes "the user approves only what merge_gate.py refuses".
- orchestration.md, after the push-or-merge-line rule: "A dotfiles lane lands with merge_gate.py, run by a session and never a coder. Exit 0: landed. 1: fix the printed checks and rerun. 3: send the printed `user:` line to the user. 4: pushed, but main's pull failed; do not rerun."
- Dotfiles CLAUDE.md, suite_receipt line: "Land a lane branch with merge_gate.py; it reads the green script-tests run of the exact sha. For a merge by hand, run suite_receipt.py check first."

Check against the script before applying: exit 3 prints a `user:` line for a run that cannot be started, and a land_lane.py line for a paths or excluded stop.

Deletes: the landing lines handed to the user for a lane the gate accepts.

## The improvement-loop page still says the user approves every merge once the merge gate is on master
## Context
docs/improvement-loop.md (dotfiles) says at lines 91-93, 112, 123-124 and 128 that the user approves every merge, that land_lane.py runs the suite or takes a receipt, and that auto-merge is in progress. The branch feature/auto-merge-gate makes those lines false when it lands. Ruled by agent-evals-b9 (session), 2026-11-29: that lane does not edit the page.

Start after feature/auto-merge-gate is on dotfiles master, in the same change as the held wording for agent-evals CLAUDE.md and the global CLAUDE.md go-ahead paragraph.

Deletes: the page's landing text that the gate's own help states.

## Done when
- The four changes are in place, worded as above, and the two toolkit ones carry their per-arm rule-meter counts.
- The page says a lane lands through merge_gate.py, what still needs the user, and that the suite result is a GitHub run. It points to the script's help for the checks and copies none of them.
- No line of the page says the user approves every merge, or that land_lane.py runs the suite.

## Comments

none
