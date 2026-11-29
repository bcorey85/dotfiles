# Acceptance criteria

- **AC1** — A `git push` that the gate can place (the branch too: a push after a `switch` or HEAD-moving `checkout` earlier in the same command and folder is not placed) and that sends the checked-out branch is denied, with a message naming `phase_asks.py list`, when that branch has an unruled phase ask and its open batch holds no user-only ask. (Phase 1)
- **AC2** — The same `git push` passes once each ask is ruled. (Phase 1)
- **AC3** — A batch that holds a user-only ask passes with a note, also when it holds other asks too. The note says the user rules those asks and never suggests a session may log `--by user` without the user's own ruling. (Phase 1)
- **AC4** — Only asks made on the checked-out branch count, and only when that branch is what is pushed: asks of another branch or another repo never deny, and any other push form (another source, a deletion, a tag, `--all`, a push the gate cannot place, a push after a `switch` or HEAD-moving `checkout` earlier in the same command and folder) and any `gh pr create` passes. (Phase 1)
- **AC5** — A store that cannot be read prints a note that names the gate, and the push passes. (Phase 1)
- **AC6** — A notes-only push passes with an unruled ask, and a push in a repo with no phase asks behaves as before. (Phase 1)
- **AC7** — A test in `tests/scripts/test_git_discipline_gate.py` fails before the change and passes after. (Phase 1)
- **AC8** — The change file names the new watch on the ruled share by finding_id, which starts on the merge date, and holds the 5-of-49 and 1-of-49 counts. (Phase 1)
- **AC9** — `bash tests/run.sh` passes.
