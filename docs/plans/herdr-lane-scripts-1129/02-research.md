---
date: 2026-11-29
git_commit: d3355f7c61d1349349ecc272ef1a0f0127dda617
branch: fix/herdr-scripts-batch
topic: herdr-worktree base ref and upstream handling, herdr-lane-resume --close and sweep, mise/jq output paths, and the tests and harness around them
tags: [herdr-worktree, herdr-lane-resume, herdr-lane-sweep, herdr-worktree-prune, tests, mise]
status: complete
---

# Research: herdr-worktree base ref, lane close and sweep, mise/jq path, test harness

## Findings

### 1. Base ref resolution in `herdr-worktree`

Argument parsing (`scripts/.local/bin/herdr-worktree:104-132`):
- `--fork` sets `fork=1` (:107). `--base` needs a following arg or exits 1 with `--base needs a ref` (:120-124), then sets `base="$2"`.
- `--prompt` / `--prompt-file` set `brief_given=1` (:108-119). `prompt_file` is read with `cat` into `prompt` (:134-137).
- `--fork` without a brief exits 1 (:141-142). `lane=1` exactly when `prompt` is non-empty (:145-146). A lane is "a run with a brief"; `--fork` only adds the caller's conversation.
- `--fork` has no effect on `base`. It is used at :221-226: `claude_session` is read from `herdr-api pane current | jq`, and the run exits 1 with `--fork needs a claude pane` if empty.

Base resolution (:191-206), run after the repo check (:187-189: `checkout=$(git rev-parse --show-toplevel)`, `main_checkout=$(main_checkout_of "$checkout")`):
- `--base` given: `base` is kept as is; the whole block is skipped.
- `--base` not given: `base=HEAD` (:192). HEAD is the branch checked out in the calling checkout (comment :193-194).
- Non-lane run only (`[ -z "$lane" ]`) and `git remote get-url origin` succeeds (:195):
  - `default_branch=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD)` (:196-197).
  - Non-empty: `base="$default_branch"` (e.g. `origin/master`), then `GIT_TERMINAL_PROMPT=0 git fetch --quiet origin "${default_branch#origin/}"` (:200). A failed fetch warns `fetch failed; branching off the local $base` and goes on (:201).
  - Empty: warns `origin/HEAD unset; branching off HEAD (git remote set-head origin --auto fixes it)` (:203). `base` stays HEAD.
- A repo with no origin: `base` stays HEAD.
- The header doc matches (:16-19).

Worktree creation:
- Folder name is computed after base (:208-219).
- `herdr-lane-sweep` runs at :228.
- Branch claim at :230-237. Stale lane entry removal at :242-245.
- tuios path (`TUIOS_SOCKET` set, :250): `git -C "$checkout" worktree add -b "$branch" "$worktree" "$base"` (:251). Failure message `git worktree add failed`.
- herdr path (:255-266): if `checkout != main_checkout`, `base=$(git rev-parse --verify "$base^{commit}")` (:259-262, message `cannot resolve base $base`). Then `herdr worktree create --cwd "$main_checkout" --branch "$branch" --base "$base" --path ... --label ... --focus` (:263).
- After creation, a lane records `base_commit=$(git -C "$worktree" rev-parse --verify HEAD)` (:313) and passes `--base-commit` to `lanes.py add` (:314-316).

Tests that pin this: `tests/scripts/test_herdr_worktree.py:632` (lane branches off the checked-out branch's HEAD, not origin's default; both `--fork` and fresh) and `:650` (non-lane run branches off `origin/master`).

### 2. Branch / upstream / origin default relation in `herdr-worktree`

Git commands `herdr-worktree` runs that read branch, upstream or remote state:
- `git rev-parse --show-toplevel` (:187)
- `git remote get-url origin` (:195, and `git -C "$worktree" remote get-url origin` at :332)
- `git symbolic-ref --quiet --short refs/remotes/origin/HEAD` (:196)
- `git fetch --quiet origin <default>` (:200)
- `git rev-parse --verify "$base^{commit}"` (:260), `git -C "$worktree" rev-parse --verify HEAD` (:313)
- `git worktree list --porcelain` (via `main_checkout_of`, `scripts/.local/lib/main-checkout.bash:30`)
- `git -C "$worktree" check-ignore -q .python-version` (:277), `git ls-files` (:285), `git rev-parse --path-format=absolute --git-path ...` (:287, :343)

Upstream: the only upstream setup is `git -C "$worktree" push -u origin "$branch"` (:332-335), run when origin exists, after herdr-dev. A failed push warns `push failed; run git push -u origin <quoted branch>` (:334). No call reads `branch.<name>.upstream`, `@{u}` or `for-each-ref %(upstream)` in `herdr-worktree`.

Upstream reads exist elsewhere: `scripts/.local/lib/worktree_branches.py:33-49` (`ahead_text`) reads `for-each-ref --format=%(upstream)` and `merge-base --is-ancestor <tip> <upstream>`, producing the note `  ahead of its own remote branch, fully on <target>`. Sweep and prune use `refs/remotes/origin/HEAD` (see 5).

