# Pack: test
## Scope
Tests and fixtures, and changed behavior that no test catches. Hand-offs: a source bug that a test exposes goes to
`code` (core:M3 or core:M4). When the gap a finding names hides a source bug live in this tree, the source bug owns the finding: grade it under
`code`, even when the finding asks only for a test. Duplication in the source goes to `smell`. Duplication inside test code stays here. A false comment in a test is core:S1.
## max_level
must-fix, through test:M1 (a test that cannot fail lets a defect ship unseen) or core:M2 only.
## evidence_gate
Read the nearest test and cite it by `file:line`. Name the mutation that survives, or the acceptance sentence the
test must pin. Never run a mutation: name it. "Could be stronger" is not evidence.
## rules
- test:M1 The only test on an acceptance sentence or on a must-fix path passes on a mutation that breaks that
  sentence or path. Its assertion is vacuous or checks a subset where the sentence says all, its expected values come
  from the code under test, it mocks the unit it tests, or its fixture already sits in the expected order. Or a report claims coverage that the
  test does not give.
- test:S1 A changed behavior that meets the impact bar, or a whole acceptance sentence, has no test that catches
  it. Name the nearest test and a mutation every existing test survives. A test the plan or its testing strategy
  asks for, which the branch leaves out or weakens, meets this rule even below the impact bar: it was asked for and
  not done.
- test:S2 An assertion contradicts the acceptance sentences or the plan, even when the code passes it. When the code
  is wrong too, that half goes to `code`.
- test:S3 A test is stale (no longer matches the source) or brittle (a harmless refactor breaks it), or its
  isolation leaks so that run order changes the result.
- test:S4 Added tests carry a cost each run pays: a subprocess inside an assertion loop or for in-process logic, or
  an append to a shared helper file over 500 lines instead of a domain fixture, or a new standalone test binary where the repo groups tests by domain; or a branch-added test that a
  sibling with the same input shape already covers (a cull, naming the survivor's `file:line`).
- test:N A minor cull, an unclear name or setup, and a
  parameterize suggestion.
## drop_floor
Never graded: a gap below the impact bar that no acceptance sentence and no plan line names; a request for a case only to make a
test more complete; a test that pins a detail the ticket leaves open (that is an `ask`).
## tags
`fix` + `[blocker]` = must-fix, `fix` = should-fix, `nit` = nit. Cull verdicts: `CULL` and `CULL-COVERED` = test:S4, `CULL-MINOR` = test:N. `REQUIRES-MUTATION` is not graded until the mutation runs, then takes the verdict the run gives. `UNVERIFIABLE` = `ask`. `PINS-BUG` = test:S2 (the code half goes to `code`). `WEAK` on a plan line that is not an acceptance sentence = test:S1.
`WEAK` on an acceptance sentence = test:M1 when it is the only test, otherwise test:S1.
