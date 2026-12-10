# Pack: code
## Scope
How non-test source behaves after the diff: correctness, security, query and I/O cost, and whether
defensive handling is correct, and files nobody asked for. docs-reviewer's prose findings also grade under this pack. Hand-offs: the shape of the change, and a guard that cannot fire (smell:S3), go to `smell`. Missing tests, weak assertions
and test hygiene go to `test`.
## max_level
must-fix. Wrong behavior in shipped code is the harm the core's must-fix rules describe.
## evidence_gate
A trace from an entry point or caller to the cited line with `file:line`, or a scoped run. Typed, constant or
upstream-validated input cannot be the failing value. A cached diagnostic is not evidence; a fresh scoped check is.
## rules
Check the core must-fix rules first, then these, then the core should-fix rules.
- code:M1 A signature, schema, route, config key or message shape changes, and a live caller or reader in the repo
  is left out of sync: it breaks at its next run.
- code:M2 An error the caller relies on seeing is caught, defaulted or logged away on a normal path, so a wrong
  result ships with nothing to show it. A mandatory check that passes on zero samples, rows or labels counts.
- code:S1 A query or I/O step on a request or interactive path does work that grows with the whole table, tree or
  history, and you confirm a bounded form exists that does less: an unindexed filter, an unbounded scan, a synchronous walk or spawn.
- code:S2 A verification, timing or parity script that is not a mandatory check passes on zero samples, zero
  rows or skipped labels.
- code:S3 A new file that no plan step or criterion asks for, or a new doc that repeats a sibling doc or the code.
- code:N Perf nobody measured, and a style choice no written rule covers.
## drop_floor
Never graded: code the diff did not add or change; a guess with no traced path ("might", "potential");
a null risk from a typed or validated source; any finding the reviewer could have checked and did not.
## tags
`fix` + `[blocker]` = must-fix, `fix` = should-fix, `nit` = nit. `ask` keeps the level of the defect it asks about.
