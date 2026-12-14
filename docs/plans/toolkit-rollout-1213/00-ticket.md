# Submodule cutover leaves runtime state and per-file links behind on existing machines; Bump the agent-toolkit submodule pin in dotfiles to each weekly toolkit release tag

Source: https://github.com/bcorey85/agent-evals/issues/595 labels: accretive, auto, chore, core-path, in-progress, origin:user
Source: https://github.com/bcorey85/agent-evals/issues/593 labels: auto, chore, convergent, core-path, in-progress, origin:user

## Submodule cutover leaves runtime state and per-file links behind on existing machines
- **Logged:** 2026-12-13
- **Idea basis:** Seen 2026-12-13 on bcpc-arch during the #139 cutover: pi went command-not-found, Claude lost CLAUDE.local.md and its logs, agy statusline and security hook links broke. User asked for a smooth rollout; the work machine has not migrated yet.
- **Origin:** user

After dotfiles #139 and install/stow on an existing machine: (1) untracked runtime state stays in the old dotfiles/claude/.claude (Claude history, CLAUDE.local.md, settings.local.json, credentials, telemetry) and dotfiles/pi/.pi/agent (pi binary, npm, auth, sessions), so ~/.claude and ~/.pi resolve to the submodule copy without it: pi becomes command not found and Claude loses local instructions and work logs; (2) stow only replaces top-level links, so per-file links like ~/.gemini/statusline.sh and ~/.gemini/config/hooks/claude-security-adapter.py stay pointed at removed dotfiles/gemini paths, breaking the agy statusline and its security hook. install/stow should move untracked state across with no-clobber and relink any link pointing into the removed dotfiles/{claude,gemini,pi,scripts} dirs. The work machine still has to run this migration.

## Bump the agent-toolkit submodule pin in dotfiles to each weekly toolkit release tag
- **Idea basis:** User 2026-12-13 asked to queue the rest of #510 after the cutover. #510 asked for dotfiles to pin agent-toolkit at the weekly release tag; #139 pinned a bare commit (9f081042).
- **Origin:** user

Rest of #510 step 1. Now: agent-toolkit has toolkit-release.yml but no tags yet (its job fires only on a workflow_dispatch script-tests run), and dotfiles has nothing that moves the submodule pin, so toolkit pushes reach no machine until someone bumps the pin by hand. #508's release labels were dotfiles tags (toolkit-2026-W50); check whether its writer still reads the right repo now that the toolkit lives in the submodule. Do: (1) make agent-toolkit cut its weekly toolkit-YYYY-Www tag; (2) a dotfiles job opens and auto-merges a PR moving the agent-toolkit pin to the newest tag once script-tests pass. Deletes: manual pin bumps and the release-tag job that #139 removed from dotfiles. Done when: a toolkit-* tag exists on agent-toolkit and dotfiles master pins it through a bot PR.

## Comments

### bcorey85 — 2026-12-13T23:59:14Z
**Claim setup:** ["github.com/bcorey85/dotfiles", "master", "fix/toolkit-rollout-595-593"]

### bcorey85 — 2026-12-13T23:59:20Z
**Claimed (2026-12-13)** on `bcpc-arch`. Branch: `fix/toolkit-rollout-595-593`.
Pull request: https://github.com/bcorey85/dotfiles/pull/140

### bcorey85 — 2026-12-13T23:59:24Z
**Claim setup:** ["github.com/bcorey85/dotfiles", "master", "fix/toolkit-rollout-595-593"]

### bcorey85 — 2026-12-13T23:59:27Z
**Claimed (2026-12-13)** on `bcpc-arch`. Branch: `fix/toolkit-rollout-595-593`.
Pull request: https://github.com/bcorey85/dotfiles/pull/140
