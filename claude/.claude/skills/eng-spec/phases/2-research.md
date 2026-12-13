# Phase 2: Goal-blind research (before any design thinking)

5. **Run the goal-blind research script** with the path to
   `00-ticket.md` and the task directory:

   ```bash
   python3 ~/.claude/skills/eng-spec/scripts/goal_blind_research.py \
     --ticket <task-dir>/00-ticket.md --task-dir <task-dir>
   ```

   When Phase 1 read the ticket from a file inside the repo, also pass
   `--source-ticket <repo-relative-path>` so research searches skip it. The script runs
   `spec-questions → spec-leak-check → spec-research` and prints the paths (`01-questions.md`,
   leak check verdict, `02-research.md`). Run it once in the background; read its output at the exit notice.

   **Pass the ticket by path, never inline**, and don't hand-edit `01-questions.md`.

   Exits non-zero with `UNRESOLVED` → a question is entangled with the goal.
   Put it to the user and re-run; don't wave it through.

   **The user cancels while research runs** → stop the script, then delete only
   `<task-dir>/01-questions.md` with a plain `rm <path>` (no flags), and tell the user the
   directory is left for them to remove.

6. **Summarize `02-research.md`, then let the user drill in.** Never step
   through every section in turn.

   **Summary, one message.** Lead with a one-sentence verdict: what the research
   says about the starting state. Then one numbered line per section, in the
   doc's own order, covering every section — never a goal-curated selection.
   Each line says what the section _means_ for this fix, plus any surprise
   against the ticket (a wrong count, a missing piece, something already
   built). End with: "Name section numbers to drill into, or say go on."
   Jump nothing yet.

   **Drill-down, per section the user names.** `nvim-jump` that section's
   anchors in one call, per `~/.claude/skills/_shared/nvim-jump.md`. Then
   explain it in plain words: what it means and why it matters to this fix.
   Never a bare `file.py:func` or line dump. Several sections named at once →
   one jump call with all their anchors, grouped by section in the order named.
   Wait after each drill-down for the next pick or "go on".

   Log whatever an exchange settles (corrected premise, constraint, ruled-out
   direction, spawned decision): create `03-decisions.md` if needed; Phase 5
   appends. Propose nothing yet. "Go on" moves to Phase 3.
