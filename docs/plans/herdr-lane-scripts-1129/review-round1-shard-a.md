DUCK     Phase 1: sets MISE_OFFLINE at import in toolkit_paths.py. Adds capture-apart.bash and uses it at both sites that parse `2>&1` output (herdr-lane-resume:105, herdr-worktree-watch:79).
DUCK     Phase 2: adds base-gap.bash. herdr-worktree moves a behind-only base to the upstream tip, refuses a diverged one, and prints a count for a `--base` that lacks default-branch commits.
DUCK     Phase 3: moves the process code out of prune. Adds worktree_pushed.py and `--remove`, and makes `--check` use the close rules. `--apply` and `--branches` stay merged-only.
DUCK     Phase 4: reorders `--close` to check, close workspaces, wait, `--remove`, drop the entry. `--prune` opts in to the whole-checkout prune. The sweep stops calling a kept tree closed.
DUCK     Phase 5: runs /close-branch over the diff and the CI gate.

GAP      Phase 3 §4 CLOSE_CHECKS / Phase 4 steps 6-8  A workspace that carries the folder's name but has no checkout path makes every close under herdr close the lane's own workspace and then keep the tree, on each rerun.
         Evidence: `check_herdr` (/home/brandon/dotfiles-herdr-scripts-batch/scripts/.local/bin/herdr-worktree-prune): `if not workspace.checkout_path and workspace.label == folder: return Keep(HERDR, ... "carries this folder's name")`. It does not look at TUIOS_SOCKET. Prune test `test_a_workspace_with_the_folder_name_and_no_checkout_path_keeps_it` pins it. `workspaces_on` (herdr-lane-resume) closes a label match only when `[ -n "${TUIOS_SOCKET:-}" ]`. Plan: "`CHECK_VERB_CHECKS` is that list minus ... `check_herdr`, which a close clears itself". Decision 8: "refuse before any workspace closes".
         Reading: the plan says the close clears `check_herdr`, but under herdr it never clears this branch. `--check` says remove, the real workspace closes, and `--remove` keeps. This keep could be known up front, so it contradicts decision 8, and AC8 does not list it. Phase 4 only moves `test_label_only_workspace_is_closed_under_tuios_only` "to the new order" with the stub prune. Its plain-herdr half would then pin exit 0 for a case where the real prune exits 1. State the intended result (refuse up front, or keep after the close) and test it against the real prune.

GAP      Phase 4 §1 `close_lane` steps 2 and 5  Two readings of a gone folder with a working agent.
         Evidence: step 2 "folder gone (main checkout present or not): as today, close workspaces, drop the entry"; step 5 "a working agent: refuse". Today the refusal comes first, gone folder included. I ran today's script under the test harness with the worktree removed and a working claude agent listed in it: exit 1, "lane repo-fork has a working agent in pane p1; wait for it to finish, then rerun".
         Reading: one coder follows the listed order and closes the workspace of a working agent. Another follows "as today" and refuses first. No listed test or existing pin covers the case, so the first reading ships a behavior change silently.

GAP      Phase 4 §1 step 4  `pwd -P` fails in a caller whose directory was removed, and the plan names no result for that.
         Evidence: scratch run under `set -euo pipefail`: `c=$(pwd -P)` in a removed directory prints "pwd: error retrieving current directory" and exits 1. Today's `--close`, run under the test harness from a removed directory, exits 0, closes the workspace and prunes. The sweep supports that caller on purpose: `caller_runs_inside` (herdr-lane-sweep) catches FileNotFoundError and returns False, with the comment "a caller whose directory was removed ... sits inside no live worktree".
         Reading: the direct form makes a close that works today exit 1 with a raw shell error. The sweep then reports every lane as `kept <name>: ... pwd: error ...`. The sweep's own test stubs the close, so it stays green. The plan should say that an unreadable cwd counts as not inside, and name a test.
         Evidence-class: exercised (scratch script for `pwd -P`; herdr-lane-resume `--close` from a removed directory under the CloseTest harness)

NIT      Phase 3 §4 "`Wording` for problems"  The shape of `Wording` is undefined, and so is the `--remove` stream for non-problem text.
         Evidence: "`--apply` prints on stdout as today, `--remove` on stderr, which the sweep reads as the reason"; `print_new_notes` prints every world note to stdout from `recheck`.
         Reading: notes are not "problems", so stdout is the likely reading. If they go to stderr, herdr-lane-sweep joins every stderr line with "; " and they end up inside `kept <name>: <reason>`. The stdout contract lists only the `removed` and branch lines.

NIT      Phase 3 §4 "`RunState` gains `checks=CHECKS`"  This raises NameError as written: RunState is defined near line 200 and CHECKS near line 648, so a class-body default is evaluated too early. The coder must move one or use a default factory.

NIT      Phase 2 §2 with `--base`  "resolve `"$base^{commit}"`" does not say whether the hash replaces `$base`. Under tuios, `git worktree add -b` with `origin/x` can set tracking and a hash does not. The line that prints "the count and the base" must show what the caller typed. Existing `--base` argv pins cover only runs that give no explicit base.

NIT      Phase 2 §1 `missing_commit_count`  There is no stated result when the last known ref does not exist (origin/HEAD set, origin/<default> absent, fetch failed). Under errexit the script would stop, although "`--base` is never refused" (AC6).

NIT      Phase 2 §3 / AC6  No named test runs an explicit `--base HEAD` on an ahead-and-behind branch. That is the way forward the refusal offers, and the case that breaks if a coder keeps testing `$base = HEAD`.

NIT      Phase 4 §3  `test_entryless_close_ignores_an_idle_claude_and_a_working_other_agent` loops two subTests over one worktree. With the real prune the first subTest removes it, so the test needs a fresh tree per case. "Pins follow" hides this.

NIT      Final-report lines  Two guarded files describe the old close, and the plan does not name them for the proposed lines.
         Evidence: /home/brandon/dotfiles-herdr-scripts-batch/claude/.claude/orchestration.md:37 "A lane with no lane file entry closes too when its branch is merged"; /home/brandon/dotfiles-herdr-scripts-batch/CLAUDE.md:48 "closes a finished lane and prunes its worktree".
         Enumerated: `rg -n -e "--close" -g '!docs/plans/**' -g '!docs/changes/**' -g '!tests/**' . | rg -i "lane|herdr"`, matches outside scripts/.local/bin -> 2

VERDICT: NEEDS CHANGES (0 blocker, 3 gap)
