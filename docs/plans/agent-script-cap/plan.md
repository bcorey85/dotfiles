# Each Claude Bash call runs in its own memory-capped scope

Queue item `an-ad-hoc-python-script-run-by-an-agent-has-no` (criteria owner `session`).

## Cause

Source: `journalctl -k`, `journalctl --user` and `journalctl` of 2026-11-29, 06:54:44 to 06:56:14 CST.

Proven:

1. The out-of-memory kill was global (`constraint=CONSTRAINT_NONE, global_oom`). Free swap was 12 kB of 4 GB. The
   largest process was python3 pid 838143 at 8.65 GB, the child of `timeout` 838142 and the neighbour of zsh 838122.
   It had `oom_score_adj` 0. The next largest process held 0.50 GB.
2. In the kernel records that survive, the kernel did not kill python3. It killed two Chrome children, 3689196 and
   3689147, of 23 MB and 12 MB, because their `oom_score_adj` is 300. On this machine 300 counts as 9.4 GB
   (30% of memory), which is more than the 8.65 GB of the script. Both Chrome children sat in
   `app-ghostty-surface-transient-1684.scope`, the terminal scope that held herdr.
3. That scope's `OOMPolicy` is `stop`, the user manager's `DefaultOOMPolicy`. systemd logged
   `The kernel OOM killer killed some processes in this unit` for it, stopped all its processes, killed the rest with
   SIGKILL at 06:56:14 after the stop timed out, and logged `Failed with result 'oom-kill'`. This ended herdr and
   every session.

Not proven:

- Which script pid 838143 was, and which agent started it. No record holds its command line.
- That no third process was killed: journald logged `/dev/kmsg buffer overrun, some messages lost`.

So the script used the memory up, and `OOMPolicy=stop` on the terminal scope turned the kill of a 23 MB bystander into
the end of every session.

## Design

| Option | Result |
| --- | --- |
| The herdr launch scripts start each pane in a capped scope | Misses a `claude` started by hand or by herdr's own resume, and needs a restart of every session. A script's kill can also be the kill of the session itself. Files held by other lanes. |
| `OOMPolicy=continue` on the terminal scope | Stops the stop, but gives a script no cap, and the kernel still kills a bystander first. Needs a change in a running scope or the user manager: reserved to the user. |
| A gate that asks for the capped form | Costs an extra step on each ordinary script: fails the Done when. |
| `CLAUDE_CODE_SHELL_PREFIX` | Needs settings.json. Also wraps hooks and MCP servers. |
| `~/.zshenv` puts the zsh of each Bash call in its own capped scope | Chosen. Nothing to do per call, live in running sessions as soon as it lands, and covers subagents, reviewers and background calls, since each Bash call is a `zsh -c` whose parent is a claude process. About 13 ms per call (measured). |

`zsh/.zshenv` sources `scripts/.local/lib/agent-script-cap.zsh`. Measured with a prototype at 200 MB: the script dies
with 137, the shell and its scope go on.

## Scope

- In: `zsh/.zshenv`, new `scripts/.local/lib/agent-script-cap.zsh`, new `tests/scripts/test_agent_script_cap.py`, one
  change file under `docs/changes`, one owner line in `claude/.claude/scripts/CLAUDE.md`.
- Out: settings.json, any unit file, the herdr and lane scripts, every gate.

## Phase Status

- [x] Phase 1: the Bash call's shell moves itself into a capped scope (risk: low)

## Phase 1: the Bash call's shell moves itself into a capped scope

1. `scripts/.local/lib/agent-script-cap.zsh`, with a header comment in the form of `lane-env.zsh`, one function, called
   once and then unfunctioned. It starts with `emulate -L zsh`. Return early, with no output and no change, when any of
   these holds: `CLAUDECODE` is unset or empty; the shell is interactive; `$CLAUDE_PID` is not `$PPID` and
   `/proc/$PPID/comm` is not `claude`; `busctl` is not on PATH; `XDG_RUNTIME_DIR` is unset or
   `$XDG_RUNTIME_DIR/bus` does not exist; then, after the busctl and bus checks, a shell whose `/proc/$$/cgroup` differs
   from `/proc/$PPID/cgroup`. The parent test keeps a zsh nested inside a Bash call, a test scope included, where it is;
   for one that zsh execs as the call's last command (its parent is still claude), a further early return does: the
   shell's cgroup differs from claude's. All checks but the last steps use no subprocess.
2. Raise the shell's `oom_score_adj` to 500 when it is lower (write to `/proc/$$/oom_score_adj`; children inherit it).
   With this a global out-of-memory kill takes an agent's script first, before Chrome (300), claude and herdr (0).
3. Start the scope with one call: `busctl --user --quiet --timeout=1 call org.freedesktop.systemd1
   /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager StartTransientUnit 'ssa(sv)a(sa(sv))'
   agent-script-$$.scope fail 5 PIDs au 1 $$ MemoryMax t <bytes> MemorySwapMax t 0 OOMPolicy s continue CollectMode s
   inactive-or-failed 0`. Then wait until `/proc/$$/cgroup` ends in the scope name: at most 0.5 s, no subprocess
   besides the sleep (use `zselect` from `zsh/zselect`, not an external `sleep`). The unit name must be unused: a pid
   can come back while a background child keeps the older scope open, so add a part that differs, such as
   `$EPOCHREALTIME` digits.
