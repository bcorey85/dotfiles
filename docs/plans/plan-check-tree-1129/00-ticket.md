# Plan check reads the tree: ban greps, named paths, broken importers

Source: ~/agent-evals/queue/plan-check-runs-each-ban-grep-on-the-base-tree.md
Source: ~/agent-evals/queue/plan-check-flags-a-named-path-or-symbol-the-tree.md
Source: ~/agent-evals/queue/plan-check-flags-a-phase-that-breaks-an-importer.md

## Plan check runs each ban grep on the base tree

## Context
`bin/escape_sweep.py` groups 4 of 111 readable escapes (rows 67, 73, 74, 75 of `data-ingest/escape-text.jsonl`, Nov 23–24) as a ban grep in Automated Verification that matched a surviving line, so the step could never pass. Plan review found them by running the grep.

Lets the toolkit delete: nothing.

## Done when
`plan_check.py check` runs each `! rg` item of Automated Verification on the base tree and fails when a hit lands in a file no phase lists. A test fails on a plan shaped like row 67.

## Plan check flags a named path or symbol the tree contradicts

## Context
`bin/escape_sweep.py` groups 4 of 111 readable escapes (rows 10, 23, 36, 37 of `data-ingest/escape-text.jsonl`, Nov 23) as a plan that names a path or function that does not exist, names the wrong config file, or marks new a component that exists. Plan review found each one by reading the tree. `coder_packet.split_named_paths` already splits a phase's backticked paths into existing and new, but only when the coder starts, and nothing compares that split with what the plan claims.

Lets the toolkit delete: the plan-reviewer's existence lookups for named paths.

## Done when
`plan_check.py check` fails on a plan that names, outside a Changes Required entry marked new, a backticked path absent from the repo, and on a path marked new that exists. A test pins each case, shaped on rows 10 and 36.

## Plan check flags a phase that breaks an importer outside its file list

## Context
`bin/escape_sweep.py` groups 6 of 111 readable escapes (rows 2, 15, 31, 39, 45, 46 of `data-ingest/escape-text.jsonl`, Nov 23) as a phase that cannot commit green: it deletes or changes a helper, type or signature that a file outside its list still imports. It is the largest toolkit sub-class. Plan review caught each by grepping importers by hand.

Lets the toolkit delete: the plan-reviewer's manual importer sweep.

## Done when
`plan_check.py check` greps the repo for each symbol a phase's Changes Required entry deletes, renames or re-signs, and fails when an importer sits outside every file that phase lists. A test fails on a plan shaped like row 39 and passes once the importer joins the list.

## Comments

none
