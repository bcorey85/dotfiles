---
type: "Change"
change_type: "added"
title: "Each Claude Bash call runs in its own memory-capped scope"
description: "zsh/.zshenv sources scripts/.local/lib/agent-script-cap.zsh, which moves the shell of each Claude Code Bash call into a transient systemd scope capped at 6G (AGENT_SCRIPT_MEMORY_MAX overrides) with no swap, so a script whose own memory passes the cap is killed alone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T18:24:09-06:00"}
seq: 12
kind: "fix"
components: ["script/agent-script-cap"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_agent_script_cap.py::RealScopeTest::test_script_over_the_cap_is_killed_alone"
asked: ""
proof: ["tests/scripts/test_agent_script_cap.py::RealScopeTest::test_script_over_the_cap_is_killed_alone", "tests/scripts/test_agent_script_cap.py::RealScopeTest::test_ordinary_script_prints_with_no_stderr_and_keeps_its_exit_code", "tests/scripts/test_agent_script_cap.py::StubBusctlTest::test_failing_busctl_gives_one_no_cap_line_and_the_command_runs"]
unmeasured: "The real-scope tests are skipped where no systemd user scope with a memory cap runs, so GitHub runs only the stub busctl tests. The shell's own memory is not capped separately from its scripts. Writes to tmpfs (/dev/shm, and /tmp where it is tmpfs) count against the call's 6G; a call that fills them past the cap can have its own shell killed, and its later steps then do not run."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

New `scripts/.local/lib/agent-script-cap.zsh`, sourced by `zsh/.zshenv` after the ripgrep export. In a non-interactive
zsh whose parent is claude (`$CLAUDE_PID` or `/proc/$PPID/comm`), with `CLAUDECODE` set, `busctl` on PATH, a user bus
socket and the same cgroup as its parent (a zsh exec'd as a call's last command is already out of it and stays where
it is), it raises `oom_score_adj` to 500 and moves the shell into the transient scope `agent-script-<pid>-<time>.scope`
with `MemoryMax` 6G (`AGENT_SCRIPT_MEMORY_MAX`: digits then K, M or G), `MemorySwapMax` 0 and `OOMPolicy=continue`.
Children inherit the scope. Writes to tmpfs (/dev/shm, and /tmp where it is tmpfs) count against the call's 6G; when they pass it, the
call's own shell can be the one killed, and its later steps do not run. Fail open: when the modules, the bus call or the move fails, one stderr line
`agent-script-cap: this command runs with no memory cap: <reason>` is printed and the command runs with no cap. With no
busctl or no user bus it runs with no cap and no line. A bad `AGENT_SCRIPT_MEMORY_MAX` prints one line and 6G applies. Owner line added in `claude/.claude/scripts/CLAUDE.md`.

## Evidence

On 2026-11-29 a python3 of 8.65 GB used up the machine's memory. The kernel killed two Chrome children in the terminal
scope that held herdr, and that scope's `OOMPolicy=stop` ended every session. Which script it was is not proven. A
prototype at 200 MB killed only the script (exit 137) and left the shell and its scope running.

## Result

`tests/scripts/test_agent_script_cap.py`: with a real scope at 200M, `test_script_over_the_cap_is_killed_alone` and
`test_script_started_through_nested_sh_and_timeout_is_killed_alone` end with status 137 while the next command, a
background sibling and a process outside the call survive. `test_ordinary_script_prints_with_no_stderr_and_keeps_its_exit_code`
keeps stdout, empty stderr and exit codes 0 and 7. With a stub busctl, each early return but the cgroup check leaves
stdout, stderr and exit code equal to a plain zsh.
`test_zsh_in_a_scope_started_as_the_calls_last_command_stays_in_that_scope` checks, with a real scope, that a zsh
stopped by the cgroup check stays in its scope. And `test_failing_busctl_gives_one_no_cap_line_and_the_command_runs` and
`test_busctl_that_moves_nothing_gives_one_no_cap_line_and_the_command_runs` give the one line.

## Watch

None: no intake number counts killed scripts. Read the next `no memory cap` stderr lines in agent sessions.

## Back-out

Delete `scripts/.local/lib/agent-script-cap.zsh`, `tests/scripts/test_agent_script_cap.py`, the `source` block in
`zsh/.zshenv` and the owner line in `claude/.claude/scripts/CLAUDE.md`.
