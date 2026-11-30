# A check piped into tail lets a commit chained after it run on a failure

Source: ~/agent-evals/queue/a-check-piped-into-tail-lets-a-commit-chained.md

## A check piped into tail lets a commit chained after it run on a failure
## Context
Twice in one orchestrator session a check was piped into tail and a git commit was chained after it with &&. The pipeline took tail's exit code, so the commit ran on a failure. The first time the full suite had 1 failure and 2 errors, and the commit landed; only a moved ref stopped the push. The second time build_research.py refused an empty note, and the commit still ran on the empty template, again saved only by a rejected push.

Lets the toolkit delete: nothing.

## Done when
- The git-discipline gate refuses a Bash command where a git commit follows && after a pipeline whose last stage is tail or head, unless pipefail is set; its deny text names `cmd > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit` as the approved form. A test under tests/scripts/ shows the refusal and shows the pipefail and rc forms pass.

## Comments

none
