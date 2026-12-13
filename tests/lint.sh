#!/usr/bin/env bash
# The one lint entry point: tests/run.sh and a coder both call it.
#   bash tests/lint.sh                 the whole lint of the suite
#   bash tests/lint.sh <file.py>...    only those files: ruff check, ruff format --check, toolkit_lint and
#                                      test_quality, plus C901 and duplicates touching the named toolkit scripts;
#                                      other arguments are skipped
# The whole lint is the ruff rules in ruff.toml, ruff format --check, the repo-wide C901 complexity gate across all
# toolkit scripts, toolkit_lint.py (owner rules, hook safety, scripts/CLAUDE.md hygiene, dead scripts, per-folder line
# ratchet), test_quality.py, and duplicate_code.py. A failing run ends with `lint failed: <step> (<count>), ...`,
# where <count> is `N errors`, `1 error` or `failed, no error count`.
# Exit: 0 clean, 1 a lint failure, 2 ruff is not installed (run.sh stops the run on 2).
set -euo pipefail

callerDir="$PWD"
repoRoot="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repoRoot"

if ! command -v ruff >/dev/null 2>&1; then
    echo "ruff not installed: install it (pacman -S ruff, brew install ruff or pipx install ruff) and rerun" >&2
    exit 2
fi

lintStatus=0
failedSteps=()
stepLog="$(mktemp)"
trap 'rm -f "$stepLog"' EXIT

# runStep <step name> <ruff args>...: streams ruff's output and records a failed step for finish.
runStep() {
    local stepName="$1"
    shift
    local stepExit=0
    ruff check --no-cache "$@" | tee "$stepLog" || stepExit="${PIPESTATUS[0]}"
    if [ "$stepExit" -eq 0 ]; then
        return 0
    fi
    lintStatus=1
    local errorCount
    errorCount="$(sed -n 's/^Found \([0-9][0-9]*\) errors\{0,1\}\..*/\1/p' "$stepLog" | tail -n 1)"
    case "$errorCount" in
        "") failedSteps+=("$stepName (failed, no error count)") ;;
        1) failedSteps+=("$stepName (1 error)") ;;
        *) failedSteps+=("$stepName ($errorCount errors)") ;;
    esac
}

# runFormatStep <step name> <ruff args>...: checks formatting and records a failed step for finish.
runFormatStep() {
    local stepName="$1"
    shift
    local stepExit=0
    ruff format --check --no-cache "$@" | tee "$stepLog" || stepExit="${PIPESTATUS[0]}"
    if [ "$stepExit" -eq 0 ]; then
        return 0
    fi
    lintStatus=1
    local fileCount
    fileCount="$(sed -n 's/^\([0-9][0-9]*\) files\{0,1\} would be reformatted.*/\1/p' "$stepLog" | tail -n 1)"
    case "$fileCount" in
        "") failedSteps+=("$stepName (failed, no error count)") ;;
        1) failedSteps+=("$stepName (1 error)") ;;
        *) failedSteps+=("$stepName ($fileCount errors)") ;;
    esac
}

# runPythonLint <step name> <script path> <args>...: runs a python lint check and records failures like runStep.
runPythonLint() {
    local stepName="$1"
    local scriptPath="$2"
    shift 2
    if [ ! -f "$scriptPath" ]; then
        return 0
    fi
    local stepExit=0
    python3 "$scriptPath" "$@" | tee "$stepLog" || stepExit="${PIPESTATUS[0]}"
    if [ "$stepExit" -eq 0 ]; then
        return 0
    fi
    lintStatus=1
    local errorCount
    errorCount="$(sed -n 's/^Found \([0-9][0-9]*\) errors\{0,1\}\..*/\1/p' "$stepLog" | tail -n 1)"
    case "$errorCount" in
        "") failedSteps+=("$stepName (failed, no error count)") ;;
        1) failedSteps+=("$stepName (1 error)") ;;
        *) failedSteps+=("$stepName ($errorCount errors)") ;;
    esac
}

# The last line a session reads: which steps failed, so a failure never scrolls past as a pass.
finish() {
    if [ "$lintStatus" -ne 0 ]; then
        local joined
        joined="$(printf '%s, ' "${failedSteps[@]}")"
        echo "lint failed: ${joined%, }"
    fi
    exit "$lintStatus"
}

if [ "$#" -eq 0 ]; then
    ruffTargets=(claude/.claude/scripts claude/.claude/skills scripts/.local/lib tests/scripts tests/duplicate_code.py)
    for extra in tests/test_quality.py tests/toolkit_lint.py; do
        if [ -f "$repoRoot/$extra" ]; then
            ruffTargets+=("$extra")
        fi
    done
    runStep "ruff rules" "${ruffTargets[@]}"
    runFormatStep "ruff format" "${ruffTargets[@]}"
    runStep "complexity gate" --select C901 claude/.claude/scripts claude/.claude/skills
    runPythonLint "toolkit lint" "$repoRoot/tests/toolkit_lint.py"
    runPythonLint "test quality" "$repoRoot/tests/test_quality.py"
    runPythonLint "duplicate code" "$repoRoot/tests/duplicate_code.py"
    finish
fi

# Relative arguments are the caller's: resolve them against the caller's folder, since the lint runs from the root.
givenFiles=()
givenGatedFiles=()
physicalRoot="$(pwd -P)"
for givenFile in "$@"; do
    givenAbsolute="$(python3 -c 'import os, sys; print(os.path.realpath(os.path.join(*sys.argv[1:])))' \
        "$callerDir" "$givenFile")"
    case "$givenAbsolute" in
        *.py) ;;
        *) continue ;;
    esac
    givenFiles+=("$givenAbsolute")
    case "$givenAbsolute" in
        "$physicalRoot"/claude/.claude/scripts/* | "$physicalRoot"/claude/.claude/skills/*/scripts/*)
            givenGatedFiles+=("$givenAbsolute")
            ;;
    esac
done

if [ "${#givenFiles[@]}" -eq 0 ]; then
    exit 0
fi

runStep "ruff rules" "${givenFiles[@]}"
runFormatStep "ruff format" "${givenFiles[@]}"
if [ "${#givenGatedFiles[@]}" -gt 0 ]; then
    runStep "complexity gate" --select C901 "${givenGatedFiles[@]}"
fi
runPythonLint "toolkit lint" "$repoRoot/tests/toolkit_lint.py" "${givenFiles[@]}"
runPythonLint "test quality" "$repoRoot/tests/test_quality.py" "${givenFiles[@]}"
if [ "${#givenGatedFiles[@]}" -gt 0 ]; then
    runPythonLint "duplicate code" "$repoRoot/tests/duplicate_code.py" "${givenGatedFiles[@]}"
fi
finish
