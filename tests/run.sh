#!/usr/bin/env bash
# Lints first (tests/lint.sh, including duplicate_code.py; a missing ruff stops the run), then runs every unit test
# under tests/, one process per test file, nproc at a time, then checks the real review-gate folder for new keys under
# the run's temp folder. The tests run even when the lint fails.
# A failed step (lint, tests, review-gate-state) is named on the last line, and the exit is non-zero.
# `REAL_PLANS=1 bash tests/run.sh` also parses every real plan under ~/dev.
# When every change against the merge base with origin/master is a .md file under claude/.claude/skills/ or
# claude/.claude/agents/ (tests/changed_scope.py), only the test files that read such a file run; the run says so.
# Each run that keeps the work tree unchanged from start to end leaves a suite receipt for that tree
# (claude/.claude/scripts/tools/suite_receipt.py), so a merge check can skip a second run on the same tree.
# `bash tests/run.sh --part I/N --report FILE` runs one part of the split GitHub run (tests/suite_parts.py): no scope
# question, no receipt. Any other argument prints a usage line and exits 2 before any step.
set -euo pipefail

partSpec=""
reportFile=""
if [ "$#" -gt 0 ]; then
    if [ "$#" -eq 4 ] && [ "$1" = "--part" ] && [ "$3" = "--report" ]; then
        partSpec="$2"
        reportFile="$4"
    else
        echo "usage: bash tests/run.sh [--part I/N --report FILE]" >&2
        exit 2
    fi
fi

repoRoot="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repoRoot"

# The gates under test pass everything while the session switch that turns hooks off is set, and tests
# expecting no live session fail when the caller's session id leaks in.
unset CLAUDE_SKIP_HOOKS
unset CLAUDE_CODE_SESSION_ID

lintStatus=0
"$BASH" "$repoRoot/tests/lint.sh" || lintStatus=$?
lintMissingRuffStatus=2
if [ "$lintStatus" -eq "$lintMissingRuffStatus" ]; then
    exit 1
fi

# The tree is taken after the lint, which edits no file, so a machine with no ruff stops before any python3 call.
receiptScript="$repoRoot/agent-toolkit/claude/.claude/scripts/tools/suite_receipt.py"
if [ ! -f "$receiptScript" ]; then
    receiptScript="$HOME/.claude/scripts/tools/suite_receipt.py"
fi
startTree=""
if [ -z "$partSpec" ] && [ -f "$receiptScript" ]; then
    startTree="$(python3 "$receiptScript" tree "$repoRoot")" || startTree=""
fi

gateStatus=0
gateKeys=""
if [ -f "$repoRoot/tests/review_gate_unchanged.py" ]; then
    gateKeys="$(python3 "$repoRoot/tests/review_gate_unchanged.py" snapshot)" || gateStatus=1
fi

# The tests get their own temp root, so only this run's repos can trip the gate check. The slot folder stays where
# parallel_tests picks it without TMPDIR, so the machine-wide worker cap holds.
runTmp="$(mktemp -d)"
trap 'rm -rf "$runTmp"' EXIT
slotDir="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import parallel_tests; print(parallel_tests.slot_folder())' "$repoRoot/tests")"

testFiles=()
scope=full
if [ -z "$partSpec" ]; then
    scope="$(python3 "$repoRoot/tests/changed_scope.py" scope)" || scope=full
fi
if [ "$scope" = "markdown-only" ]; then
    while IFS= read -r keptFile; do
        testFiles+=("$keptFile")
    done < <(python3 "$repoRoot/tests/changed_scope.py" kept)
    echo "markdown-only change: skipped the unit tests; ran only the ${#testFiles[@]} test files that read a skill or agent file"
fi

testStatus=0
if [ -n "$partSpec" ]; then
    TMPDIR="$runTmp" SUITE_SLOT_DIR="$slotDir" python3 "$repoRoot/tests/suite_parts.py" run "$partSpec" "$reportFile" || testStatus=1
else
    TMPDIR="$runTmp" SUITE_SLOT_DIR="$slotDir" SUITE_SUMMARY_FILE="$runTmp/suite-summary.json" python3 "$repoRoot/tests/parallel_tests.py" ${testFiles[@]+"${testFiles[@]}"} || testStatus=1
fi

if [ "$gateStatus" -eq 0 ] && [ -f "$repoRoot/tests/review_gate_unchanged.py" ]; then
    python3 "$repoRoot/tests/review_gate_unchanged.py" compare "$runTmp" <<<"$gateKeys" || gateStatus=1
fi

failedSteps=()
[ "$lintStatus" -eq 0 ] || failedSteps+=(lint)
[ "$testStatus" -eq 0 ] || failedSteps+=(tests)
[ "$gateStatus" -eq 0 ] || failedSteps+=(review-gate-state)

# A receipt that cannot be written only costs a later rerun, so it warns and never changes the run's result.
runStatus=0
[ "${#failedSteps[@]}" -eq 0 ] || runStatus=1
if [ -n "$startTree" ]; then
    python3 "$receiptScript" record "$repoRoot" --tree "$startTree" --exit "$runStatus" --scope "$scope" \
        --summary "$runTmp/suite-summary.json" || echo "warning: no suite receipt was written for this run"
fi

if [ "${#failedSteps[@]}" -gt 0 ]; then
    echo "FAILED: ${failedSteps[*]}"
    exit 1
fi
