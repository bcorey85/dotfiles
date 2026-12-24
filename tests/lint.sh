#!/usr/bin/env bash
# The one lint entry point: tests/run.sh and a coder both call it.
#   bash tests/lint.sh              the whole lint of the suite
#   bash tests/lint.sh <file>...    only the Python files among them; each other argument is named as skipped
# A file is Python when it ends in .py or its first line is a python shebang. The lint is the ruff rules in ruff.toml,
# ruff format --check and test_quality.py. A failing run ends with `lint failed: <step> (<count>), ...`, where <count>
# is `N errors`, `1 error` or `failed, no error count`.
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

isPython() {
    local firstLine=""
    case "$1" in
        *.py) return 0 ;;
    esac
    [ -f "$1" ] || return 1
    IFS= read -r firstLine <"$1" || true
    [[ "$firstLine" == '#!'*python* ]]
}

if [ "$#" -eq 0 ]; then
    ruffTargets=()
    while IFS= read -r trackedFile; do
        if [ -f "$trackedFile" ] && isPython "$trackedFile"; then
            ruffTargets+=("$trackedFile")
        fi
    done < <(git ls-files --cached --others --exclude-standard)
    if [ "${#ruffTargets[@]}" -eq 0 ]; then
        echo "lint: git listed no Python file" >&2
        exit 1
    fi
    runStep "ruff rules" "${ruffTargets[@]}"
    runFormatStep "ruff format" "${ruffTargets[@]}"
    runPythonLint "test quality" "$repoRoot/tests/test_quality.py"
    finish
fi

# Relative arguments are the caller's: resolve them against the caller's folder, since the lint runs from the root.
givenFiles=()
for givenFile in "$@"; do
    case "$givenFile" in
        /*) givenAbsolute="$givenFile" ;;
        *) givenAbsolute="$callerDir/$givenFile" ;;
    esac
    if ! isPython "$givenAbsolute"; then
        echo "lint: skipped $givenFile (not a Python file)"
        continue
    fi
    givenFiles+=("$givenAbsolute")
done

if [ "${#givenFiles[@]}" -eq 0 ]; then
    exit 0
fi

runStep "ruff rules" "${givenFiles[@]}"
runFormatStep "ruff format" "${givenFiles[@]}"
runPythonLint "test quality" "$repoRoot/tests/test_quality.py" "${givenFiles[@]}"
finish
