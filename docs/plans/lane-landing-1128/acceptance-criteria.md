# Acceptance Criteria — lane-landing-1128

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — One gate command checks a lane branch: suite green on the merged tree, /verify-branch done, a change file per behavior change with its kind fields, rule-meter counts in Result for any rule edit, rule-anchors check clean. Pass: merge and push master (pull_keep_index first). Fail: print each failed check, no merge.
- **AC2** — Excluded files still go to the user: settings.json, every CLAUDE.md, orchestration.md, and the safety gates (bash-safety-gate, git-discipline-gate, write-edit gate). A branch touching one never auto-merges.
- **AC3** — git-discipline-gate lets the gate's own push through, and no other master push.
- **AC4** — Tests in tests/scripts/ cover pass, each failed check, and an excluded-file branch.
- **AC6** — A lane branch whose changes sit only under the toolkit scripts, their tests and the change notes, with every check green, lands on master with no user step.
- **AC7** — A branch that changes any path outside that class stops with a distinct exit status and a printed line telling the user how to land it by hand; nothing is merged.
- **AC8** — When several checks fail, every failed check is printed by name, the suite is reported as not run with the count of failed checks, and nothing is merged.
- **AC9** — Every run that does not land leaves the remote master exactly as it was.
- **AC10** — The checks judge the exact commit that would be pushed, including a moved master merged in; if the push is rejected because master moved again, the path and file checks run again on the new result.
- **AC11** — Which paths may land is read from master's committed list, so a lane cannot widen its own class by editing the list in its branch.
- **AC12** — When master's list of landable paths is missing or has a malformed line, the branch goes to the user and nothing lands.
- **AC13** — When the agent-evals checker is missing, the kind-field check reports "not checked", and nothing lands.
- **AC14** — A lane whose reviewed tree is not the one being landed (an unreviewed commit pulled from another machine, or a merge left by an earlier gate run) fails the /verify-branch check and is told to rerun /verify-branch.
- **AC15** — A branch that edits a rule or prompt file (agents, skills, rules, top-level claude markdown) never lands through the gate, because the gate cannot yet read meter evidence; the failure says so.
- **AC16** — An edit to the scripts CLAUDE.md that touches only owner lines lands through the gate; any other edit to it goes to the user.
- **AC17** — A branch that edits the gate itself, its path list, the push gate, the safety gates, the suite receipt tool or the suite entry script goes to the user.
- **AC18** — The gate refuses to run from a lane's copy, or when its own file or any file it trusts differs from the main checkout's committed copy, and names the offending files.
- **AC19** — Only the plain form `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>` (with optional base and remote) is let through; wrappers, variables, interpreter options, launchers, a lane-copy path or a missing target are denied; the reader is land_lane.py's: a run it does not see (such as through a variable, a substitution, env -S, a joined -m, a path built by an expansion, or a program it does not model) is not denied; the committed script still runs AC18's checks, an altered copy or environment need not.
- **AC20** — A coder agent running the gate is denied; the reader is land_lane.py's: a run it does not see (such as through a variable, a substitution, env -S, a joined -m, a path built by an expansion, or a program it does not model) is not denied; the committed script still runs AC18's checks, an altered copy or environment need not.
- **AC21** — Running land_lane.py from a session is still denied, and the denial points to the gate command.
- **AC22** — A direct push of master from a session is still denied.
- **AC23** — A lane that holds nothing master lacks reports "nothing to land", pushes nothing and exits success; a lane that is the main checkout itself stops.
- **AC24** — With the local-suite switch on, the existing land_lane tests pass with their bodies unchanged. With it off, the default, land_lane starts no local suite and lands only on a green script-tests run for the exact merged sha; every other check land_lane makes behaves as before. Every consumer of the notes-path list behaves exactly as before.
- **AC26** — When the push is rejected because master moved, the gate retries at most three times in all, then stops with nothing landed and says master moved during every attempt.
- **AC27** — When the push succeeds but the pull of the main checkout fails, the gate exits 4 (never 1 or 3, so a caller does not rerun), prints `master pushed <hash>; main checkout pull failed: <cmd>`, and master keeps the pushed commit.

## Manual only

- **AC5** — Proposed CLAUDE.md wording for the global and agent-evals rules goes to the orchestrator; the lane does not edit them.
  Process rule: no test can observe who was sent what; checked by reading the lane's hand-off and the diff for untouched CLAUDE.md files.
- **AC25** — `merge_gate.py --help` prints usage, steps and exit codes and exits 0; no automated test can judge that the wording is useful to a reader.
