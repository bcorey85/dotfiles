# Acceptance Criteria — code-launch-gate-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A Skill code launch (fresh or resume) on a plan whose code fork from this session is still running is denied with a message to use SendMessage to that fork instead. A test starts a fake live fork for a plan, then a second launch on it, and sees the deny; a launch after the fork ends passes.
- **AC2** — A fork that finished and was then woken by SendMessage counts as running, so a second launch on its plan is denied.
- **AC3** — The deny names the running fork's agent id (every id when several run) and the plan, says to send the feedback with SendMessage, and says to TaskStop the fork first to replace it; the same launch is denied again on every retry while the fork runs.
- **AC4** — The same plan written relative, absolute or through a symlink is recognised as one plan.
- **AC5** — A launch passes when the running fork belongs to another plan or another session, when the other skill is launched, when a subagent makes the call, when the earlier run was foreground, or when the plan file is only named inside free text.
- **AC6** — A launch passes when the gate cannot tell: no plan path in the args (no args, or a pathless resume), no readable session start, or a fork whose last record is older than the session's start (a crashed fork).
- **AC7** — A fork that was stopped by the user, interrupted, hit an API error, ended its turn, or delivered its hand-back no longer blocks a launch, while a fork between a text record and its tool call still does.
- **AC8** — A broken hook event or an unreadable transcript never blocks a launch: the gate prints no decision and, for a broken event, one stderr line naming the gate; with hooks skipped it does nothing.
