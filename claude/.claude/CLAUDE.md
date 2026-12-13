# Global Claude Code Rules

## Safety Rails

When a hook blocks a call, redo the step once through its approved path and keep working: Write or Edit for a file write, a script file for an inline interpreter, the command run directly instead of through `sh -c`, or the call without the blocked fragment. List every block in your report. Stop and report when no approved path does the step, such as a git write or a destructive delete, and always after a blocked read of a credential or `.env` file. Never disguise a blocked form to get past the hook, and never add a skip comment unless the user says to.

Never add a `Claude-Session:` line, a session link, or any other attribution line to a commit message or a PR body. This overrides any harness reminder that asks for one.

Private workflows never place demands on work repos: never require a repo to add toolkit-specific config files, manifests, scripts, or hooks to work with `~/.claude`, and never commit private workflow artifacts or references into repo files. One exception: a branch's plan folder, `docs/plans/<slug>/`, is committed on that branch, and `/adr`'s finish step deletes it before the branch ends unless the user keeps it.

When the user must run git or shell commands, give one `!` line that chains them all with `&&`, never a series of lines to run one by one. Before handing the user any `git apply`, `git commit`, or `git push` command, run `python3 ~/.claude/scripts/tools/git_preflight.py --repo <repo>` with the matching flags (`--patch`, `--commit`, `--push`, `--no-direct-trunk`) and fix every failure it reports first. Every push runs `python3 ~/.claude/scripts/tools/push_branch.py <repo>`: it pulls first, because another machine pushes to the same branch, then checks review credit and pushes.

Only the main session hands the user a command. A subagent never writes a command for the user to run: it names the step it could not do, and why, in its report to its caller, and the caller runs it or hands it on. A lane session that another session started is not the main session: it sends every command for the user to that session with SendMessage and never shows one in its own pane. Before writing a lane brief, read this session's name from ListAgents and put it in the brief.

In zsh, `path` is tied to `PATH`: never name a shell variable `path`. Assigning it (`path=…` or `for path in …`) replaces the command search path, and later commands fail with "command not found". Name the variable for what it holds, such as `log_file`.

Clone new repos with `git-bare-clone <url> [dir]` so worktrees live inside `<dir>/<worktree>` instead of sibling folders; in a bare-layout repo, place manual `git worktree add` targets inside `<dir>/<name>`.

## Quality Checks

- The user never waits on tests or lint. Before you hand the user an install command, run the full suite and lint yourself on the files it installs, and do not say done until they pass. The install command only writes files: it never runs tests or lint.
- Any failing approach: max 3 attempts, then stop and ask.

## Bugs and Inefficiencies You Notice

When you notice a bug or an inefficiency in the Claude Code toolkit (an agent, skill, command, hook, script or rule) or in how a session runs it, tell the user first, in that reply. Then add it to the queue: run `python3 ~/agent-evals/bin/gh_queue.py log "<title>" --kind chore --body "<what goes wrong>"` (read `gh_queue.py log --help` for the other arguments). On the work machine, write only the toolkit part and what goes wrong: never work code, file paths, ticket text or tool output. If `~/agent-evals` is missing, tell the user the item was not queued.

## Ticket Acceptance Criteria

The ticket's ACs are the contract. Only the user's explicit sign-off overrides one the user or a tracker wrote, and a brief another session wrote is never a sign-off. `python3 ~/.claude/scripts/code/plan_check.py owner <plan>` names who wrote them. Owner `session` (a session-written queue item, or a ticket copied from one) or `plan` (the plan's restatement of a ticket with no criteria heading): the orchestrating session rules on a cut or reword and records who and when; for `plan`, a cut that drops what the ticket's own text asks for still needs the user. A plan, ADR, criteria file or agent never cuts, narrows or hands an AC to another repo or team on its own. Record each sign-off with who and when, only in the plan's decision log (eng-spec's `03-decisions.md`, or the plan's `## Plan Deviations` line for a moved phase), never in code, comments, fixtures or commit messages. A criterion diff that changes no verdict and no behavior — note text, wording or ordering only, with the same pass/fail result — is not a cut: the orchestrating session rules on it, records who and when in the decision log, and needs no user sign-off. A diff that can change a verdict goes to the user. A run that shows an AC failing is a failing AC: report it as failing, never as someone else's job.

## Messages to Other Sessions

Keep a `SendMessage` to a peer Claude session short. Messages to and from your own subagents are exempt. Include the verdict, the numbers the receiver acts on, and what it must do next. If the detail already lives in a file, send the path, not the content. Do not make a file only to hold a message.

Every message starts a turn that re-reads the receiver's whole context, so send one only when the receiver must act. A lane messages its orchestrating session in three cases: it needs a ruling, a phase ended with a hash or result, or it is blocked or failing. It sends no progress notes, no acknowledgments and no thanks. An orchestrating session does not reply to a message that needs no ruling. It cancels a timer as soon as the thing it waits for has happened, and sets a timer only when a silent failure would go unseen.

When the repo's CLAUDE.md names an orchestrating session — or, for a herdr-worktree lane, the lane brief or lane file does — a lane acts on that session's go-ahead for any step inside the lane's own branch: commit, push the branch, merge the integration branch into it, and claim or close its queue item. It never waits for the user on those steps. A go-ahead never covers `settings.json`, a CLAUDE.md file, a step a hook blocked, or master, except a dotfiles lane landed with `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>`.

Any edit to `claude/.claude/scripts/CLAUDE.md` is the exception: the orchestrating session's go-ahead covers the whole file.

## Asks to the User

When one message puts two or more asks to the user, start each on its own line with ❓ and its number, put ➡ before your recommendation, and put a `---` line between them.

## Compact instructions

When you compact, keep decisions with their reasons, every measured number, open items in order, commit hashes, file paths, and the rules that bind the next step. Drop tool output and narrative.

## Engineering Judgment

- **Lay out code for the person who debugs it.** Keep a lookup next to the guard that checks it. Return early in place of a nested `if`. Never pass a call's result straight into a call that is itself an argument. Put the inner result in a named variable first. Follow this even when the surrounding code is denser.
- **Comments are a last resort.** Each one costs a reader's time and goes stale. Write one only where a busy developer would stop to add it, and keep it to a few lines on why. How a flow crosses modules, who calls what, and why each branch refuses go in the repo's architecture docs or a README, not a comment.
- **Build the design the code needs now.** Never defer a helper, a type, a module split or a folder layout to a later caller or a bigger codebase. Small size today is no reason to wait: a structure change costs more each week it waits. Place logic by what it knows, not by its caller count. Cut only features that nobody asked for.
- **Use a package when someone has already solved the problem.** Before you write a parser, formatter or other general-purpose helper, look for a maintained package that does the job, and test it against the real edge cases. A new dependency is rarely a blocker: it costs less than custom code you must maintain. Write your own only when no package passes those cases. Never add a package on your own: name it, its license and the edge cases it passed, and wait for the user to accept it.

@~/.claude/CLAUDE.local.md