4. The cap is 6G. `AGENT_SCRIPT_MEMORY_MAX` replaces it: digits then K, M or G, more than zero. Any other value: one
   stderr line that names the variable, the value and the form, and the default applies.
5. Fail open on purpose: an agent must never lose its shell to the cap. When the bus call fails or the move is not seen
   in time, print one stderr line `agent-script-cap: this command runs with no memory cap: <reason>` and go on. Nothing
   in the file may change the command's exit code, its stdout or its shell options, or leave a name behind.
6. `zsh/.zshenv` sources `$HOME/.local/lib/agent-script-cap.zsh` when it exists, after the ripgrep export.
7. Owner line in `claude/.claude/scripts/CLAUDE.md`, in the Owners list: the memory cap of an agent's Bash call is
   `scripts/.local/lib/agent-script-cap.zsh`, sourced by `zsh/.zshenv`; a test run's cap is
   `lib/memory_cap_scope.py`.

#### Tests

In `tests/scripts/test_agent_script_cap.py`. The fake Bash call is `zsh -c <script>` with `ZDOTDIR` at the repo's `zsh`
folder, a temp `HOME` whose `.local/lib` links to the repo's, `CLAUDECODE=1` and `CLAUDE_PID` at the test's pid. The
script path reads one environment variable that defaults to the file in the tree.

With a real scope (skipped without zsh or where `systemd_scope.systemd_scope_works()` is False, as in CI), cap 200M,
never more than 400 MB allocated:

- A python script file that allocates 400 MB is killed (exit 137); the shell's next command runs; a background sibling
  started earlier in the same call is alive after the kill; a process of the same session outside the call is alive.
- The same holds for a script started through a nested `sh -c` and `timeout`.
- An ordinary script prints its output, exit 0, and stderr is empty; its own exit code (for example 7) is kept.
- The call's scope has `OOMPolicy=continue`, the cap and no swap, and is gone after the call ends.
- A nested `zsh -c` stays in the call's scope. A zsh in a `systemd-run --user --scope` started by the call stays in that
  scope.
- `oom_score_adj` is 500 inside the call.

With a stub `busctl` first on PATH (run everywhere zsh is, CI included):

- The stub is not called, and stdout, stderr and exit code are those of a plain zsh, for each early return: no
  `CLAUDECODE`, a parent that is not claude, no bus socket, no `busctl` (a PATH without it), interactive.
- The stub's arguments hold the cap in bytes, `MemorySwapMax t 0` and `OOMPolicy s continue`, with the default and with
  an `AGENT_SCRIPT_MEMORY_MAX` of each suffix. A bad value gives the one stderr line and the default.
- A stub that exits 1, and one that exits 0 and moves nothing, each give the one `no memory cap` line, and the command
  still runs with its own exit code.

#### Automated Verification

- [x] Named tests pass: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_agent_script_cap.py test_ripgrep_config.py test_lane_env.py`
- [x] Lint passes: `bash tests/lint.sh tests/scripts/test_agent_script_cap.py`

## Plan Deviations

- Phase 1: ruling 1 (lane session, owner session, 2026-11-29): `OOMPolicy=continue` for terminal scopes is not built here; it changes the user manager and is reported as a step for the user.
- Phase 1: ruling 2 (lane session, owner session, 2026-11-29): a nested zsh that ends a call is exec'd by zsh -c, so its parent is claude and it gets its own same-size scope; accepted, no marker variable (no acceptance criterion changes).
- Phase 1: ruling 3 (lane session, owner session, 2026-11-29): supersedes ruling 2. A cgroup check returns early, so a nested zsh that ends a call stays in the call's scope and the plan follows the code; no acceptance criterion changes.
- Phase 1: ruling 4 (lane session, owner session, 2026-11-29): review asks rejected: no floor on AGENT_SCRIPT_MEMORY_MAX (a very small user-set value such as 1K can kill the call's own shell; reported to the user), and no OOMPolicy fallback for systemd below 253 (fails open with one stderr line).
- Phase 1: ruling 5 (lane session, owner session, 2026-11-29): the review loop ended at its round cap with its last findings applied as ruled fixes; the branch /review after the push reads the finished tree. The block below was written by the loop and restates ruling 3.
- Branch review: ruling 6 (lane session, owner session, 2026-11-29): the saved plan-impact finding with no text was cleared as applied (ruling 3); the smell-reviewer's ask to split the cap parsing out of the function was rejected, since step 1 asks for one function.
- Branch review: ruling 7 (agent-evals-c3, owner session, 2026-11-29): in the Done when, allocates over the cap means the script's own process memory. Writes to /tmp and /dev/shm count against the call's 6G, the call's own shell can be the one killed, and its later steps then do not run; the header and the change file state this. No supervising redesign in this lane.

- 2026-11-29: Adopt plan change. Ruled by the session, not the user at 2026-11-29 18:58.

  The ruling: The plan follows the code: step 1 names the cgroup check, ruling 2 is superseded by the code.

  The disagreement:
  PLAN-IMPACT: yes (block not found in the report; read the report)
