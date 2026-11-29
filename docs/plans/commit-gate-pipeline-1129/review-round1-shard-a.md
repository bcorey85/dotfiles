VERDICT: NEEDS CHANGES (1 blocker, 2 gap)

- BLOCKER Phase 1 §4: two Refused rows (`a | tail && for ...; do git commit; done`, `a | tail && bash <<EOF` body) cannot be refused by the design: group_depth_change counts only `( )` and `{ }`, so the `;` or newline before the body ends the chain. With the whole chain inside the loop or heredoc body the row is refused. 4 body forms pass (for, while, if, shell heredoc); `for ...; do a | tail; done && C` and `if a; then b | tail; fi && C` also pass.
- GAP Decision 3 and §4 Passed: `b || a | tail && C` and `x || { a | tail; } && C` are listed as passing, but AC1's text refuses them.
- GAP Decision 5 and §1: pipefail really on, yet refused: `set -o PIPE_FAIL`, `pipe_fail`, `PIPEFAIL`, `zsh -o pipe_fail -c`, `unsetopt NO_PIPE_FAIL`, `emulate -R zsh -o pipefail`, `shopt -so pipefail`.
- NIT §1 with_closers_joined: prefix or whole-text match not said; only a prefix match fits `{ a | tail -2; } 2>&1 && C`.
- NIT §1 pipefail_states: which pipe part of a `set` step is read; a `set` in a pipeline stage runs in a subshell.
- NIT Constraints against §8: 619 is given over 17,231 and over 43,478 commands.
