# Main session sits idle for hours after a code run dies on an API overload error, with no retry timer

Source: ~/agent-evals/queue/main-session-sits-idle-for-hours-after-a-code-run.md

## Main session sits idle for hours after a code run dies on an API overload error, with no retry timer
## Context
A code fork and its coder both died on HTTP 529 twice. The main session said it would resume once the API recovered, set no timer, and ended its turn. Nothing woke it until a peer session pinged it 11.6 hours later; it then resumed and the run went on normally. The herdr wake fix covers panes, not a fork inside one session.

## Done when
- When a code fork's completion notice carries an overload or 5xx API error, the session schedules one retry (a timer or Monitor wait) before its turn ends, and reports a blocker only after that retry fails. A test feeds the notice and sees the retry scheduled.

## Comments

none