### 3. Messages, warnings and exit codes in `herdr-worktree`

All use `herdr-worktree: ` prefix unless noted. Emitted on stderr.
- `fail()` (:91-94) prints and exits 1. Serves the claim failure (:235), `branch <b> is already claimed by session <owner>`, and `main_checkout_of` (scripts/.local/lib/main-checkout.bash:32,36; called at :189).
- Exit 1: `--prompt needs text` (:109); `--prompt-file needs a path` (:115); `--base needs a ref` (:121); `unknown option: <x>` plus usage (:125); `one branch only` (:127); `give --prompt or --prompt-file, not both` (:135); `the brief is empty[: file]` (:139); `--fork needs a brief ...` (:142); `herdr-api is not on PATH ...` (:149); `missing helpers: ...; link them with: stow ...` (:164); `HERDR_WORKTREE_WATCH_SECONDS must be a whole number...` (:168, no prefix); `HERDR_WORKTREE_FORK_TIMEOUT must be ...` (:172, no prefix); `no branch given` (:185); `not inside a git repo` (:188); `could not list the worktrees of <wt>; nothing changed` and `the main checkout of <wt> is bare, missing or not a work tree; nothing changed` (main-checkout.bash:32,36, via :189); `<worktree> already exists` (:219); `--fork needs a claude pane` (:225); `git worktree add failed` (:252); `workspace create failed` (:254); `cannot resolve base <b>` (:261); `herdr worktree create failed` (:265); `create reply has no workspace id: ...` (:269); `the lane did not start: pane <p> shows no claude agent after <n>s. Run this in that pane: <cmd>` (:354, exit 1 at :355).
- Exit 0: `-h|--help` (:106); fzf Esc (status > 1, :183); non-lane success (:337); lane success after watcher start (:350).
- Warnings, run continues: `fetch failed; branching off the local <base>` (:201); `origin/HEAD unset; ...` (:203); `lane sweep failed; the run goes on` (:228); `linked .python-version from <main>` (:279, info); `<tool> is not on PATH; install dependencies in <dir> by hand` (:297); `installing dependencies in <dir>` (:300, info); `dependency install failed (output in <log>); run: ...` (:302); `lane entry not written: <err>[; the lane file is <file>]; herdr-lane-resume will not know this lane` (:320); `push failed; run git push -u origin <branch>` (:334); `watching workspace <ws> for <n>s; recovery steps go to <log> if it closes` (:349, info).
- `herdr-lane-sweep` stdout is redirected to stderr (:228, `>&2`).

### 4. `herdr-lane-resume --close <name>` path

Dispatch (`scripts/.local/bin/herdr-lane-resume:381-393`): `--close` needs exactly one argument or `fail "--close needs one lane name or worktree path"` (:384), then `close_target "$2"` (:385).

`close_target` (:323-352):
- Arg containing `/` is a path: made absolute with `os.path.realpath` if relative and not a dir (:329), `real_path` (:330), `find_entry --containing "$wt"` (:331, `lanes.py get --containing`). An entry whose `.worktree` resolves to the same path goes to `close_lane <entry name>` (:332-338). Otherwise `entryless_close "$wt"` (:340).
- Otherwise a name: `find_entry "$arg"` (`lanes.py get <name>`, :344). Entry found: `close_lane "$arg"` (:346). None: `match_workspace_name` (:350) then `entryless_close` (:351).

