# Plan review round 1, shard A (Phase 1)

VERDICT: NEEDS CHANGES (1 blocker, 4 gap)

- BLOCKER: Demo steps 1-3, 7. On an empty synthetic HOME the old install/stow folds ~/.local into one link to dotfiles/scripts/.local, and the toolkit scripts stow then conflicts. Fix: create real ~/.local/bin and ~/.local/lib before step 3 (as test_post_merge_hook.py does).
- GAP: The "submodule absent" note sits inside the `if [ -e "$TOOLKIT_DIR/.git" ]` block, which has no else, so AC19's note never prints.
- GAP: AC15 (a migration failure skips fold and stow), AC16 (old dir still tracked) and the kept half of AC5 (a resolving link into dotfiles/scripts) have no exercising check, and the plan has no AC-to-phase map.
- GAP: Demo steps 1 and 5 clone only committed work, so the order relative to the Phase 1 commit is ambiguous.
- GAP: A package that Step A skips as pre-pull still has its links swept in Step B, which relinks ~/.claude away from state that did not move.
- NIT: the `old_link` rg checks a variable name. NIT: the portability rg omits `cp -n`. NIT: the fixture needs GIT_AUTHOR_*/GIT_COMMITTER_*/GIT_CONFIG_GLOBAL for its own commits.
