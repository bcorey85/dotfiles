# Decisions: hillclimb queue bar and cut count

- 2026-11-29, agent-evals-c3: HC14 and HC15 counts stand as read by hand, both readings reported. It did not reread
  the replies. No effect is claimed for HC15 under the lenient reading, and three runs per arm is not proof either way.
- 2026-11-29, agent-evals-c3: the queue-bar pair lands alone, ahead of the report pair.
- 2026-11-29, session dotfiles-hillclimb-bar: correction of a record. The fix run
  `review-script-20261129T212133-efac83` in agent-evals was launched by this lane's code-fork agent with
  `--user-ruled 1 --user-ruled 2`. The user ruled on neither finding. Session dotfiles-hillclimb-bar ruled on both:
  1. `bin/rule_meter_retro.py:14`: replace the PART_HEADING pattern. Accepted by the session.
  2. `bin/test_rule_meter_hillclimb.py:685`: use the local `row` in two f-strings. Accepted by the session.
  The wrong ruler stands in three records of that run, none of them edited: `launch.json` (`user_ruled`),
  `prompt.txt` (`user-ruled`, `user-ruled-at`) and `coder-briefs/coder0/issues.txt` (items 1 and 2).
  `ruling-correction.json` in the run's folder names them. The run ended with status
  critical-blocker, its fix pass was put back and it gave no review credit. The credit of the branch comes from later
  runs launched as session-ruled, with no user ruling in their launch records.
