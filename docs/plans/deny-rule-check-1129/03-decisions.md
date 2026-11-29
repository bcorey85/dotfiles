# Design Decisions — deny-rule-check-1129

Every choice below was ruled by this lane session on 2026-11-29, under the orchestrating session's brief. No choice changes a Done when line.

- **D1 Wiring: calibration_guard.py.** It prints plain text, which reaches the session as context, and it runs on every session start through hook-python. emit_orchestration.py prints one JSON document and skips agent seats. warn-skip-hooks.sh is bash, comes from another package, and prints a JSON systemMessage only on its own condition.
- **D2 Clone: the module's real path.** `~/.claude` is a symlink into the dotfiles clone here; elsewhere stow links the scripts folder. Both resolve to the clone's `claude/.claude`. No path is hardcoded.
- **D3 Tracked copy: HEAD and the merge base with origin/master.** HEAD alone misses a deletion that a local commit swept in. origin/master alone reports a rule another machine pushed and this clone has not pulled. A rule dropped on purpose is reported until its commit is pushed.
- **D4 settings.local.json.** `.gitignore` excludes it, so it has no tracked copy. Its rules count as live, so a moved rule is not missing.
- **D5 Live folder.** session_registry owns the config folder override.
- **D6 Broken live file.** Claude Code does not apply such a file, so its rules are not in force. The note says which file, and the rules only it held are named as missing.
- **D7 No live settings.json.** The hook itself is wired there, so without it no session runs the check.
- **D8 Fail open.** The check must never fail a session start; stderr keeps the failure visible to the hook log.
- **Review stop, 2026-11-29, ruled by this lane session.** The review reached its cap after 2 fix rounds. Both docs findings and the owner-line wording were accepted and fixed in a resume; no criterion changed.
- **D4 kept, 2026-11-29, ruled by this lane session under the brief.** A reviewer read in the Claude Code binary that the home config folder's `settings.local.json` is not user-wide. The brief names it as a live file, so a rule moved there stays no finding. Put to agent-evals-c3 in the final report.
- **D4 overturned, 2026-11-29, ruled by agent-evals-c3 (session 74021271), not the user.** The earlier D4 line and the "D4 kept" line no longer hold: only the live `settings.json` counts. The Claude Code settings docs (code.claude.com/docs/en/settings) list it as the only user-wide file and `settings.local.json` as one project's, so a rule moved to the home copy is not in force, and counting it hides a lost rule. In AC1, "live permissions.deny lists" means the list of each live file that applies in every project; AC1's text stays.
- **Git failure stays silent, 2026-11-29, ruled by this lane session, not the user.** The branch review asked for a stderr line when git fails or times out inside a clone. Rejected: no session hit it, the brief asks for no error noise, `git_output`'s None is the contract the plan names, and the owner of `git_output` is another lane's file. No criterion changes. The limit stands: a git call over 2 seconds gives a silent or partial check.