`close_lane` (:354-379), the lane-file path:
1. `checked_close_wait` (:357, :198-202): `HERDR_LANE_CLOSE_WAIT` default 10, must match `^[0-9]+$` or fail before any change.
2. `lane_entry "$name"` (:359, :89-97): `lanes.py get`; no entry exits 1 `no lane named <n>; known lanes: <names>`.
3. Reads `.worktree`, `.main_checkout` from entry (:360-361); `real_path` if dir exists (:362).
4. `working_agent_pane "$wt"` (:364, :266-269): `agents_in` with kind `claude` (calls `session_pane.py agents-in <wt> claude`, :105), awk picks first with status `working`. If found: `fail "lane <n> has a working agent in pane <p>; wait for it to finish, then rerun"` (:366).
5. `workspaces_on "$wt" "$name"` (:368, :124-135): `herdr-api workspace list`; matches `.worktree.checkout_path` resolved equal to `wt`; under tuios also a label equal to `name`.
6. `close_workspaces` (:369, :274-283): per id `close_workspace` (`herdr workspace close`, or `herdr-api workspace close` under tuios, :174-180); failure `could not close workspace <id>; the lane entry is kept and nothing was pruned`. Then, when any workspace was closed, `wait_for_agents_to_leave` (:184-194) polls `agents_in` (any kind) every 0.5 s up to the wait; if one stays, warns `an agent still runs in <wt>; the prune will keep it` and goes on.
7. Warns `worktree <wt> is already gone; removing the entry` if the folder is gone (:371).
8. `lanes.py remove "$name"` (:372).
9. Main checkout gone: prints (stdout) `main checkout <p> is gone; nothing to prune` and returns 0 (:374-377).
10. `prune_main_checkout "$main_checkout"` (:378, :286-290): `(cd "$1" && "$bin_dir/herdr-worktree-prune" --apply)`; returns the prune's exit code, which becomes the script's exit code (no `set -e` trip because of `|| prune_status=$?`; the function's `return` is then the last command of `close_lane`).

Worktree removal and branch deletion happen inside `herdr-worktree-prune --apply` (see 5), not in `herdr-lane-resume`. Pane close is step 6 (workspace close; the script has no separate pane close).

`entryless_close` (:294-319): same steps without entry lookup and remove. Checks `-d`, `is_linked_worktree`, `is_worktree_top`, `main_checkout_of`; requires an open workspace on the worktree (`no herdr workspace is open on <wt>; nothing changed; ...` :308); refuses on a working claude agent (:311-312); `prune_check_allows` (:315, :252-263) runs `herdr-worktree-prune --check <wt>` from the main checkout and refuses on `verdict != remove` with `herdr-worktree-prune would keep <wt> (<code>): <reason>; nothing changed`; then `close_workspaces` and `prune_main_checkout`.

### 5. Sweep logic, relation to prune, and removal conditions

Sweep script: `scripts/.local/bin/herdr-lane-sweep` (Python, 297 lines). Callers: `herdr-worktree:228` (every run, failure only warns) and `herdr-wake-limited` (doc header :8-9 of the sweep says at most once per 10 minutes; test at `tests/scripts/test_herdr_wake_limited.py:524`).

Sweep per lane (`keep_reason`, sweep:190-225), reading lanes from `lane_list.read_lane_entries` (`scripts/.local/lib/lane_list.py:29`, which runs `lanes.py list` with the path taken from `toolkit-tools.bash`):
- worktree folder gone: skips `keep_reason`, goes to close (`sweep_lane`, sweep:255-275).
- caller's cwd inside worktree: kept `caller runs inside it`.
- main checkout gone: kept.
- worktree HEAD not `refs/heads/<branch>`: kept `worktree is not on <branch>`.
- branch ref missing in main checkout: kept.
- `git status --porcelain=v1 --untracked-files=normal` non-empty: kept `uncommitted changes`.
- no `base_commit` in entry: kept `no base commit recorded`; tip == base: `no commit since base <12>`; base not ancestor of tip: `base <12> is not in the history of <branch>`.
- Otherwise merged when tip is an ancestor of `refs/remotes/origin/<b>` for b in {origin default (`refs/remotes/origin/HEAD`), main checkout's current branch unless `ls-remote --exit-code --heads origin` exits 2 (origin has no such branch; any other ls-remote failure keeps the name, sweep:114-117)} (`origin_branch_names`, sweep:100-119). Each b is fetched once per main checkout per run (`CompareRefs`, :139-157; `fetch_compare_refs` :121-137). Failed fetch keeps lanes with `fetch of origin/<b> failed: ...`. Not merged: `unmerged commits`. No refs: `no origin default branch (git remote set-head origin --auto) and no origin copy of the current branch`.
- Deadline: 60 s (`HERDR_LANE_SWEEP_DEADLINE_SECONDS`), `sweep deadline` reason.
- A lane that passes runs `herdr-lane-resume --close <name>` from the sweep's own folder (`close_lane`, sweep:237-253); nonzero exit keeps the lane with stderr joined by `; ` as reason, unless the lane entry is gone, which prints `closed <name> (prune: <reason>)`.
- Output per lane on stdout: `closed <name>`, `closed <name> (<detail>)` or `kept <name>: <reason>` (`sweep_lane`, sweep:255-275). Exit 0 when all decided, 1 when the list cannot be read or on an unknown argument.

Shared code between sweep and prune: `scripts/.local/lib/lane_list.py` (docstring line 1: "shared by herdr-lane-sweep and herdr-worktree-prune"); `first_output_line.py` and `quiet_git.py` are imported by the sweep (sweep:65-66). Sweep does not import `worktree_git.py`; its merge test is its own (`is_merged`, `base_in_history`).

Prune (`scripts/.local/bin/herdr-worktree-prune`, 872 lines; libs `worktree_git.py`, `worktree_branches.py`):
- `start_up` (:668-697): needs a git repo, origin remote (`no origin: nothing to compare against`), `refs/remotes/origin/HEAD` (`origin/HEAD is not set: run git remote set-head origin --auto`), runs `git fetch --quiet origin <default>` (`git fetch origin <default> failed: ...`), resolves `origin/<default>`.
- `CHECKS` (:648-649): the chain ends `check_lane_open, check_merged, check_tree_state, check_stash, check_process, check_herdr` (earlier ones: check_main, check_current, check_bare, check_folder, check_locked, check_detached, check_default; defined :430-474).
- Merged test: `merged_into` (`worktree_git.py:180-211`): tip is an ancestor of `origin/<default>`; else of the main checkout's branch or of the branch of a linked worktree not prunable/detached/unborn and not an open lane (`credited_worktrees`, prune:493-498); a tip equal to such a branch's tip does not count. No match: keep `not merged` with `<n> commits not on <refs>; a squash or rebase merge looks the same, check by hand` (prune:501-518).
- `check_tree_state` (:521): `git status --porcelain=v1 -z --untracked-files=all`, submodule/nested repo check; on a merged branch only, untracked files under `docs/plans/<lane>/` (`<lane>` = last `/` segment of branch) are deleted by `delete_plan_files` (:574) before removal.
- Stash, process cwd (`/proc` or lsof), herdr workspace/agent (`herdr-api workspace list`, `agent list`) also keep a tree.
- `remove_one` (:753-782): re-check on a fresh world, `git worktree remove <path>` (no force), prints `removed <path>  [<describe>]  <size>`; `kept ... changed since the list: ...`; `failed  <path>: ...`. Then `delete_branch_after_removal` (:785-799) prints `deleted branch <b>` or `failed  branch <b> stays: ...`.
- Branch deletion (docstring :40-45, code `worktree_branches.py`): `git update-ref -d refs/heads/<name> <tip>` on the verified tip, never forced, then `git config --remove-section branch.<name>` (`remove_branch_config`, warning text `warning: branch <n> is deleted but its config section stays: ...`). A branch whose tip is ahead of its own upstream is still deleted when the compare ref or a credited branch holds it; the list line says `  ahead of its own remote branch, fully on <target>` (`ahead_text`, worktree_branches.py:33-49).
- Prune final line: `removed N, freed B bytes (H), kept K, failed F`; exit 1 if any failed (:802-814). A prune start-up failure prints `herdr-worktree-prune: <msg>` and exits 1 (:866-868); bad args exit 2.
- `--check <path>` prints one JSON object `{"path","branch","verdict","code","reason"}` (:825-840).
- `--branches` lists/removes merged local branches with no worktree.

In `--close`, "clean tree" = prune's `check_tree_state`; "pushed" is not a condition (merge into `origin/<default>` or a credited local branch is); "merged into which ref" = `origin/<default>` (fetched), main checkout's current branch, credited linked worktree branches. The sweep's additional main-checkout-branch test uses `origin/<current branch>`, not the local branch (sweep docstring: "a lane merged only into `origin/<that branch>`, not yet into the local branch, keeps its worktree folder and branch").

### 6. mise / node / jq in `scripts/.local/bin` and `scripts/.local/lib`

`mise` appears only in:
- `scripts/.local/bin/theme-mode:1384` (`mise which hunk 2>/dev/null || command -v hunk`); `node` lookups at :1386-1387; the call pipes a text block into `"$node_bin" hunk-theme-leaks` (:1389-1390), not through jq.
- `scripts/.local/bin/hunk-notes:30` (`PATH="${MISE_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/mise}/shims:$PATH"`).
- `scripts/.local/lib/*`: no `mise` text. `\bnode\b` hits in other scripts are variable names or prose.

`node`: `scripts/.local/bin/hunk-theme-leaks:1` (`#!/usr/bin/env node`); `herdr-worktree:282-303` runs `npm ci` / `pnpm install` (output to `herdr-worktree-install.log`, not to jq).

`jq` consumers (herdr scripts): `herdr-worktree` (:224, :232, :267, :317, :341, with `herdr-api ... | jq` and `python3 session_pane.py sender 2>/dev/null | jq`), `herdr-lane-resume` (:77, :84, :107, :117, :141-144, :163, :257-261, :333, :335, :360, :361), `herdr-worktree-watch` (:70, :84, :102, :128), `herdr-phase-change` (:68-85, :121), `herdr-dev` (:78-182), `herdr-harpoon`, `herdr-project-open`, `herdr-fleet`, `agent-cost`/others per the count scan.

Path where stderr reaches jq:
- `herdr-lane-resume:105`: `agents=$(python3 "$session_pane" agents-in "$1" ${kind:+"$kind"} 2>&1)`. Stderr is merged into stdout, then `jq -r '.[] | ...' <<<"$agents"` (:107). On non-zero exit, `fail "$agents; $outcome"` (:106) prints the merged text; on exit 0 any stderr text in the same variable is parsed by jq.
- `herdr-worktree-watch:120`: `workspace_error=$(herdr-api workspace get "$workspace" 2>&1 >/dev/null)` captures stderr only, and `jq -r '.error.code // empty' <<<"$workspace_error"` (:128) parses it; a warning line ahead of the error JSON breaks that parse.
- `herdr-worktree-watch:79`: `reply=$(python3 "$lanes_cli" get "$label" 2>&1)`, then `jq -c ... <<<"$reply"` (:84).
- `herdr-worktree:316`: `add_error=$(... python3 "$lanes_cli" add ... 2>&1 >/dev/null)` captures stderr only; no jq on it.
- Elsewhere `python3 ... get`/`list` outputs go to `jq` with stderr left on the terminal (`herdr-lane-resume:76-77, :83-84`; `herdr-worktree:232` and `:317` send `2>/dev/null`).
- None of the herdr scripts set mise shims on PATH. `herdr-worktree:80`, `herdr-lane-resume:52` export only `PATH="$HOME/.local/bin:$PATH"`. The `python3` they call resolves from the inherited PATH.
- A test pins what a mise shim failure looks like: `tests/scripts/test_toolkit_paths.py:85` plants a `python3.12` shim that prints `mise ERROR python3.12 is not a valid shim` to stderr and exits 1; `toolkit_paths.first_python_that_starts` (`tests/scripts/toolkit_paths.py:52-66`) skips such shims.
- Install side: `install/mise:14-28`; `zsh/.zshrc:80` (`eval "$(mise activate zsh)"`), `:223`, `:236`.

### 7. Test files and how each builds its fixtures

Common helpers: `tests/scripts/stubs.py` — `write_stub(path, body)` (`#!/bin/bash` + body, chmod 755; :23), `copy_sourced_libs(root)` (copies `toolkit-tools.bash`, `main-checkout.bash`, `branch-claim.bash` to `<root>/lib`; :10), `copy_script_lib_modules(root, *names)` (:15), `run_through_stow_symlink(script, scratch, *args)` (:28).

- `tests/scripts/test_herdr_worktree.py` (994 lines). Script var: `HERDR_WORKTREE = BIN_DIR / "herdr-worktree"` (:21, no env override); `HERDR_LANES_CLI` and `HERDR_SESSION_PANE` env override the lanes/session_pane paths (:24-25). Temp: `tempfile.TemporaryDirectory`, realpath'd (:43-45). Repo: `git init -b master` main checkout with one empty commit, plus linked worktree `repo-linked` on branch `linked` (:47-53). No origin by default; `add_origin_with_default_master` (:623-) adds a bare origin, pushes master, `fetch`, `remote set-head origin master`. Fake binaries in `<root>/bin`: `herdr` (records args and runs `git worktree add`), `herdr-api`, `herdr-dev`, `herdr-worktree-watch`, `herdr-lane-sweep`, plus copy of `detach` (:61-81). Env (`run_herdr_worktree`, :83-99): copy of `os.environ` minus `TUIOS_SOCKET`, `HERDR_WORKTREE_WATCH_SECONDS`, `CLAUDE_CODE_SESSION_ID`; sets `HERDR_LANES_CLI`, `HERDR_SESSION_PANE`, `XDG_STATE_HOME`, `CLAUDE_CONFIG_DIR`, `HOME`, `HERDR_WORKTREE_FORK_TIMEOUT`, `PATH` with bin first. Session row file in `<root>/claude/sessions/<pid>.json`.
- `tests/scripts/test_herdr_lane_resume.py` (960 lines). Script var: `HERDR_LANE_RESUME = Path(os.environ.get("HERDR_LANE_RESUME", BIN_DIR / "herdr-lane-resume"))` (:18); `REAL_PRUNE` from `HERDR_WORKTREE_PRUNE` (:22). Copy of script plus libs in `<root>/bin`, `<root>/lib` (:93-97). Stubs: `herdr`, `herdr-api`, `herdr-dev`, `herdr-worktree-prune` (`PRUNE_BODY` forwards `--check` to the real prune and records other calls to `$EVENTS`) (:98-101). Stub state files under `<root>/stub-state` (`agents.json`, `workspaces.json`, flag files such as `close-fails`, `agents-stay`, `prune-fails`). Env (`env`, :121-136): `os.environ` minus `TUIOS_SOCKET`; sets `HOME`, `PATH` (bin first), `XDG_STATE_HOME`, `HERDR_LANES_CLI`, `REAL_PRUNE`, `HERDR_SESSION_PANE`, `HERDR_LANE_CLOSE_WAIT=0`, `EVENTS`, `STATE_DIR`; `TUIOS_SOCKET` when `tuios=True`. Real `lanes.py` is used. Default fixtures are plain folders (no git). `EntrylessCloseTest` (:583) builds real git (see 9).
- `tests/scripts/test_herdr_worktree_watch.py` (417 lines). Script var: `HERDR_WORKTREE_WATCH = Path(os.environ.get("HERDR_WORKTREE_WATCH", BIN_DIR / ...))` (:17). Repo: master with one empty commit, linked worktree `repo-fork` on branch `fork` (:40-46). Stubs `herdr` (call log), `herdr-api` (per-test `pane get` / `workspace get` replies) in `<root>/bin`. Env (`run_watch`, :78-91): `os.environ` minus `TUIOS_SOCKET`, `HERDR_WORKTREE_WATCH_SECONDS`; sets `HOME`, `HERDR_LANES_CLI`, `XDG_STATE_HOME`, `HERDR_WORKTREE_WATCH_SECONDS`, `PATH`; `TUIOS_SOCKET` for tuios.
- `tests/scripts/test_herdr_wake_limited.py` (1241 lines). Script var: `HERDR_WAKE_LIMITED = Path(__file__).resolve().parents[2] / "scripts/.local/bin/herdr-wake-limited"` (:41, no env override); symlinked into `<root>/bin` (:115). Stub `herdr-api` (`STUB_HERDR_API`, :46-) driven by `$STATE_DIR/panes.json`; records keys, prompts, notifications. Env (`run_wake`, :127-): `dict(os.environ)`, `HOME=root`, PATH with stub dir first (or filtered when `stub_on_path=False`), `XDG_STATE_HOME` popped then set per `state_home`. Also loads the script as a module via `SourceFileLoader` (:1214). Does not touch git repos for the sweep.
- `tests/scripts/test_herdr_lane_sweep.py` (584 lines). Script var: `HERDR_LANE_SWEEP = Path(os.environ.get("HERDR_LANE_SWEEP", BIN_DIR / "herdr-lane-sweep"))` (:19). Real git: bare `origin.git`, main checkout `repo` on master, `remote add origin`, `push -u`, `remote set-head origin master` (:42-52). Copy of the script into `<root>/bin`, libs via `copy_sourced_libs` plus `copy_script_lib_modules("lane_list.py","first_output_line.py","quiet_git.py")`, stub `herdr-lane-resume` (`CLOSE_STUB` appends args to `$EVENTS`; fails for `$FAILING_LANE`) (:53-59). Env (`env`, :64-74): `dict(os.environ)` plus `HOME`, `XDG_STATE_HOME`, `HERDR_LANES_CLI`, `EVENTS`, `FAILING_LANE`. Lanes via real `lanes.py add` with `--base-commit` (`add_lane`, :75-86).
- Also present: `tests/scripts/test_herdr_worktree_prune.py` (1852 lines; script var `HERDR_WORKTREE_PRUNE` env or path default, :24; loads the script as a module via `SourceFileLoader`, `Lab` class :142-), `test_lane_list.py`, `test_lanes.py`, `test_lane_status.py`, `test_lane_env.py`, `test_lane_entries.py`, `test_lane_brief.py`, `test_land_lane.py`, `test_herdr_dev.py`, `test_herdr_agents.py`, `test_herdr_phase_change.py`.

### 8. Test harness environment

- `tests/run.sh`: `set -euo pipefail`; `unset CLAUDE_SKIP_HOOKS` (:17); lint, duplicate check, review-gate snapshot; `runTmp=$(mktemp -d)`; runs `TMPDIR="$runTmp" SUITE_SLOT_DIR="$slotDir" SUITE_SUMMARY_FILE="$runTmp/suite-summary.json" python3 tests/parallel_tests.py ...` (:52). No other variable is exported.
- `tests/parallel_tests.py`: `fixed_git_environment` (:104-115) copies `os.environ`, drops `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_*`, `GIT_CONFIG_VALUE_*`, then sets `GIT_CONFIG_GLOBAL` (a fixed config file) and `GIT_CONFIG_NOSYSTEM=1`. That environment is used for each worker (`run_job_in_slot`, :192-215, adds the shard report variable; `subprocess.Popen(..., env=environment, cwd=REPO_ROOT, start_new_session=True)`; :250-252). Other env reads: `REPO_ROOT`, `TEST_FILE_TIMEOUT_SECONDS` (default 1200), `SUITE_SLOT_COUNT`, `SUITE_SLOT_DIR`, `XDG_RUNTIME_DIR`, `SUITE_SUMMARY_FILE`.
- `tests/scripts/toolkit_paths.py`: on import runs `guard_real_ledger()` (defined :96) which prepends a failing `ledger` dir to `PATH` and sets `CARGO_HOME` and `TOOLKIT_TEST_LEDGER_GUARD`, then `absolutize_import_paths()` makes `PYTHONPATH` and `NODE_PATH` entries absolute. `first_python_that_starts` (:52) and `PRE_314_PYTHON` skip version-manager shims that fail.
- Mise-related variable set today: none. `rg` for `mise|MISE` in `tests/run.sh`, `tests/parallel_tests.py`, `tests/scripts/toolkit_paths.py` returns no match. Mise text in tests: the shim message at `tests/scripts/test_toolkit_paths.py:85`, a `~/.claude/scripts/bin/mise exec --` command string in `tests/scripts/test_shell_statements.py:334,359`, and further hits in `test_criteria_dry_run.py:142-163`, `test_criteria_verdict.py:11-16,98-100,178` and `test_hook_python.py:119-151`.
- Tests in the herdr files build their own env from `os.environ` (see 7), so they inherit whatever the worker received (including PATH and any mise-related variables the caller's shell had). `test_herdr_worktree_prune.py` `Lab.make_env` (:168-179) differs: it drops all `GIT_*`, then sets `HOME`, `PATH` (stub bin plus `path_without_herdr_api()`), `STATE_DIR`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`, and author/committer identity.

### 9. Existing tests for `--close`

`tests/scripts/test_herdr_lane_resume.py`:
- Entry-path `--close` (plain folders, prune stubbed): `:331` order close -> entry remove -> prune; `:340` tuios; `:348` label-only workspace under tuios; `:362` failed agent list; `:383` bad list shapes; `:400` failed poll after close keeps entry; `:411`, `:423`, `:431` working/non-claude agents and wait warning; `:441`, `:473` wait value; `:484` prune exit code propagates; `:493` gone main checkout; `:504` working agent refuses; `:515` failed workspace close; `:526` agent never leaves; `:537` no entry; `:544` gone worktree; `:555` `../name` path.
- `EntrylessCloseTest` (:583-960; `:947` path with entry uses the entry) uses real git and the real prune for `--check`: `setUp` (:586-605) makes bare `origin.git` (master), main checkout with `README`, `remote add origin`, `push -u origin master`, `remote set-head origin master`, then a linked worktree on `fork` with one commit, not pushed (no `push -u` of `fork`). `merge_fork` (:616) is `merge --ff-only fork` in main then `push origin master`.
  - Merged: `:639` by name, `:670` by path, `:648` merged into a linked integration worktree with plan files.
  - Unmerged: `:679` (`1 commits not on origin/master`), squash-merged `:686`.
  - Dirty: `:800` merged lane with an uncommitted file refuses; stash `:696`; detached `:856`; on default branch `:896-915`.
  - Origin state: stale origin ref fetched first `:886` (push to URL leaves `origin/master` stale); fetch fails after `remote set-url` to a gone path `:906-909`; `origin/HEAD` deleted `:911-914`.
  - Others: main checkout refused `:715`, working agent `:706`, separate git dir repo `:728`, bare repo `:778`, two matches `:746`, `:865`, `:876`, tuios `:757`, `:766`, not-top `:936`, missing path `:926`, `:931`.
  - No test in this file pushes the lane branch with upstream tracking.
- `tests/scripts/test_herdr_lane_sweep.py`: `--close` is a stub; `:131`, `:145`, `:293`, `:307` assert `closed_calls() == ["--close lane-a"]`; `:449` asserts `closed_calls() == ["--close lane-a", "--close lane-b"]`; `:468`, `:493`, `:503`, `:551` cover close failure shapes.
- `tests/scripts/test_herdr_worktree_prune.py` (prune side of a close; `Lab` fixture): `Lab.__init__` (:145-166) bare `origin.git`, `main` with `push -u origin <default>`, `remote set-head origin --auto`. `ahead_lane` (:245-252) pushes the branch with `push -u origin <branch>`, adds a commit after the push, then merges; `worktree_free_lane` (:256-262) pushes with upstream, merges, removes the worktree. Tests: `:446`, `:1499`, `:1517` (ahead of own upstream). `--check` tests at `:428-429`, `:571`, `:651`, `:744`, `:1720`, `:1766`, `:1773`. `:1072` expects the kept line to mention `herdr-lane-resume --close lane-a`.

## Code References

- `scripts/.local/bin/herdr-worktree:104-132` — argument parsing (`--fork`, `--base`, `--prompt*`)
- `scripts/.local/bin/herdr-worktree:191-206` — base ref default and origin default branch fetch
- `scripts/.local/bin/herdr-worktree:250-266` — worktree creation (tuios git path, herdr path with base resolve)
- `scripts/.local/bin/herdr-worktree:313` — base_commit recorded for lane entry
- `scripts/.local/bin/herdr-worktree:332-335` — `push -u origin <branch>`
- `scripts/.local/bin/herdr-lane-resume:323-352` — `close_target`
- `scripts/.local/bin/herdr-lane-resume:354-379` — `close_lane`
- `scripts/.local/bin/herdr-lane-resume:294-319` — `entryless_close`
- `scripts/.local/bin/herdr-lane-resume:105` — `agents-in` with `2>&1` before jq
- `scripts/.local/bin/herdr-lane-sweep:190-225` — `keep_reason`
- `scripts/.local/bin/herdr-lane-sweep:237-253` — `close_lane` calls `herdr-lane-resume --close`
- `scripts/.local/bin/herdr-worktree-prune:668-697` — `start_up`
- `scripts/.local/bin/herdr-worktree-prune:501-518` — `check_merged`
- `scripts/.local/bin/herdr-worktree-prune:753-799` — `remove_one`, `delete_branch_after_removal`
- `scripts/.local/lib/worktree_git.py:180-211` — `merged_into`
- `scripts/.local/lib/worktree_branches.py:33-60` — `ahead_text`, `remove_branch_config`
- `scripts/.local/lib/lane_list.py:29-41` — `read_lane_entries`
- `scripts/.local/lib/toolkit-tools.bash:7-12` — `lanes_cli`, `session_pane`, `lane_claude`
- `scripts/.local/bin/theme-mode:1384`, `scripts/.local/bin/hunk-notes:30` — the only `mise` uses in scripts
- `tests/parallel_tests.py:104-115` — `fixed_git_environment`
- `tests/run.sh:52` — env for the parallel runner
- `tests/scripts/toolkit_paths.py:52,96` — `first_python_that_starts`, `guard_real_ledger`
- `tests/scripts/stubs.py:10-40` (functions at :10, :15, :23, :28) — shared stub helpers

## Patterns Found

- Scripts are copied into `<root>/bin` with libs in `<root>/lib` so `$(dirname "$(readlink -f "$0")")/../lib` resolves (`stubs.copy_sourced_libs`).
- Each test builds env from `os.environ` copy and overrides `HOME`, `PATH` (stub bin first), `XDG_STATE_HOME`, `HERDR_LANES_CLI`, and sometimes `HERDR_SESSION_PANE`.
- Script path variables: env override with a default in `lane_resume`, `worktree_watch`, `lane_sweep`, `worktree_prune`; fixed path in `worktree` and `wake_limited`.
- Real git fixtures use a bare `origin.git` plus `remote set-head origin master` in `lane_resume` (EntrylessCloseTest), `lane_sweep`, `worktree_prune` (`Lab`) and `worktree` (`add_origin_with_default_master`).
- Shell scripts use `jq` on `$(python3 ... )` results; two sites merge stderr into captured text (`herdr-lane-resume:105`, `herdr-worktree-watch:79`).
- Merge credit is judged against `origin/<default>` (fetched at start) in both sweep and prune; prune additionally credits local branches (main checkout's, linked worktrees').

## Reuse Inventory

Shell, `scripts/.local/lib/main-checkout.bash`:
- `git_folder(folder, rev-parse-flag) → abs path` — :6 — absolute folder for a rev-parse answer.
- `is_linked_worktree(folder) → status` — :13 — true in a linked worktree.
- `is_worktree_top(folder) → status` — :20 — folder is a work tree top level.
- `main_checkout_of(worktree) → path` — :30 — main checkout (calls caller's `fail`).

Shell, `scripts/.local/lib/toolkit-tools.bash`: variables `lanes_cli`, `session_pane`, `lane_claude` (:7-12).

Shell, `scripts/.local/lib/branch-claim.bash`: `write_claim_json` (:6), `claim_branch` (:13; used `herdr-worktree:234`).

Shell functions in `herdr-lane-resume`: `real_path(dir)`, `find_entry(args)`, `known_lanes()`, `lane_entry(name)`, `agents_in(wt, outcome, kind)`, `workspace_rows()`, `workspaces_on(wt, name)`, `close_workspace(id)`, `wait_for_agents_to_leave(wt, secs, outcome)`, `checked_close_wait()`, `array_has(item, list...)`, `match_workspace_name(name)`, `prune_check_allows(wt, main)`, `working_agent_pane(wt)`, `close_workspaces(...)`, `prune_main_checkout(main)` (lines :68, :74, :81, :89, :103, :114, :124, :174, :184, :198, :204, :215, :252, :266, :274, :286).

Python, `scripts/.local/lib`:
- `lane_list.read_lane_entries(timeout) → list[dict]` — `lane_list.py:29`; `lane_list.lanes_cli_path(timeout) → str` — :17; `LaneListError`.
- `first_output_line(text) → str` — `first_output_line.py`.
- `run_quiet_git(folder, *args, timeout, errors)` — `quiet_git.py`.
- `worktree_git`: `git`, `run`, `real`, `show`, `inside`, `list_worktrees`, `merged_into(repo, commit, linked, own_branch) → MergeVerdict`, `not_on_text`, `PruneError`, `Repo`, `Tally`, `Worktree`, `UNBORN_HEAD`.
- `worktree_branches`: `ahead_text`, `remove_branch_config`, `delete_branch`, `prune_branches`, `BranchDeletion`.

Tests:
- `write_stub(path, body)`, `copy_sourced_libs(root)`, `copy_script_lib_modules(root, *names)`, `run_through_stow_symlink(script, scratch, *args)` — `tests/scripts/stubs.py:23,10,15,28`.
- `toolkit_paths.first_python_that_starts(names)` (:52), `guard_real_ledger()` (:96), `absolutize_import_paths()`, `script_in(root, name)` (:78), constants `TOOLS_DIR`, `LIB_DIR`, `REPO_ROOT` — `tests/scripts/toolkit_paths.py`.
- `parallel_tests.fixed_git_environment(config_path)` — `tests/parallel_tests.py:104`.
- Test class helpers: `HerdrLaneResumeTest.set_agents/set_workspaces/env/lanes/add_lane/run_script/recorded_events` (`test_herdr_lane_resume.py:110-158`); `EntrylessCloseTest.git/merge_fork/workspace_on/assert_refused_changing_nothing` (:611-); `HerdrWorktreeTest.run_herdr_worktree/add_session_row/add_origin_with_default_master` (`test_herdr_worktree.py:83,101,623`); `Lab.lane/merge/merged_lane/ahead_lane/worktree_free_lane/open_lane/make_env` (`test_herdr_worktree_prune.py:142-290`); `HerdrLaneSweepTest.env/add_lane/set_base_commit` (`test_herdr_lane_sweep.py:64-100`).

Dormant scaffolding on these surfaces (facts only):
- `lane_claude` (`toolkit-tools.bash:12`) is read by `herdr-dev:147,149` and `herdr-worktree-watch:162`; `herdr-worktree` and `herdr-lane-resume` do not reference it.
- `herdr-worktree` `bin_dir/detach` and `herdr-worktree-watch` are only checked when `lane` is set (:156-166).
- `tests/scripts/stubs.py` `SOURCED_LIBS` lists `branch-claim.bash`, copied for every script even where the script does not source it (`herdr-lane-resume` and `herdr-lane-sweep` do not source it).
