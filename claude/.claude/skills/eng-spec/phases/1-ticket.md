# Phase 1: Ticket

1. **Get the ticket.** In order: a `/pull-ticket` result in the thread → use it;
   a ticket/spec file path in the argument → read it; a Jira key/URL (argument or
   branch) → **fetch it yourself** per `~/.claude/skills/_shared/jira-ticket.md`
   (read it). Required-ticket caller: no key → ask the user; Jira MCP down → say
   so and stop.

2. **Check for an existing spec** — Glob `docs/plans/**/spec.md`; with a ticket key, also run
   `bash ~/.claude/scripts/tools/resolve-task-dir.sh <KEY>`: a folder it prints (exit 0) is the
   existing task directory. If one
   matches, read it and ask: "Found an existing spec — update it or start fresh?"

3. **Open the task directory** that
   `bash ~/.claude/scripts/tools/resolve-task-dir.sh --home <slug>` prints. **A Jira key always goes in
   the slug** (`RB-512`, `RB-512-invoice-export`). With no key, kebab-case the
   **area** touched plus the date, never the change (`invoice-export-0808`, not
   `fix-slow-invoice-export`). `Write` the ticket **verbatim** to
   `00-ticket.md` per the persistence rule in `jira-ticket.md`. When the
   ticket is one or more files under `~/agent-evals/queue/`, run
   `python3 ~/.claude/scripts/tools/queue_ticket.py <task dir>/00-ticket.md <slug>...`
   in place of that `Write`; a ticket already there stays as it is.

4. **Prior work** (Jira tickets only; skip a queue ticket). Run `python3 ~/.claude/skills/escape/scripts/prod_escape.py candidate <task dir>/00-ticket.md --kind <Jira issuetype> --self <ticket key>`
   and write its output to `<task dir>/prior-work.md`. No output or `no prior work found`: write no file and say that
   one line. Never put it in `00-ticket.md`, and never give it to the goal-blind research.
