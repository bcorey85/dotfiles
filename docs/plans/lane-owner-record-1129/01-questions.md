# Research Questions

1. What fields does a lane file in the herdr-lanes state folder hold, who writes each field, and where is the format read and written (including `lane_list.py` and any lane entries module)?
2. How does `herdr-worktree` create a lane file, and how does it carry the calling session's identity, name or brief text into that file?
3. How does `herdr-lane-resume` work: its verbs and options, how it reads a lane file, and how it rewrites or closes one?
4. How does `lane-status` and any other lane listing find open lanes, and what does each print per lane?
5. How do the scripts learn which sessions are live, and what name and id does each source give for a session (ListAgents, herdr-api, session registry)?
6. What happens to session names and ids when herdr restarts a server or resumes a session with `claude --resume`, as far as the code and state files show?
7. How does `herdr-wake-limited` find idle or done Claude panes, read a transcript's last record, decide a turn was cut off, send a prompt, and record once-only state?
8. What helpers exist for deciding whether a transcript ends mid-run or on an API error (`script_utils`, `api_error_stop`, `herdr_agents`), and how do callers use them?
9. How do `herdr-lane-sweep`, `herdr-worktree-watch` and `herdr-phase-change` read lane files and use the "report to" or brief text of a lane?
10. What test patterns exist for the lane scripts (`test_herdr_worktree.py`, `test_herdr_lane_resume.py`, `test_lane_status.py`, `test_lane_list.py`, `test_lane_entries.py`, `test_herdr_wake_limited.py`)? How do they fake the herdr API, the state folder and live sessions?
11. How do the lane scripts and the systemd/LaunchAgent installers (`install/herdr-wake-limited`) handle errors, missing herdr, and unreadable lane files?
12. Which skills, agents, docs or rules mention lane files, `reports_to`, orchestrator names or lane resume, and what do they say?

## Exploration Map

- `scripts/.local/bin/herdr-worktree` — lane creation and lane file writing
- `scripts/.local/bin/herdr-lane-resume` — lane reopen and close
- `scripts/.local/bin/lane-status` — lane listing
- `scripts/.local/bin/herdr-lane-sweep`, `herdr-worktree-watch`, `herdr-phase-change` — other lane file readers
- `scripts/.local/bin/herdr-wake-limited` — transcript-stop detection and prompting
- `scripts/.local/lib/lane_list.py`, `scripts/.local/lib/lane-env.zsh` — shared lane helpers
- `claude/.claude/scripts/lib/` — session registry, transcript and API error helpers
- `tests/scripts/` — lane and herdr test files
- `install/herdr-wake-limited` — scheduling of the wake script
- `claude/.claude/skills/` and `claude/.claude/agents/` — mentions of lanes and orchestrators
